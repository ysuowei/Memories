"""数据库连接：PostgreSQL + Milvus + Redis。

懒初始化：模块 import 不会触发任何网络连接；
首次访问对应 getter 或在 main.py lifespan 中显式调用 connect_all() 才会建立连接。
失败不抛异常，只在日志中告警，避免 docker 未起时 FastAPI 无法启动。
"""
from __future__ import annotations

import logging
from typing import Optional
from urllib.parse import urlparse

import psycopg2
import redis as redis_lib
from psycopg2.extensions import connection as PGConnection
from pymilvus import connections as milvus_conn

from app.shared import config

logger = logging.getLogger(__name__)

_pg_conn: Optional[PGConnection] = None
_redis_client: Optional[redis_lib.Redis] = None
_MILVUS_ALIAS = "default"


def get_postgres() -> PGConnection:
    global _pg_conn
    if _pg_conn is None or _pg_conn.closed:
        _pg_conn = psycopg2.connect(config.POSTGRES_URL)
    return _pg_conn


def get_redis() -> redis_lib.Redis:
    global _redis_client
    if _redis_client is None:
        _redis_client = redis_lib.Redis.from_url(config.REDIS_URL, decode_responses=True)
    return _redis_client


def _milvus_alias_in_use() -> bool:
    """兼容不同 pymilvus 版本：list_connections() 可能返回 list[str] 或 list[tuple[str, ...]]"""
    try:
        existing = milvus_conn.list_connections()
    except Exception:  # noqa: BLE001
        return False
    for item in existing or []:
        name = item[0] if isinstance(item, tuple) else item
        if name == _MILVUS_ALIAS:
            return True
    return False


def get_milvus_alias() -> str:
    if not _milvus_alias_in_use():
        parsed = urlparse(config.MILVUS_URI)
        milvus_conn.connect(
            alias=_MILVUS_ALIAS,
            host=parsed.hostname or "localhost",
            port=str(parsed.port or 19530),
        )
    return _MILVUS_ALIAS


def connect_all() -> dict[str, bool]:
    """启动时调用，尝试建立全部连接；返回各服务是否成功。失败不抛异常。"""
    status: dict[str, bool] = {}
    for name, fn in (
        ("postgres", get_postgres),
        ("redis", get_redis),
        ("milvus", get_milvus_alias),
    ):
        try:
            fn()
            status[name] = True
            logger.info("connected: %s", name)
        except Exception as exc:  # noqa: BLE001
            status[name] = False
            logger.warning("connect failed: %s: %s", name, exc)
    return status


def close_all() -> None:
    global _pg_conn, _redis_client
    if _pg_conn is not None and not _pg_conn.closed:
        try:
            _pg_conn.close()
        except Exception:  # noqa: BLE001
            pass
    _pg_conn = None
    if _redis_client is not None:
        try:
            _redis_client.close()
        except Exception:  # noqa: BLE001
            pass
    _redis_client = None
    try:
        milvus_conn.disconnect(_MILVUS_ALIAS)
    except Exception:  # noqa: BLE001
        pass
