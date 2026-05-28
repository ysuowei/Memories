"""旧的通用数据库连接模块——本轮已收敛到分离的模块：

- PostgreSQL → app/shared/db.py（SQLAlchemy Core 引擎）
- Milvus     → app/shared/milvus.py（集合定义 + 连接管理）
- Redis      → 本文件保留（短期记忆缓存层尚未到拆分时机，3.1.1 任务到来时可独立成
               app/shared/cache.py，再删本文件）

向后兼容：connect_all / close_all 仍可调用，但只覆盖 Redis；其余请改用各自模块。
"""
from __future__ import annotations

import logging
from typing import Optional

import redis as redis_lib

from app.shared import config

logger = logging.getLogger(__name__)

_redis_client: Optional[redis_lib.Redis] = None


def get_redis() -> redis_lib.Redis:
    global _redis_client
    if _redis_client is None:
        _redis_client = redis_lib.Redis.from_url(config.REDIS_URL, decode_responses=True)
    return _redis_client


def connect_all() -> dict[str, bool]:
    status: dict[str, bool] = {}
    try:
        get_redis()
        status["redis"] = True
        logger.info("connected: redis")
    except Exception as exc:  # noqa: BLE001
        status["redis"] = False
        logger.warning("connect failed: redis: %s", exc)
    return status


def close_all() -> None:
    global _redis_client
    if _redis_client is not None:
        try:
            _redis_client.close()
        except Exception:  # noqa: BLE001
            pass
    _redis_client = None
