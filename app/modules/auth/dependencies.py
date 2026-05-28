"""FastAPI 依赖注入：从 JWT token 提取当前用户（任务 3.3.1）。"""
from __future__ import annotations

from uuid import UUID

from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from app.modules.auth.security import decode_access_token

security = HTTPBearer()


def get_current_user(
    credentials: HTTPAuthorizationCredentials = Depends(security),
) -> dict:
    """从 JWT token 中提取当前用户信息。

    Args:
        credentials: HTTP Bearer token

    Returns:
        {"user_id": UUID, "username": str, "is_admin": bool}

    Raises:
        HTTPException 401: token 无效或过期
    """
    token = credentials.credentials
    payload = decode_access_token(token)
    if payload is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired token",
            headers={"WWW-Authenticate": "Bearer"},
        )

    try:
        user_id = UUID(payload["sub"])
    except (KeyError, ValueError):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid token payload",
            headers={"WWW-Authenticate": "Bearer"},
        )

    return {
        "user_id": user_id,
        "username": payload.get("username", ""),
        "is_admin": payload.get("is_admin", False),
    }


def get_current_admin(current_user: dict = Depends(get_current_user)) -> dict:
    """验证当前用户是管理员。

    Args:
        current_user: 当前用户信息（由 get_current_user 注入）

    Returns:
        当前用户信息

    Raises:
        HTTPException 403: 非管理员
    """
    if not current_user["is_admin"]:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Admin access required",
        )
    return current_user
