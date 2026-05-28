"""session 模块的 FastAPI 路由。

挂载点由 app/main.py 显式 include_router 决定（不在本文件配置 prefix）。

任务 3.3.2：改造为从 JWT token 提取 user_id，移除 Query 参数中的 user_id。
"""
from __future__ import annotations

from uuid import UUID

from fastapi import APIRouter, Depends, Query

from app.modules.auth.dependencies import get_current_user
from app.modules.session import service
from app.modules.session.schemas import (
    SessionCreate,
    SessionDetail,
    SessionListItem,
    SessionResponse,
)

router = APIRouter()


@router.post("", response_model=SessionResponse, status_code=201)
def create_session(
    req: SessionCreate,
    current_user: dict = Depends(get_current_user),
) -> SessionResponse:
    """创建会话（任务 3.3.2：从 JWT token 提取 user_id）。"""
    # 覆盖请求体中的 user_id，强制使用 token 中的 user_id
    req.user_id = current_user["user_id"]
    return service.create_session(req)


@router.get("", response_model=list[SessionListItem])
def list_sessions(
    current_user: dict = Depends(get_current_user),
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0),
) -> list[SessionListItem]:
    """查询会话列表（任务 3.3.2：从 JWT token 提取 user_id）。"""
    return service.list_sessions(user_id=current_user["user_id"], limit=limit, offset=offset)


@router.get("/{session_id}", response_model=SessionDetail)
def get_session(
    session_id: UUID,
    current_user: dict = Depends(get_current_user),
) -> SessionDetail:
    """查询会话详情（任务 3.3.2：从 JWT token 提取 user_id）。"""
    # TODO: 验证 session 是否属于当前用户
    return service.get_session_detail(session_id)
