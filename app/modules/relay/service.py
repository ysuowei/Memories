"""中转接口核心逻辑：认证 → 可选 RAG → 路由 → 格式转换。

数据流：
  外部请求 → verify_relay_access(user_id) → resolve provider
           → [可选] retrieve_memories → inject to messages
           → shared/llm.chat_complete / chat_complete_stream
           → 格式化为客户端期望的响应格式

记忆复用：
  - RAG 检索：复用 retrieval.service.retrieve_memories
  - 回写：复用 memory.service.save_memory
  - 产生的记忆归属 API Key 对应的 user_id，前端记忆管理页可统一管理
"""
from __future__ import annotations

import time
import uuid
import logging
from typing import Iterator
from uuid import UUID

from app.modules.model_config import service as mc_service
from app.modules.relay import settings as relay_settings
from app.modules.relay.schemas import (
    AnthropicContentBlock,
    AnthropicMessageRequest,
    AnthropicMessageResponse,
    AnthropicUsage,
    OpenAIChatChunk,
    OpenAIChatMessage,
    OpenAIChatRequest,
    OpenAIChatResponse,
    OpenAIChoice,
    OpenAIChoiceMessage,
    OpenAIDelta,
    OpenAIStreamChoice,
    OpenAIUsage,
)
from app.modules.retrieval.schemas import RetrieveQuery
from app.modules.retrieval.service import retrieve_memories
from app.modules.session.schemas import SessionCreate
from app.modules.session.service import create_session
from app.modules.memory.schemas import MemoryCreate
from app.modules.memory.service import save_memory
from app.shared import llm, prompts
from app.shared.llm import ChatMessage

logger = logging.getLogger(__name__)


# ── 辅助 ─────────────────────────────────────────────────

def _gen_id() -> str:
    return f"chatcmpl-{uuid.uuid4().hex[:24]}"


def _now_ts() -> int:
    return int(time.time())


def _resolve_provider(model_name: str):
    """按 model 字段匹配 provider，无匹配则走 active 默认。"""
    provider = mc_service.get_provider_by_model_name("llm", model_name)
    if provider is not None:
        return provider
    return mc_service.get_active_provider("llm")


def _openai_messages_to_chat(messages: list[OpenAIChatMessage]) -> list[ChatMessage]:
    """将 OpenAI 格式 messages 转为内部 ChatMessage。"""
    result: list[ChatMessage] = []
    for m in messages:
        content = m.content if isinstance(m.content, str) else str(m.content or "")
        result.append(ChatMessage(role=m.role, content=content))
    return result


def _anthropic_messages_to_chat(
    messages: list, system: str | None
) -> list[ChatMessage]:
    """将 Anthropic 格式 messages + system 转为内部 ChatMessage。"""
    result: list[ChatMessage] = []
    if system:
        result.append(ChatMessage(role="system", content=system))
    for m in messages:
        content = m.content if isinstance(m.content, str) else str(m.content or "")
        result.append(ChatMessage(role=m.role, content=content))
    return result


def _inject_rag_context(
    chat_messages: list[ChatMessage], user_id: UUID, session_id: UUID | None, query: str
) -> list[ChatMessage]:
    """注入 RAG 记忆上下文，复用 retrieval pipeline。"""
    if session_id is None:
        new_session = create_session(SessionCreate(user_id=user_id, title=None))
        session_id = new_session.id

    retrieved = retrieve_memories(RetrieveQuery(
        user_id=user_id,
        session_id=session_id,
        query=query,
    ))

    if not retrieved:
        return chat_messages

    docs_text = prompts.format_docs(retrieved)
    augmented: list[ChatMessage] = []
    injected = False
    for msg in chat_messages:
        if msg.role == "system" and not injected:
            augmented.append(ChatMessage(
                role="system",
                content=f"{msg.content}\n{docs_text}",
            ))
            injected = True
        else:
            augmented.append(msg)

    if not injected:
        augmented.insert(0, ChatMessage(
            role="system",
            content=f"{prompts.SYSTEM_PROMPT}\n{docs_text}",
        ))

    return augmented


def _writeback_memory(user_id: UUID, session_id: str | None, user_query: str, ai_response: str) -> None:
    """回写记忆，复用 memory.service.save_memory。"""
    if not session_id:
        return
    try:
        save_memory(MemoryCreate(
            user_id=user_id,
            session_id=UUID(session_id),
            user_query=user_query,
            ai_response=ai_response,
        ))
    except Exception as exc:  # noqa: BLE001
        logger.warning("relay writeback memory failed: %s", exc)


# ── OpenAI 兼容端点 ──────────────────────────────────────

def chat_completions(req: OpenAIChatRequest, user_id: UUID | None) -> OpenAIChatResponse:
    """非流式 /v1/chat/completions。"""
    provider = _resolve_provider(req.model)
    chat_messages = _openai_messages_to_chat(req.messages)

    cfg = relay_settings.get_settings()
    session_id_str = req.session_id

    if cfg.get("rag_enabled") and user_id:
        last_user = next(
            (m.content for m in reversed(chat_messages) if m.role == "user"), ""
        )
        sid = UUID(session_id_str) if session_id_str else None
        chat_messages = _inject_rag_context(chat_messages, user_id, sid, last_user)

    result = llm.chat_complete(
        chat_messages,
        provider=provider,
        max_tokens=req.max_tokens,
        temperature=req.temperature,
    )

    if cfg.get("rag_enabled") and user_id and session_id_str:
        last_user = next(
            (m.content for m in reversed(req.messages) if m.role == "user"), ""
        )
        _writeback_memory(user_id, session_id_str, last_user, result)

    return OpenAIChatResponse(
        id=_gen_id(),
        created=_now_ts(),
        model=req.model,
        choices=[OpenAIChoice(message=OpenAIChoiceMessage(content=result))],
        usage=OpenAIUsage(),
    )


def chat_completions_stream(req: OpenAIChatRequest, user_id: UUID | None) -> Iterator[bytes]:
    """流式 /v1/chat/completions，返回 SSE bytes。"""
    provider = _resolve_provider(req.model)
    chat_messages = _openai_messages_to_chat(req.messages)

    cfg = relay_settings.get_settings()
    session_id_str = req.session_id

    if cfg.get("rag_enabled") and user_id:
        last_user = next(
            (m.content for m in reversed(chat_messages) if m.role == "user"), ""
        )
        sid = UUID(session_id_str) if session_id_str else None
        chat_messages = _inject_rag_context(chat_messages, user_id, sid, last_user)

    completion_id = _gen_id()
    created = _now_ts()

    # 首帧：role
    first_chunk = OpenAIChatChunk(
        id=completion_id,
        created=created,
        model=req.model,
        choices=[OpenAIStreamChoice(delta=OpenAIDelta(role="assistant"))],
    )
    yield f"data: {first_chunk.model_dump_json()}\n\n".encode()

    chunks: list[str] = []
    for delta_text in llm.chat_complete_stream(
        chat_messages,
        provider=provider,
        max_tokens=req.max_tokens,
        temperature=req.temperature,
    ):
        chunks.append(delta_text)
        chunk = OpenAIChatChunk(
            id=completion_id,
            created=created,
            model=req.model,
            choices=[OpenAIStreamChoice(delta=OpenAIDelta(content=delta_text))],
        )
        yield f"data: {chunk.model_dump_json()}\n\n".encode()

    # 结束帧
    end_chunk = OpenAIChatChunk(
        id=completion_id,
        created=created,
        model=req.model,
        choices=[OpenAIStreamChoice(delta=OpenAIDelta(), finish_reason="stop")],
    )
    yield f"data: {end_chunk.model_dump_json()}\n\n".encode()
    yield b"data: [DONE]\n\n"

    # 回写记忆
    if cfg.get("rag_enabled") and user_id and session_id_str:
        full_reply = "".join(chunks)
        last_user = next(
            (m.content for m in reversed(req.messages) if m.role == "user"), ""
        )
        _writeback_memory(user_id, session_id_str, last_user, full_reply)


# ── Anthropic 兼容端点 ───────────────────────────────────

def messages(req: AnthropicMessageRequest, user_id: UUID | None) -> AnthropicMessageResponse:
    """非流式 /v1/messages。"""
    provider = _resolve_provider(req.model)
    chat_messages = _anthropic_messages_to_chat(req.messages, req.system)

    cfg = relay_settings.get_settings()
    session_id_str = req.session_id

    if cfg.get("rag_enabled") and user_id:
        last_user = next(
            (m.content for m in reversed(chat_messages) if m.role == "user"), ""
        )
        sid = UUID(session_id_str) if session_id_str else None
        chat_messages = _inject_rag_context(chat_messages, user_id, sid, last_user)

    result = llm.chat_complete(
        chat_messages,
        provider=provider,
        max_tokens=req.max_tokens,
        temperature=req.temperature,
    )

    if cfg.get("rag_enabled") and user_id and session_id_str:
        last_user = next(
            (m.content for m in reversed(req.messages) if m.role == "user"), ""
        )
        _writeback_memory(user_id, session_id_str, last_user, result)

    return AnthropicMessageResponse(
        id=f"msg_{uuid.uuid4().hex[:24]}",
        content=[AnthropicContentBlock(text=result)],
        model=req.model,
        usage=AnthropicUsage(),
    )


def messages_stream(req: AnthropicMessageRequest, user_id: UUID | None) -> Iterator[bytes]:
    """流式 /v1/messages，返回 Anthropic SSE 格式 bytes。"""
    provider = _resolve_provider(req.model)
    chat_messages = _anthropic_messages_to_chat(req.messages, req.system)

    cfg = relay_settings.get_settings()
    session_id_str = req.session_id

    if cfg.get("rag_enabled") and user_id:
        last_user = next(
            (m.content for m in reversed(chat_messages) if m.role == "user"), ""
        )
        sid = UUID(session_id_str) if session_id_str else None
        chat_messages = _inject_rag_context(chat_messages, user_id, sid, last_user)

    msg_id = f"msg_{uuid.uuid4().hex[:24]}"
    import json

    # message_start
    yield f"event: message_start\ndata: {json.dumps({'type': 'message_start', 'message': {'id': msg_id, 'type': 'message', 'role': 'assistant', 'content': [], 'model': req.model}})}\n\n".encode()

    # content_block_start
    yield f"event: content_block_start\ndata: {json.dumps({'type': 'content_block_start', 'index': 0, 'content_block': {'type': 'text', 'text': ''}})}\n\n".encode()

    chunks: list[str] = []
    for delta_text in llm.chat_complete_stream(
        chat_messages,
        provider=provider,
        max_tokens=req.max_tokens,
        temperature=req.temperature,
    ):
        chunks.append(delta_text)
        event_data = json.dumps({
            "type": "content_block_delta",
            "index": 0,
            "delta": {"type": "text_delta", "text": delta_text},
        })
        yield f"event: content_block_delta\ndata: {event_data}\n\n".encode()

    # content_block_stop
    yield f"event: content_block_stop\ndata: {json.dumps({'type': 'content_block_stop', 'index': 0})}\n\n".encode()

    # message_delta
    yield f"event: message_delta\ndata: {json.dumps({'type': 'message_delta', 'delta': {'stop_reason': 'end_turn'}})}\n\n".encode()

    # message_stop
    yield f"event: message_stop\ndata: {json.dumps({'type': 'message_stop'})}\n\n".encode()

    # 回写记忆
    if cfg.get("rag_enabled") and user_id and session_id_str:
        full_reply = "".join(chunks)
        last_user = next(
            (m.content for m in reversed(req.messages) if m.role == "user"), ""
        )
        _writeback_memory(user_id, session_id_str, last_user, full_reply)


# ── 模型列表 ─────────────────────────────────────────────

def list_models_openai() -> dict:
    """返回 OpenAI /v1/models 格式。"""
    from app.modules.model_config import repository as mc_repo

    rows = mc_repo.list_by_type("llm", only_enabled=True)
    models = []
    for row in rows:
        models.append({
            "id": row["model_name"],
            "object": "model",
            "created": int(row["created_at"].timestamp()) if row.get("created_at") else _now_ts(),
            "owned_by": row.get("name", "system"),
        })
    return {"object": "list", "data": models}
