"""RAG 链：四步纯函数管道，对应 LangChain Runnable 的"概念性"实现。

任务 2.3.3：本期不引入 langchain-openai（与 app/shared/http_client 的连接池冲突），
直接调用 app/shared/llm 与 app/modules/retrieval。未来若切到 LangChain 实现，
对外仅 chat/service.py 调用本文件的几个 step 函数，替换内部即可。

任务 3.3.2：retrieve_step 接受 user_id 参数（从 JWT token 提取）。

四步：retrieve → build → generate → writeback
"""
from __future__ import annotations

from typing import Iterator
from uuid import UUID

from app.modules.chat.schemas import ChatRequest
from app.modules.memory.schemas import MemoryCreate, MemoryResponse
from app.modules.memory.service import save_memory
from app.modules.retrieval.schemas import RetrievedMemory, RetrieveQuery
from app.modules.retrieval.service import retrieve_memories
from app.modules.session.schemas import SessionCreate
from app.modules.session.service import create_session, update_session_title_if_empty
from app.shared import llm, prompts
from app.shared.llm import ChatMessage


def retrieve_step(req: ChatRequest, *, user_id: UUID) -> tuple[UUID, list[RetrievedMemory]]:
    """确定 session_id（必要时新建会话），并执行多阶段检索。

    任务 3.3.2：user_id 从 JWT token 提取。
    """
    if req.session_id is None:
        new_session = create_session(SessionCreate(user_id=user_id, title=None))
        session_id = new_session.id
        retrieved: list[RetrievedMemory] = []
    else:
        session_id = req.session_id
        retrieved = retrieve_memories(RetrieveQuery(
            user_id=user_id,
            session_id=session_id,
            query=req.message,
        ))
    return session_id, retrieved


def build_step(
    user_message: str, retrieved: list[RetrievedMemory]
) -> list[ChatMessage]:
    return prompts.build_messages(user_message, retrieved)


def generate_step_sync(messages: list[ChatMessage], *, model: str | None = None, provider=None) -> str:
    return llm.chat_complete(messages, model=model, provider=provider)


def generate_step_stream(messages: list[ChatMessage], *, model: str | None = None, provider=None) -> Iterator[str]:
    return llm.chat_complete_stream(messages, model=model, provider=provider)


def writeback_step(
    *, user_id: UUID, session_id: UUID, user_message: str, ai_reply: str,
) -> MemoryResponse:
    memory = save_memory(MemoryCreate(
        user_id=user_id,
        session_id=session_id,
        user_query=user_message,
        ai_response=ai_reply,
    ))
    # 首轮回填 session.title（幂等：仅当 title 为空时写入；异常已在 service 内吞）
    update_session_title_if_empty(session_id, user_message)
    return memory
