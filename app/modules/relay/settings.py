"""中转接口设置管理：relay_settings 表 CRUD + Redis 缓存。"""
from __future__ import annotations

import json
import logging
from typing import Any

from sqlalchemy import text

from app.shared import database
from app.shared import db as shared_db

logger = logging.getLogger(__name__)

_CACHE_KEY = "relay_settings"
_CACHE_TTL = 60


def _get_all_from_db() -> dict[str, Any]:
    engine = shared_db.get_engine()
    with engine.connect() as conn:
        rows = conn.execute(text("SELECT key, value FROM relay_settings")).fetchall()
    return {row[0]: row[1] for row in rows}


def get_settings() -> dict[str, Any]:
    try:
        redis = database.get_redis()
        raw = redis.get(_CACHE_KEY)
        if raw is not None:
            return json.loads(raw)
    except Exception:  # noqa: BLE001
        pass

    data = _get_all_from_db()
    result = {
        "auth_enabled": data.get("auth_enabled", False),
        "rag_enabled": data.get("rag_enabled", False),
        "ip_whitelist": data.get("ip_whitelist", []),
        "default_session_id": data.get("default_session_id"),
    }
    try:
        database.get_redis().set(_CACHE_KEY, json.dumps(result), ex=_CACHE_TTL)
    except Exception:  # noqa: BLE001
        pass
    return result


def update_settings(updates: dict[str, Any]) -> dict[str, Any]:
    engine = shared_db.get_engine()
    with engine.begin() as conn:
        for key, value in updates.items():
            if key not in ("auth_enabled", "rag_enabled", "ip_whitelist", "default_session_id"):
                continue
            conn.execute(
                text(
                    """
                    INSERT INTO relay_settings (key, value, updated_at)
                    VALUES (:key, :val, now())
                    ON CONFLICT (key) DO UPDATE SET value = EXCLUDED.value, updated_at = now()
                    """
                ),
                {"key": key, "val": json.dumps(value)},
            )
    _invalidate_cache()
    return get_settings()


def _invalidate_cache() -> None:
    try:
        database.get_redis().delete(_CACHE_KEY)
    except Exception:  # noqa: BLE001
        pass
