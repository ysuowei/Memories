"""JWT 编码/解码、密码哈希/验证（任务 3.3.1）。"""
from __future__ import annotations

from datetime import datetime, timedelta
from uuid import UUID

from jose import JWTError, jwt
from passlib.context import CryptContext

from app.shared import config

# 密码哈希上下文（bcrypt）
pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")


def hash_password(password: str) -> str:
    """生成密码哈希。

    Args:
        password: 明文密码

    Returns:
        bcrypt 哈希字符串
    """
    return pwd_context.hash(password)


def verify_password(plain_password: str, hashed_password: str) -> bool:
    """验证密码。

    Args:
        plain_password: 明文密码
        hashed_password: bcrypt 哈希

    Returns:
        密码是否匹配
    """
    return pwd_context.verify(plain_password, hashed_password)


def create_access_token(user_id: UUID, username: str, is_admin: bool) -> str:
    """生成 JWT access token。

    Args:
        user_id: 用户 ID
        username: 用户名
        is_admin: 是否管理员

    Returns:
        JWT token 字符串
    """
    expire = datetime.utcnow() + timedelta(days=config.JWT_EXPIRE_DAYS)
    payload = {
        "sub": str(user_id),
        "username": username,
        "is_admin": is_admin,
        "exp": expire,
    }
    return jwt.encode(payload, config.JWT_SECRET_KEY, algorithm=config.JWT_ALGORITHM)


def decode_access_token(token: str) -> dict | None:
    """解码 JWT token，返回 payload。

    Args:
        token: JWT token 字符串

    Returns:
        payload 字典，若 token 无效或过期返回 None
    """
    try:
        payload = jwt.decode(
            token,
            config.JWT_SECRET_KEY,
            algorithms=[config.JWT_ALGORITHM],
        )
        return payload
    except JWTError:
        return None
