"""认证 HTTP 路由（任务 3.3.1）。

接口：
  POST /auth/login  # 用户登录，返回 JWT token
"""
from __future__ import annotations

from fastapi import APIRouter, HTTPException, status

from app.modules.auth.schemas import LoginRequest, TokenResponse
from app.modules.auth.security import create_access_token, verify_password
from app.modules.session import repository as user_repository

router = APIRouter()


@router.post("/login", response_model=TokenResponse)
def login(req: LoginRequest) -> TokenResponse:
    """用户登录（任务 3.3.1）。

    验证 username + password，返回 JWT token。

    Args:
        req: 登录请求（username + password）

    Returns:
        TokenResponse（access_token + 用户信息）

    Raises:
        HTTPException 401: 用户名或密码错误
    """
    # 1. 查询用户
    user = user_repository.get_user_by_username(req.username)
    if user is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid username or password",
        )

    # 2. 验证密码
    if not verify_password(req.password, user["password_hash"]):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid username or password",
        )

    # 3. 生成 token
    token = create_access_token(
        user_id=user["id"],
        username=user["username"],
        is_admin=user["is_admin"],
    )

    return TokenResponse(
        access_token=token,
        user_id=user["id"],
        username=user["username"],
        is_admin=user["is_admin"],
    )
