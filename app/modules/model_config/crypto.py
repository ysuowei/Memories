"""api_key 对称加密（Fernet）。

密钥来源：环境变量 MODEL_CONFIG_FERNET_KEY。
- 未配置时退化到 JWT_SECRET_KEY 派生（base64-urlsafe(sha256)），保证开箱即用
- 生产环境强烈建议显式设置：python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"

只暴露 encrypt / decrypt 两个函数，业务层不感知 Fernet 细节。
"""
from __future__ import annotations

import base64
import functools
import hashlib
import logging
import os

from cryptography.fernet import Fernet, InvalidToken

from app.shared import config
from app.shared.exceptions import ConfigError

logger = logging.getLogger(__name__)


@functools.lru_cache(maxsize=1)
def _get_fernet() -> Fernet:
    raw = os.getenv("MODEL_CONFIG_FERNET_KEY", "").strip()
    if raw:
        try:
            return Fernet(raw.encode("utf-8"))
        except (ValueError, TypeError) as exc:
            raise ConfigError(f"MODEL_CONFIG_FERNET_KEY invalid: {exc}") from exc

    # fallback：从 JWT_SECRET_KEY 派生（开发期开箱即用）
    fallback = config.JWT_SECRET_KEY.encode("utf-8")
    if not fallback:
        raise ConfigError(
            "MODEL_CONFIG_FERNET_KEY not set and JWT_SECRET_KEY empty; cannot derive encryption key"
        )
    derived = base64.urlsafe_b64encode(hashlib.sha256(fallback).digest())
    logger.warning(
        "MODEL_CONFIG_FERNET_KEY not configured; deriving from JWT_SECRET_KEY (dev only)"
    )
    return Fernet(derived)


def encrypt(plaintext: str) -> str:
    if plaintext is None:
        raise ValueError("encrypt() requires non-None plaintext")
    return _get_fernet().encrypt(plaintext.encode("utf-8")).decode("utf-8")


def decrypt(ciphertext: str) -> str:
    if not ciphertext:
        return ""
    try:
        return _get_fernet().decrypt(ciphertext.encode("utf-8")).decode("utf-8")
    except InvalidToken as exc:
        raise ConfigError("model api_key decryption failed: ciphertext invalid") from exc
