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

_VECTOR_SEARCH_PARAMS = {"metric_type": "COSINE", "params": {"nprobe": 16}}
_VECTOR_OUTPUT_FIELDS = ["id", "user_id", "session_id", "importance_score"]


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


def get_many(memory_ids: list[UUID]) -> list[dict[str, Any]]:
    """按 memory_ids 批量取记忆。返回顺序按入参 memory_ids 对齐，缺失项被丢弃。"""
    if not memory_ids:
        return []
    engine = db.get_engine()
    with engine.connect() as conn:
        rows = conn.execute(
            select(memories).where(memories.c.id.in_(memory_ids))
        ).all()
    by_id: dict[UUID, dict[str, Any]] = {r._mapping["id"]: dict(r._mapping) for r in rows}
    return [by_id[mid] for mid in memory_ids if mid in by_id]


def search_vectors(
    *,
    user_id: UUID,
    session_id: UUID | None,
    query_vector: list[float],
    top_n: int,
) -> list[tuple[UUID, float]]:
    """Milvus 粗召回。返回 [(memory_id, distance)]，按 distance 升序。

    expr 强制按 user_id 过滤；session_id 非空时再 AND，对应跨/同会话两种检索语义。
    distance 是 COSINE distance（越小越相关），由调用方决定是否换算成相似度。
    """
    collection = get_collection()
    expr_parts = [f'user_id == "{str(user_id)}"']
    if session_id is not None:
        expr_parts.append(f'session_id == "{str(session_id)}"')
    expr = " and ".join(expr_parts)

    try:
        result = collection.search(
            data=[query_vector],
            anns_field="vector",
            param=_VECTOR_SEARCH_PARAMS,
            limit=top_n,
            expr=expr,
            output_fields=_VECTOR_OUTPUT_FIELDS,
        )
    except Exception as exc:  # noqa: BLE001
        logger.warning("milvus search failed: %s", exc)
        return []

    hits = result[0] if result else []
    pairs: list[tuple[UUID, float]] = []
    for hit in hits:
        try:
            mid = UUID(hit.id)
        except (ValueError, TypeError):
            continue
        pairs.append((mid, float(hit.distance)))
    return pairs
