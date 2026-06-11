"""chat 域业务编排：检索 + 生成 + 回写。

任务 2.3.4：
- chat_sync：非流式，返回完整 ChatResponse
- chat_stream：流式 SSE 字节生成器，帧格式见 docs / chat/router 注释

任务 3.3.2：接受 user_id 参数（从 JWT token 提取，不再从请求体读取）。
"""
from __future__ import annotations

import json
import logging
from typing import Iterator
from uuid import UUID

from app.modules.chat import chain
from app.modules.chat.schemas import ChatRequest, ChatResponse
from app.shared import config

logger = logging.getLogger(__name__)


def _resolve_model(requested: str | None) -> str | None:
    """白名单校验：不在 DB 启用的 LLM 配置中则忽略，回退到 active 默认模型。"""
    if requested is None:
        return None
    from app.modules.model_config import repository as mc_repo

    enabled_rows = mc_repo.list_by_type("llm", only_enabled=True)
    allowed = {row["model_name"] for row in enabled_rows}
    if requested in allowed:
        return requested
    logger.warning("requested model %r not in allowlist, falling back to default", requested)
    return None


def chat_sync(req: ChatRequest, *, user_id: UUID) -> ChatResponse:
    """非流式对话（任务 3.3.2：user_id 从 JWT token 提取）。"""
    session_id, retrieved = chain.retrieve_step(req, user_id=user_id)
    messages = chain.build_step(req.message, retrieved)
    reply = chain.generate_step_sync(messages, model=_resolve_model(req.model))

    saved = chain.writeback_step(
        user_id=user_id,
        session_id=session_id,
        user_message=req.message,
        ai_reply=reply,
    )

    return ChatResponse(
        session_id=session_id,
        reply=reply,
        retrieved_memory_ids=[m.memory_id for m in retrieved],
        memory_id=saved.memory_id,
        turn_id=saved.turn_id,
    )


def _sse_event(event: str, data: dict) -> bytes:
    """格式化单个 SSE 事件帧。"""
    payload = json.dumps(data, ensure_ascii=False)
    return f"event: {event}\ndata: {payload}\n\n".encode("utf-8")


def chat_stream(req: ChatRequest, *, user_id: UUID) -> Iterator[bytes]:
    """流式 SSE：逐 delta 推送 → meta（结束前）→ done。

    若 LLM 调用或回写过程异常，最终帧改为 event: error。

    任务 3.3.2：user_id 从 JWT token 提取。
    """
    try:
        session_id, retrieved = chain.retrieve_step(req, user_id=user_id)
        messages = chain.build_step(req.message, retrieved)

        chunks: list[str] = []
        for delta in chain.generate_step_stream(messages, model=_resolve_model(req.model)):
            chunks.append(delta)
            yield _sse_event("delta", {"text": delta})

        full_reply = "".join(chunks)
        if not full_reply:
            yield _sse_event("error", {"message": "empty reply from llm"})
            return

        saved = chain.writeback_step(
            user_id=user_id,
            session_id=session_id,
            user_message=req.message,
            ai_reply=full_reply,
        )

        yield _sse_event("meta", {
            "session_id": str(session_id),
            "memory_id": str(saved.memory_id),
            "turn_id": saved.turn_id,
            "retrieved_memory_ids": [str(m.memory_id) for m in retrieved],
        })
        yield _sse_event("done", {})
    except Exception as exc:  # noqa: BLE001
        logger.exception("chat_stream failed")
        yield _sse_event("error", {"message": str(exc)})
