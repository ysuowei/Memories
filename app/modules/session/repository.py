"""session 模块的数据访问层。

只接受/返回原始 dict / Row；不返回 Pydantic 对象（由 service 层转换）。
"""
from __future__ import annotations

import uuid
from typing import Any
from uuid import UUID

from sqlalchemy import desc, func, select
from sqlalchemy.engine import Row

from app.shared import db
from app.modules.session.models import sessions
from app.modules.memory.models import memories


def create(user_id: UUID, title: str | None) -> dict[str, Any]:
    new_id = uuid.uuid4()
    engine = db.get_engine()
    with engine.begin() as conn:
        conn.execute(
            sessions.insert().values(id=new_id, user_id=user_id, title=title)
        )
        row = conn.execute(
            select(sessions).where(sessions.c.id == new_id)
        ).one()
    return dict(row._mapping)


def get(session_id: UUID) -> dict[str, Any] | None:
    engine = db.get_engine()
    with engine.connect() as conn:
        row: Row | None = conn.execute(
            select(sessions).where(sessions.c.id == session_id)
        ).one_or_none()
    return dict(row._mapping) if row is not None else None


def list_by_user(user_id: UUID, limit: int = 50, offset: int = 0) -> list[dict[str, Any]]:
    engine = db.get_engine()
    with engine.connect() as conn:
        rows = conn.execute(
            select(sessions)
            .where(sessions.c.user_id == user_id)
            .order_by(desc(sessions.c.updated_at))
            .limit(limit)
            .offset(offset)
        ).all()
    return [dict(r._mapping) for r in rows]


def list_turns(session_id: UUID) -> list[dict[str, Any]]:
    engine = db.get_engine()
    with engine.connect() as conn:
        rows = conn.execute(
            select(
                memories.c.id.label("memory_id"),
                memories.c.turn_id,
                memories.c.user_query,
                memories.c.ai_response,
                memories.c.created_at,
            )
            .where(memories.c.session_id == session_id)
            .order_by(memories.c.turn_id)
        ).all()
    return [dict(r._mapping) for r in rows]


def touch_updated_at(session_id: UUID) -> None:
    """新 memory 写入后更新 sessions.updated_at，让会话列表排序生效。"""
    engine = db.get_engine()
    with engine.begin() as conn:
        conn.execute(
            sessions.update()
            .where(sessions.c.id == session_id)
            .values(updated_at=func.now())
        )
