"""session 模块的业务编排：dict → Pydantic 转换、参数校验。"""
from __future__ import annotations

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
