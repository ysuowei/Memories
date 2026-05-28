"""认证模块的请求 / 响应模型（任务 3.3.1）。"""
from __future__ import annotations

from uuid import UUID

from pydantic import BaseModel, Field


class LoginRequest(BaseModel):
    """登录请求。"""
    username: str = Field(..., min_length=1)
    password: str = Field(..., min_length=1)


class TokenResponse(BaseModel):
    """登录响应（JWT token）。"""
    access_token: str
    token_type: str = "bearer"
    user_id: UUID
    username: str
    is_admin: bool
