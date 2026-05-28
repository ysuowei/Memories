"""session 模块的 FastAPI 路由。

挂载点由 app/main.py 显式 include_router 决定（不在本文件配置 prefix）。
"""
from __future__ import annotations

from uuid import UUID

from fastapi import APIRouter, Query

from app.modules.session import service
from app.modules.session.schemas import (
    SessionCreate,
    SessionDetail,
    SessionListItem,
    SessionResponse,
)

router = APIRouter()


@router.post("", response_model=SessionResponse, status_code=201)
def create_session(req: SessionCreate) -> SessionResponse:
    return service.create_session(req)


@router.get("", response_model=list[SessionListItem])
def list_sessions(
    user_id: UUID = Query(...),
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0),
) -> list[SessionListItem]:
    return service.list_sessions(user_id=user_id, limit=limit, offset=offset)


@router.get("/{session_id}", response_model=SessionDetail)
def get_session(session_id: UUID) -> SessionDetail:
    return service.get_session_detail(session_id)
