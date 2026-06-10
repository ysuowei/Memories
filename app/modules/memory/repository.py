"""memory 模块的数据访问层：PG 双写 + Milvus 双写。

PG 与 Milvus 共用同一个 memory_id（UUID）；本轮不引入两阶段提交，
失败时仅日志告警；2.2/2.3 接入真实嵌入与 LLM 之前不存在数据一致性硬需求。

任务 3.2.1：新增 get_by_id / list_by_user / update_by_id / delete_by_id / delete_vector。
任务 3.1.2：新增 archive_old_memories（归档低重要性且超过 1 年的记忆）。
任务 3.1.3：新增 get_sessions_for_refine / get_session_memories（提炼任务）。
"""
from __future__ import annotations

import logging
import uuid
from datetime import datetime, timedelta, timezone
from typing import Any
from uuid import UUID

from sqlalchemy import delete, func, select, update

from app.shared import db
from app.shared.milvus import ensure_collection, SEARCH_PARAMS
from app.modules.memory.models import memories
from app.modules.session.models import sessions

logger = logging.getLogger(__name__)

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
        collection = ensure_collection()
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
    """按 memory_ids 批量取记忆。返回顺序按入参 memory_ids 对齐，缺失项被丢弃。

    任务 3.1.2：过滤已归档记忆（is_archived=true）。
    """
    if not memory_ids:
        return []
    engine = db.get_engine()
    with engine.connect() as conn:
        rows = conn.execute(
            select(memories)
            .where(memories.c.id.in_(memory_ids))
            .where(memories.c.is_archived == False)  # noqa: E712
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
    collection = ensure_collection()
    expr_parts = [f'user_id == "{str(user_id)}"']
    if session_id is not None:
        expr_parts.append(f'session_id == "{str(session_id)}"')
    expr = " and ".join(expr_parts)

    try:
        result = collection.search(
            data=[query_vector],
            anns_field="vector",
            param=SEARCH_PARAMS,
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


def get_by_id(memory_id: UUID, user_id: UUID) -> dict[str, Any] | None:
    """按 memory_id 查询记忆，验证 user_id 匹配（任务 3.2.1）。

    Args:
        memory_id: 记忆 ID
        user_id: 用户 ID（数据隔离）

    Returns:
        记忆字典，若不存在或 user_id 不匹配返回 None
    """
    engine = db.get_engine()
    with engine.connect() as conn:
        row = conn.execute(
            select(memories)
            .where(memories.c.id == memory_id)
            .where(memories.c.user_id == user_id)
        ).one_or_none()
    return dict(row._mapping) if row is not None else None


def list_by_user(
    *,
    user_id: UUID,
    session_id: UUID | None = None,
    start_date: datetime | None = None,
    end_date: datetime | None = None,
    min_importance: float | None = None,
    keyword: str | None = None,
    is_archived: bool | None = None,
    limit: int = 20,
    offset: int = 0,
) -> tuple[int, list[dict[str, Any]]]:
    """按用户查询记忆列表，支持过滤（任务 3.2.1 + 3.2.2）。

    Args:
        user_id: 用户 ID（必填）
        session_id: 会话 ID（可选）
        start_date: 时间范围起点（可选）
        end_date: 时间范围终点（可选）
        min_importance: 最低重要性（可选）
        keyword: 关键词搜索（可选，ILIKE）
        is_archived: 归档过滤（None=默认过滤已归档, True=仅已归档, False=未归档）
        limit: 分页大小
        offset: 分页偏移

    Returns:
        (总数, 记忆列表)
    """
    engine = db.get_engine()

    # 构造 WHERE 条件
    conditions = [memories.c.user_id == user_id]
    if session_id is not None:
        conditions.append(memories.c.session_id == session_id)
    if start_date is not None:
        conditions.append(memories.c.created_at >= start_date)
    if end_date is not None:
        conditions.append(memories.c.created_at <= end_date)
    if min_importance is not None:
        conditions.append(memories.c.importance_score >= min_importance)
    if keyword is not None:
        keyword_pattern = f"%{keyword}%"
        conditions.append(
            (memories.c.user_query.ilike(keyword_pattern)) |
            (memories.c.ai_response.ilike(keyword_pattern))
        )
    if is_archived is not None:
        conditions.append(memories.c.is_archived == is_archived)
    else:
        conditions.append(memories.c.is_archived == False)

    with engine.connect() as conn:
        # 查询总数
        count_stmt = select(func.count()).select_from(memories).where(*conditions)
        total = conn.execute(count_stmt).scalar_one()

        # 查询分页数据
        list_stmt = (
            select(memories)
            .where(*conditions)
            .order_by(memories.c.created_at.desc())
            .limit(limit)
            .offset(offset)
        )
        rows = conn.execute(list_stmt).all()

    return total, [dict(r._mapping) for r in rows]


def update_by_id(
    memory_id: UUID,
    user_id: UUID,
    *,
    importance_score: float | None = None,
    is_pinned: bool | None = None,
) -> dict[str, Any] | None:
    """更新记忆（任务 3.2.1）。

    Args:
        memory_id: 记忆 ID
        user_id: 用户 ID（数据隔离）
        importance_score: 新的重要性评分（可选）
        is_pinned: 人工标记重要（可选）

    Returns:
        更新后的记忆字典，若不存在或 user_id 不匹配返回 None
    """
    engine = db.get_engine()

    # 构造更新字段
    values = {}
    if importance_score is not None:
        values["importance_score"] = importance_score
    if is_pinned is not None:
        values["is_pinned"] = is_pinned
        # is_pinned=true 且未显式修改 importance_score 时，自动 +0.5
        if is_pinned and importance_score is None:
            current = get_by_id(memory_id, user_id)
            if current is None:
                return None
            values["importance_score"] = min(1.0, float(current["importance_score"]) + 0.5)

    if not values:
        return get_by_id(memory_id, user_id)

    with engine.begin() as conn:
        conn.execute(
            update(memories)
            .where(memories.c.id == memory_id)
            .where(memories.c.user_id == user_id)
            .values(**values)
        )
        row = conn.execute(
            select(memories)
            .where(memories.c.id == memory_id)
            .where(memories.c.user_id == user_id)
        ).one_or_none()

    return dict(row._mapping) if row is not None else None


def delete_by_id(memory_id: UUID, user_id: UUID) -> bool:
    """删除记忆（PG）（任务 3.2.1）。

    Args:
        memory_id: 记忆 ID
        user_id: 用户 ID（数据隔离）

    Returns:
        是否删除成功（True: 删除了 1 条，False: 不存在或 user_id 不匹配）
    """
    engine = db.get_engine()
    with engine.begin() as conn:
        result = conn.execute(
            delete(memories)
            .where(memories.c.id == memory_id)
            .where(memories.c.user_id == user_id)
        )
    return result.rowcount > 0


def delete_vector(memory_id: UUID) -> None:
    """删除 Milvus 向量（任务 3.2.1）。

    Args:
        memory_id: 记忆 ID
    """
    try:
        collection = ensure_collection()
        collection.delete(expr=f'id == "{str(memory_id)}"')
    except Exception as exc:  # noqa: BLE001
        logger.warning("milvus delete failed for memory_id=%s: %s", memory_id, exc)


def archive_old_memories(
    importance_threshold: float = 0.3,
    age_days: int = 365,
    dry_run: bool = False,
) -> dict[str, Any]:
    """归档低重要性且超过指定天数的记忆（任务 3.1.2）。

    Args:
        importance_threshold: 重要性阈值（默认 0.3）
        age_days: 年龄阈值（默认 365 天）
        dry_run: 仅统计不实际归档

    Returns:
        {"archived_count": int, "affected_users": int, "oldest_archived": datetime | None}
    """
    engine = db.get_engine()
    cutoff_date = datetime.now(timezone.utc) - timedelta(days=age_days)

    with engine.connect() as conn:
        # 查询符合条件的记忆
        stmt = select(
            memories.c.id,
            memories.c.user_id,
            memories.c.created_at,
        ).where(
            memories.c.is_archived == False,  # noqa: E712
            memories.c.importance_score < importance_threshold,
            memories.c.created_at < cutoff_date,
        )
        rows = conn.execute(stmt).all()

        if not rows:
            return {
                "archived_count": 0,
                "affected_users": 0,
                "oldest_archived": None,
            }

        memory_ids = [row.id for row in rows]
        user_ids = {row.user_id for row in rows}
        oldest = min(row.created_at for row in rows)

        if dry_run:
            return {
                "archived_count": len(memory_ids),
                "affected_users": len(user_ids),
                "oldest_archived": oldest,
            }

    # 实际归档
    with engine.begin() as conn:
        conn.execute(
            update(memories)
            .where(memories.c.id.in_(memory_ids))
            .values(is_archived=True)
        )

    return {
        "archived_count": len(memory_ids),
        "affected_users": len(user_ids),
        "oldest_archived": oldest,
    }


def get_sessions_for_refine(
    min_memory_count: int = 5,
    inactive_days: int = 7,
    limit: int = 10,
) -> list[dict[str, Any]]:
    """查询符合提炼条件的会话（任务 3.1.3）。

    Args:
        min_memory_count: 最少记忆数
        inactive_days: 最后更新距今天数
        limit: 最多返回会话数

    Returns:
        [{"session_id": UUID, "memory_count": int, "last_updated": datetime}, ...]
    """
    engine = db.get_engine()
    cutoff_date = datetime.now(timezone.utc) - timedelta(days=inactive_days)

    with engine.connect() as conn:
        # 按 session_id 分组，统计记忆数和最后更新时间
        stmt = (
            select(
                sessions.c.id.label("session_id"),
                func.count(memories.c.id).label("memory_count"),
                func.max(sessions.c.updated_at).label("last_updated"),
            )
            .join(memories, sessions.c.id == memories.c.session_id)
            .where(sessions.c.updated_at < cutoff_date)
            .group_by(sessions.c.id)
            .having(func.count(memories.c.id) >= min_memory_count)
            .order_by(func.max(sessions.c.updated_at).desc())
            .limit(limit)
        )
        rows = conn.execute(stmt).all()

    return [dict(r._mapping) for r in rows]


def get_session_memories(session_id: UUID) -> list[dict[str, Any]]:
    """查询会话的所有记忆（任务 3.1.3，用于提炼）。

    Args:
        session_id: 会话 ID

    Returns:
        记忆列表（按 turn_id 排序）
    """
    engine = db.get_engine()
    with engine.connect() as conn:
        rows = conn.execute(
            select(memories)
            .where(memories.c.session_id == session_id)
            .where(memories.c.is_archived == False)  # noqa: E712
            .order_by(memories.c.turn_id)
        ).all()
    return [dict(r._mapping) for r in rows]


# ── 批量操作 ──────────────────────────────────────────────

def batch_archive(memory_ids: list[UUID], user_id: UUID) -> int:
    """批量归档记忆，返回成功数量。"""
    if not memory_ids:
        return 0
    engine = db.get_engine()
    with engine.begin() as conn:
        result = conn.execute(
            update(memories)
            .where(memories.c.id.in_(memory_ids))
            .where(memories.c.user_id == user_id)
            .where(memories.c.is_archived == False)  # noqa: E712
            .values(is_archived=True)
        )
    return result.rowcount


def batch_unarchive(memory_ids: list[UUID], user_id: UUID) -> int:
    """批量取消归档记忆，返回成功数量。"""
    if not memory_ids:
        return 0
    engine = db.get_engine()
    with engine.begin() as conn:
        result = conn.execute(
            update(memories)
            .where(memories.c.id.in_(memory_ids))
            .where(memories.c.user_id == user_id)
            .where(memories.c.is_archived == True)  # noqa: E712
            .values(is_archived=False)
        )
    return result.rowcount


def batch_delete(memory_ids: list[UUID], user_id: UUID) -> tuple[int, list[UUID]]:
    """批量删除记忆（PG + Milvus），返回 (成功数, 失败ID列表)。"""
    if not memory_ids:
        return 0, []

    engine = db.get_engine()
    with engine.begin() as conn:
        # 先验证所有权，获取属于该用户的 ID
        rows = conn.execute(
            select(memories.c.id, memories.c.session_id)
            .where(memories.c.id.in_(memory_ids))
            .where(memories.c.user_id == user_id)
        ).all()
        owned_ids = [r[0] for r in rows]
        session_ids = {r[1] for r in rows}

        if not owned_ids:
            return 0, list(memory_ids)

        # 删除 PG
        conn.execute(
            delete(memories).where(memories.c.id.in_(owned_ids))
        )

    # 删除 Milvus 向量
    for mid in owned_ids:
        try:
            delete_vector(mid)
        except Exception as exc:  # noqa: BLE001
            logger.warning("batch delete vector %s failed: %s", mid, exc)

    # 清除相关 session 缓存
    from app.modules.memory import cache
    for sid in session_ids:
        cache.clear_recent(sid)

    failed = [mid for mid in memory_ids if mid not in owned_ids]
    return len(owned_ids), failed


# ── 知识图谱数据 ──────────────────────────────────────────

def get_entities_topics_for_graph(
    user_id: UUID, *, limit: int = 200, min_importance: float = 0.3
) -> list[dict[str, Any]]:
    """获取用户记忆的 entities/topics 数据（用于构建知识图谱）。"""
    engine = db.get_engine()
    with engine.connect() as conn:
        rows = conn.execute(
            select(memories.c.id, memories.c.entities, memories.c.topics)
            .where(memories.c.user_id == user_id)
            .where(memories.c.is_archived == False)  # noqa: E712
            .where(memories.c.importance_score >= min_importance)
            .order_by(memories.c.importance_score.desc())
            .limit(limit)
        ).all()
    return [dict(r._mapping) for r in rows]


# ── 清理配置 ──────────────────────────────────────────────

def get_cleanup_config(user_id: UUID) -> dict[str, Any] | None:
    """获取用户的清理配置。"""
    engine = db.get_engine()
    with engine.connect() as conn:
        from sqlalchemy import text
        row = conn.execute(
            text("SELECT * FROM user_memory_config WHERE user_id = :uid"),
            {"uid": user_id},
        ).first()
    return dict(row._mapping) if row else None


def upsert_cleanup_config(
    user_id: UUID, *, auto_archive_enabled: bool | None = None,
    importance_threshold: float | None = None, age_days: int | None = None,
) -> dict[str, Any]:
    """创建或更新用户清理配置。"""
    from sqlalchemy import text
    engine = db.get_engine()
    with engine.begin() as conn:
        existing = conn.execute(
            text("SELECT * FROM user_memory_config WHERE user_id = :uid"),
            {"uid": user_id},
        ).first()

        if existing is None:
            conn.execute(text(
                "INSERT INTO user_memory_config (user_id, auto_archive_enabled, importance_threshold, age_days) "
                "VALUES (:uid, :enabled, :threshold, :days)"
            ), {
                "uid": user_id,
                "enabled": auto_archive_enabled if auto_archive_enabled is not None else False,
                "threshold": importance_threshold if importance_threshold is not None else 0.3,
                "days": age_days if age_days is not None else 365,
            })
        else:
            updates = []
            params: dict[str, Any] = {"uid": user_id}
            if auto_archive_enabled is not None:
                updates.append("auto_archive_enabled = :enabled")
                params["enabled"] = auto_archive_enabled
            if importance_threshold is not None:
                updates.append("importance_threshold = :threshold")
                params["threshold"] = importance_threshold
            if age_days is not None:
                updates.append("age_days = :days")
                params["days"] = age_days
            if updates:
                updates.append("updated_at = now()")
                conn.execute(text(
                    f"UPDATE user_memory_config SET {', '.join(updates)} WHERE user_id = :uid"
                ), params)

        row = conn.execute(
            text("SELECT * FROM user_memory_config WHERE user_id = :uid"),
            {"uid": user_id},
        ).first()
    return dict(row._mapping)
