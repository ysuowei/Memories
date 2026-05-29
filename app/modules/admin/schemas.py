"""管理员模块的请求 / 响应模型（任务 3.3.3）。"""
from __future__ import annotations

from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


class UserResponse(BaseModel):
    """用户信息响应。"""
    model_config = ConfigDict(from_attributes=True, populate_by_name=True)

    user_id: UUID = Field(alias="id", serialization_alias="user_id")
    username: str
    is_admin: bool
    created_at: datetime
    updated_at: datetime


class UserCreateRequest(BaseModel):
    """创建用户请求。"""
    username: str = Field(..., min_length=3, max_length=50)
    password: str = Field(..., min_length=6)
    is_admin: bool = False


class UserListResponse(BaseModel):
    """用户列表响应。"""
    total: int
    items: list[UserResponse]


class StatsResponse(BaseModel):
    """统计信息响应。"""
    total_users: int
    total_sessions: int
    total_memories: int
    active_users_7d: int


class ArchiveResponse(BaseModel):
    """归档响应（任务 3.1.2）。"""
    archived_count: int
    affected_users: int
    oldest_archived: datetime | None


class RefineResponse(BaseModel):
    """提炼响应（任务 3.1.3）。"""
    refined_count: int
    generated_memories: int
    failed_sessions: list[UUID]
