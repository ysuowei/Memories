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


def _resolve_provider_config(model_config_id: UUID | None, model_name: str | None):
    """解析请求中的模型选择，返回完整 ActiveProvider 或 None（走 active 默认）。

    优先级：model_config_id > model_name > None。
    """
    from app.modules.model_config import service as mc_service

    if model_config_id is not None:
        return mc_service.get_provider_by_id(model_config_id)

    if model_name is not None:
        provider = mc_service.get_provider_by_model_name("llm", model_name)
        if provider is not None:
            return provider
        logger.warning(
            "requested model %r not found in enabled configs, falling back to active default",
            model_name,
        )

    return None


def chat_sync(req: ChatRequest, *, user_id: UUID) -> ChatResponse:
    """非流式对话（任务 3.3.2：user_id 从 JWT token 提取）。"""
    session_id, retrieved = chain.retrieve_step(req, user_id=user_id)
    messages = chain.build_step(req.message, retrieved)
    provider = _resolve_provider_config(req.model_config_id, req.model)
    reply = chain.generate_step_sync(messages, provider=provider)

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

        provider = _resolve_provider_config(req.model_config_id, req.model)
        chunks: list[str] = []
        for delta in chain.generate_step_stream(messages, provider=provider):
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
