"""session 模块的数据访问层。

只接受/返回原始 dict / Row；不返回 Pydantic 对象（由 service 层转换）。

任务 3.3.1：新增 get_user_by_username（用于登录验证）。
任务 3.3.3：新增管理员相关函数（list_users / create_user / delete_user / get_stats）。
"""
from __future__ import annotations

import uuid
from datetime import datetime, timedelta, timezone
from typing import Any
from uuid import UUID

from sqlalchemy import delete, desc, func, insert, select
from sqlalchemy.engine import Row

from app.shared import db
from app.modules.session.models import sessions, users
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


def update_title_if_empty(session_id: UUID, title: str) -> bool:
    """幂等回填 session.title：仅当当前 title 为 NULL 或空串时写入。

    Args:
        session_id: 会话 ID
        title: 已派生 / 截断好的标题

    Returns:
        True 表示实际写入；False 表示 session 不存在或已有非空 title。
    """
    engine = db.get_engine()
    with engine.begin() as conn:
        result = conn.execute(
            sessions.update()
            .where(sessions.c.id == session_id)
            .where((sessions.c.title.is_(None)) | (sessions.c.title == ""))
            .values(title=title)
        )
    return result.rowcount > 0


def list_sessions_without_title(limit: int = 1000, offset: int = 0) -> list[dict[str, Any]]:
    """扫描尚无 title（NULL 或空串）的会话，用于一次性回填脚本。"""
    engine = db.get_engine()
    with engine.connect() as conn:
        rows = conn.execute(
            select(sessions.c.id)
            .where((sessions.c.title.is_(None)) | (sessions.c.title == ""))
            .order_by(sessions.c.created_at)
            .limit(limit)
            .offset(offset)
        ).all()
    return [dict(r._mapping) for r in rows]


def get_first_user_query(session_id: UUID) -> str | None:
    """取该 session 中 turn_id 最小（首轮）的 user_query。"""
    engine = db.get_engine()
    with engine.connect() as conn:
        row: Row | None = conn.execute(
            select(memories.c.user_query)
            .where(memories.c.session_id == session_id)
            .order_by(memories.c.turn_id)
            .limit(1)
        ).one_or_none()
    if row is None:
        return None
    return row._mapping["user_query"]


def get_user_by_username(username: str) -> dict[str, Any] | None:
    """按 username 查询用户（任务 3.3.1，用于登录验证）。

    Args:
        username: 用户名

    Returns:
        用户字典（含 password_hash / is_admin），若不存在返回 None
    """
    engine = db.get_engine()
    with engine.connect() as conn:
        row: Row | None = conn.execute(
            select(users).where(users.c.username == username)
        ).one_or_none()
    return dict(row._mapping) if row is not None else None


def list_users(limit: int = 50, offset: int = 0) -> tuple[int, list[dict[str, Any]]]:
    """查询用户列表（任务 3.3.3，管理员接口）。

    Args:
        limit: 分页大小
        offset: 分页偏移

    Returns:
        (总数, 用户列表)
    """
    engine = db.get_engine()
    with engine.connect() as conn:
        total = conn.execute(select(func.count()).select_from(users)).scalar_one()
        rows = conn.execute(
            select(users)
            .order_by(desc(users.c.created_at))
            .limit(limit)
            .offset(offset)
        ).all()
    return total, [dict(r._mapping) for r in rows]


def create_user(username: str, password_hash: str, is_admin: bool) -> dict[str, Any]:
    """创建用户（任务 3.3.3，管理员接口）。

    Args:
        username: 用户名
        password_hash: 密码哈希
        is_admin: 是否管理员

    Returns:
        用户字典
    """
    new_id = uuid.uuid4()
    engine = db.get_engine()
    with engine.begin() as conn:
        conn.execute(
            insert(users).values(
                id=new_id,
                username=username,
                password_hash=password_hash,
                is_admin=is_admin,
            )
        )
        row = conn.execute(select(users).where(users.c.id == new_id)).one()
    return dict(row._mapping)


def delete_user(user_id: UUID) -> bool:
    """删除用户（任务 3.3.3，管理员接口）。

    Args:
        user_id: 用户 ID

    Returns:
        是否删除成功
    """
    engine = db.get_engine()
    with engine.begin() as conn:
        # 删除用户的所有会话
        conn.execute(delete(sessions).where(sessions.c.user_id == user_id))
        # 删除用户的所有记忆（PG）
        conn.execute(delete(memories).where(memories.c.user_id == user_id))
        # 删除用户
        result = conn.execute(delete(users).where(users.c.id == user_id))
    return result.rowcount > 0


def get_stats() -> dict[str, int]:
    """获取统计信息（任务 3.3.3，管理员接口）。

    Returns:
        {"total_users": int, "total_sessions": int, "total_memories": int, "active_users_7d": int}
    """
    engine = db.get_engine()
    with engine.connect() as conn:
        total_users = conn.execute(select(func.count()).select_from(users)).scalar_one()
        total_sessions = conn.execute(select(func.count()).select_from(sessions)).scalar_one()
        total_memories = conn.execute(select(func.count()).select_from(memories)).scalar_one()

        # 7 天内活跃用户数（有会话更新的用户）
        seven_days_ago = datetime.now(timezone.utc) - timedelta(days=7)
        active_users_7d = conn.execute(
            select(func.count(func.distinct(sessions.c.user_id)))
            .where(sessions.c.updated_at >= seven_days_ago)
        ).scalar_one()

    return {
        "total_users": total_users,
        "total_sessions": total_sessions,
        "total_memories": total_memories,
        "active_users_7d": active_users_7d,
    }
