"""session 模块的业务编排：dict → Pydantic 转换、参数校验。"""
from __future__ import annotations

import logging
from uuid import UUID

from fastapi import HTTPException, status

from app.modules.session import repository
from app.modules.session.schemas import (
    SessionCreate,
    SessionDetail,
    SessionListItem,
    SessionResponse,
    SessionTurnItem,
)

logger = logging.getLogger(__name__)

# 默认标题截断长度（与 schema 的 max_length=100 留出余量）
_DEFAULT_TITLE_MAX_LEN = 30
# 截断后的省略号字符
_ELLIPSIS = "…"


def derive_title_from_query(user_query: str | None, max_len: int = _DEFAULT_TITLE_MAX_LEN) -> str | None:
    """从首轮 user_query 派生 session 标题。

    规则：
        - strip 前后空白
        - 取首行（按 \\n 分割取第一段）
        - 长度 > max_len 时截断并附加省略号
        - 输入为空（None / 全空白）返回 None
    """
    if not user_query:
        return None
    text = user_query.strip()
    if not text:
        return None
    first_line = text.splitlines()[0].strip()
    if not first_line:
        return None
    if len(first_line) > max_len:
        return first_line[:max_len] + _ELLIPSIS
    return first_line


def update_session_title_if_empty(session_id: UUID, user_query: str | None) -> bool:
    """根据首轮 user_query 派生标题并幂等回填到 session。

    用于 chat writeback_step：仅当 session 当前无标题（NULL / 空串）时写入。
    异常被吞并仅记录日志，绝不影响主链路。
    """
    try:
        title = derive_title_from_query(user_query)
        if title is None:
            return False
        return repository.update_title_if_empty(session_id, title)
    except Exception as exc:  # noqa: BLE001
        logger.warning("session title backfill failed (session_id=%s): %s", session_id, exc)
        return False


def create_session(req: SessionCreate) -> SessionResponse:
    row = repository.create(user_id=req.user_id, title=req.title)
    return SessionResponse(**row)


def list_sessions(user_id: UUID, limit: int = 50, offset: int = 0) -> list[SessionListItem]:
    rows = repository.list_by_user(user_id=user_id, limit=limit, offset=offset)
    return [SessionListItem(**r) for r in rows]


def get_session_detail(session_id: UUID) -> SessionDetail:
    session_row = repository.get(session_id)
    if session_row is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="session not found")
    turn_rows = repository.list_turns(session_id)
    return SessionDetail(
        **session_row,
        turns=[SessionTurnItem(**t) for t in turn_rows],
    )


def get_or_create_default_session(user_id: UUID) -> SessionResponse:
    """获取或创建用户的默认 Relay 会话。

    策略：
        - 查找标题为 "[Relay Default]" 的会话
        - 不存在则创建
        - 用于中转接口的固定会话复用

    Args:
        user_id: 用户 ID

    Returns:
        默认会话对象
    """
    default_title = "[Relay Default]"

    # 查找现有默认会话
    rows = repository.list_by_user(user_id=user_id, limit=1000, offset=0)
    for row in rows:
        if row.get("title") == default_title:
            return SessionResponse(**row)

    # 不存在则创建
    row = repository.create(user_id=user_id, title=default_title)
    logger.info("Created default relay session for user_id=%s, session_id=%s", user_id, row["id"])
    return SessionResponse(**row)
