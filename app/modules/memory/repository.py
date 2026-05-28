"""memory 模块的数据访问层：PG 双写 + Milvus 双写。

PG 与 Milvus 共用同一个 memory_id（UUID）；本轮不引入两阶段提交，
失败时仅日志告警；2.2/2.3 接入真实嵌入与 LLM 之前不存在数据一致性硬需求。
"""
from __future__ import annotations

import logging
import uuid
from typing import Any
from uuid import UUID

from sqlalchemy import func, select

from app.shared import db
from app.shared.milvus import get_collection
from app.modules.memory.models import memories

logger = logging.getLogger(__name__)


def next_turn_id(session_id: UUID) -> int:
    engine = db.get_engine()
    with engine.connect() as conn:
        row = conn.execute(
            select(func.coalesce(func.max(memories.c.turn_id), 0))
            .where(memories.c.session_id == session_id)
        ).one()
    return int(row[0]) + 1


def insert_pg(
    *,
    user_id: UUID,
    session_id: UUID,
    turn_id: int,
    user_query: str,
    ai_response: str,
    summary: str | None,
    entities: list[str],
    topics: list[str],
    importance_score: float,
) -> dict[str, Any]:
    new_id = uuid.uuid4()
    engine = db.get_engine()
    with engine.begin() as conn:
        conn.execute(
            memories.insert().values(
                id=new_id,
                user_id=user_id,
                session_id=session_id,
                turn_id=turn_id,
                user_query=user_query,
                ai_response=ai_response,
                summary=summary,
                entities=entities,
                topics=topics,
                importance_score=importance_score,
            )
        )
        row = conn.execute(select(memories).where(memories.c.id == new_id)).one()
    return dict(row._mapping)


def insert_vector(
    *,
    memory_id: UUID,
    vector: list[float],
    user_id: UUID,
    session_id: UUID,
    importance_score: float,
) -> None:
    try:
        collection = get_collection()
        collection.insert(
            [
                [str(memory_id)],
                [vector],
                [str(user_id)],
                [str(session_id)],
                [float(importance_score)],
            ]
        )
    except Exception as exc:  # noqa: BLE001
        logger.warning("milvus insert failed for memory_id=%s: %s", memory_id, exc)


def get(memory_id: UUID) -> dict[str, Any] | None:
    engine = db.get_engine()
    with engine.connect() as conn:
        row = conn.execute(
            select(memories).where(memories.c.id == memory_id)
        ).one_or_none()
    return dict(row._mapping) if row is not None else None


def list_by_session(session_id: UUID) -> list[dict[str, Any]]:
    engine = db.get_engine()
    with engine.connect() as conn:
        rows = conn.execute(
            select(memories)
            .where(memories.c.session_id == session_id)
            .order_by(memories.c.turn_id)
        ).all()
    return [dict(r._mapping) for r in rows]
