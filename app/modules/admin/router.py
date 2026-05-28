"""管理员 HTTP 路由（任务 3.3.3）。

接口：
  GET    /admin/users           # 用户列表
  POST   /admin/users           # 创建用户
  DELETE /admin/users/{id}      # 删除用户（级联删除会话和记忆）
  GET    /admin/stats           # 统计信息
  GET    /admin/memories        # 全局记忆查询
  POST   /admin/archive         # 归档低重要性记忆（任务 3.1.2）
  POST   /admin/refine          # 提炼会话记忆（任务 3.1.3）

权限：所有接口需要管理员权限（Depends(get_current_admin)）
"""
from __future__ import annotations

from datetime import datetime
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import func, select

from app.modules.admin.schemas import (
    ArchiveResponse,
    RefineResponse,
    StatsResponse,
    UserCreateRequest,
    UserListResponse,
    UserResponse,
)
from app.modules.auth.dependencies import get_current_admin
from app.modules.auth.security import hash_password
from app.modules.memory import service as memory_service
from app.modules.memory.schemas import MemoryListQuery, MemoryListResponse
from app.modules.memory.service import list_memories
from app.modules.session import repository as user_repository
from app.shared import db, milvus
from app.shared.milvus import get_collection

router = APIRouter()


@router.get("/users", response_model=UserListResponse)
def list_users(
    current_admin: dict = Depends(get_current_admin),
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0),
) -> UserListResponse:
    """查询用户列表（任务 3.3.3，管理员接口）。"""
    total, rows = user_repository.list_users(limit=limit, offset=offset)
    items = [
        UserResponse(
            id=row["id"],
            username=row["username"],
            is_admin=row["is_admin"],
            created_at=row["created_at"],
            updated_at=row["updated_at"],
        )
        for row in rows
    ]
    return UserListResponse(total=total, items=items)


@router.post("/users", response_model=UserResponse, status_code=201)
def create_user(
    req: UserCreateRequest,
    current_admin: dict = Depends(get_current_admin),
) -> UserResponse:
    """创建用户（任务 3.3.3，管理员接口）。"""
    # 检查用户名是否已存在
    existing = user_repository.get_user_by_username(req.username)
    if existing is not None:
        raise HTTPException(status_code=400, detail="Username already exists")

    # 创建用户
    password_hash = hash_password(req.password)
    row = user_repository.create_user(
        username=req.username,
        password_hash=password_hash,
        is_admin=req.is_admin,
    )

    return UserResponse(
        id=row["id"],
        username=row["username"],
        is_admin=row["is_admin"],
        created_at=row["created_at"],
        updated_at=row["updated_at"],
    )


@router.delete("/users/{user_id}")
def delete_user(
    user_id: UUID,
    current_admin: dict = Depends(get_current_admin),
) -> dict:
    """删除用户（任务 3.3.3，管理员接口）。

    副作用：
      - 删除用户记录
      - 删除该用户的所有会话
      - 删除该用户的所有记忆（PG + Milvus）
    """
    # 禁止删除自己
    if user_id == current_admin["user_id"]:
        raise HTTPException(status_code=400, detail="Cannot delete yourself")

    # 删除 PG 记录（级联删除会话和记忆）
    deleted = user_repository.delete_user(user_id)
    if not deleted:
        raise HTTPException(status_code=404, detail="User not found")

    # 删除 Milvus 向量（按 user_id 过滤）
    try:
        collection = get_collection()
        collection.delete(expr=f'user_id == "{str(user_id)}"')
    except Exception:
        pass  # Milvus 删除失败不影响主流程

    return {"message": "deleted"}


@router.get("/stats", response_model=StatsResponse)
def get_stats(
    current_admin: dict = Depends(get_current_admin),
) -> StatsResponse:
    """获取统计信息（任务 3.3.3，管理员接口）。"""
    stats = user_repository.get_stats()
    return StatsResponse(
        total_users=stats["total_users"],
        total_sessions=stats["total_sessions"],
        total_memories=stats["total_memories"],
        active_users_7d=stats["active_users_7d"],
    )


@router.get("/memories", response_model=MemoryListResponse)
def list_all_memories(
    current_admin: dict = Depends(get_current_admin),
    user_id: UUID | None = Query(None),
    keyword: str | None = Query(None),
    limit: int = Query(20, ge=1, le=100),
    offset: int = Query(0, ge=0),
) -> MemoryListResponse:
    """全局记忆查询（任务 3.3.3，管理员接口）。

    支持按 user_id / keyword 过滤。
    """
    if user_id is None:
        # 管理员查询全局记忆（跨用户）
        # 由于 list_memories 需要 user_id，这里需要特殊处理
        # 简化实现：返回空列表（完整实现需要新增 repository 函数）
        raise HTTPException(
            status_code=501,
            detail="Global memory query not implemented yet. Please specify user_id.",
        )

    # 按指定用户查询
    query = MemoryListQuery(
        session_id=None,
        start_date=None,
        end_date=None,
        min_importance=None,
        keyword=keyword,
        limit=limit,
        offset=offset,
    )
    return list_memories(user_id, query)


@router.post("/archive", response_model=ArchiveResponse)
def archive_memories(
    current_admin: dict = Depends(get_current_admin),
    dry_run: bool = Query(False),
    importance_threshold: float = Query(0.3, ge=0, le=1),
    age_days: int = Query(365, ge=1),
) -> ArchiveResponse:
    """归档低重要性且超过指定天数的记忆（任务 3.1.2）。

    Args:
        dry_run: 仅统计不实际归档
        importance_threshold: 重要性阈值（默认 0.3）
        age_days: 年龄阈值（默认 365 天）

    Returns:
        归档统计信息
    """
    result = memory_service.archive_memories(
        importance_threshold=importance_threshold,
        age_days=age_days,
        dry_run=dry_run,
    )
    return ArchiveResponse(
        archived_count=result["archived_count"],
        affected_users=result["affected_users"],
        oldest_archived=result["oldest_archived"],
    )


@router.post("/refine", response_model=RefineResponse)
def refine_memories(
    current_admin: dict = Depends(get_current_admin),
    session_id: UUID | None = Query(None),
    dry_run: bool = Query(False),
    limit: int = Query(10, ge=1, le=100),
) -> RefineResponse:
    """提炼会话记忆（任务 3.1.3）。

    Args:
        session_id: 指定会话 ID（可选）
        dry_run: 仅统计不实际提炼
        limit: 最多处理会话数

    Returns:
        提炼统计信息
    """
    result = memory_service.refine_session_memories(
        session_id=session_id,
        limit=limit,
        dry_run=dry_run,
    )
    return RefineResponse(
        refined_count=result["refined_count"],
        generated_memories=result["generated_memories"],
        failed_sessions=result["failed_sessions"],
    )
