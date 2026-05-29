"""测试公共 fixtures（任务 4.2.1）。

提供共享的测试数据工厂函数，各测试文件按需 import。
"""
from __future__ import annotations

import uuid
from datetime import datetime, timedelta, timezone
from uuid import UUID

import pytest


@pytest.fixture
def sample_user_id() -> UUID:
    return uuid.uuid4()


@pytest.fixture
def sample_session_id() -> UUID:
    return uuid.uuid4()


def make_memory_dict(
    *,
    memory_id: UUID | None = None,
    user_id: UUID | None = None,
    session_id: UUID | None = None,
    turn_id: int = 1,
    user_query: str = "测试问题",
    ai_response: str = "测试回答",
    summary: str | None = None,
    entities: list[str] | None = None,
    topics: list[str] | None = None,
    importance_score: float = 0.5,
    created_at: datetime | None = None,
    is_archived: bool = False,
    is_pinned: bool = False,
) -> dict:
    """构造 memory 字典（模拟 PG Row._mapping）。"""
    return {
        "id": memory_id or uuid.uuid4(),
        "user_id": user_id or uuid.uuid4(),
        "session_id": session_id or uuid.uuid4(),
        "turn_id": turn_id,
        "user_query": user_query,
        "ai_response": ai_response,
        "summary": summary,
        "entities": entities or [],
        "topics": topics or [],
        "importance_score": importance_score,
        "created_at": created_at or datetime.now(timezone.utc),
        "is_archived": is_archived,
        "is_pinned": is_pinned,
    }


def make_retrieved_memory(
    *,
    memory_id: UUID | None = None,
    user_query: str = "测试问题",
    ai_response: str = "测试回答",
    summary: str | None = None,
    importance_score: float = 0.5,
    relevance_score: float = 0.8,
    final_score: float | None = None,
    created_at: datetime | None = None,
):
    """构造 RetrievedMemory 对象。"""
    from app.modules.retrieval.schemas import RetrievedMemory

    return RetrievedMemory(
        memory_id=memory_id or uuid.uuid4(),
        user_query=user_query,
        ai_response=ai_response,
        summary=summary,
        importance_score=importance_score,
        relevance_score=relevance_score,
        final_score=final_score or (relevance_score * importance_score),
        created_at=created_at or datetime.now(timezone.utc),
    )
