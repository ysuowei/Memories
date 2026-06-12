"""中转接口认证：API Key + IP 白名单。"""
from __future__ import annotations

import hashlib
import logging
import secrets
from uuid import UUID

from fastapi import HTTPException, Request
from sqlalchemy import text

from app.shared import db as shared_db
from app.modules.relay.settings import get_settings

logger = logging.getLogger(__name__)

_KEY_PREFIX = "sk-relay-"


def _hash_key(api_key: str) -> str:
    return hashlib.sha256(api_key.encode()).hexdigest()


def generate_api_key(user_id: UUID, name: str = "") -> dict:
    raw = _KEY_PREFIX + secrets.token_hex(32)
    key_hash = _hash_key(raw)
    key_prefix = raw[:12]
    engine = shared_db.get_engine()
    with engine.begin() as conn:
        row = conn.execute(
            text(
                """
                INSERT INTO relay_api_keys (user_id, key_hash, key_prefix, name)
                VALUES (:uid, :kh, :kp, :name)
                RETURNING id, created_at
                """
            ),
            {"uid": str(user_id), "kh": key_hash, "kp": key_prefix, "name": name},
        ).fetchone()
    return {
        "id": row[0],
        "key": raw,
        "key_prefix": key_prefix,
        "name": name,
        "user_id": str(user_id),
        "created_at": row[1].isoformat(),
    }


def list_api_keys() -> list[dict]:
    engine = shared_db.get_engine()
    with engine.connect() as conn:
        rows = conn.execute(
            text(
                """
                SELECT k.id, k.user_id, k.key_prefix, k.name, k.enabled,
                       k.created_at, k.last_used_at, u.username
                FROM relay_api_keys k
                JOIN users u ON u.id = k.user_id
                ORDER BY k.created_at DESC
                """
            )
        ).fetchall()
    return [
        {
            "id": r[0],
            "user_id": str(r[1]),
            "key_prefix": r[2],
            "name": r[3],
            "enabled": r[4],
            "created_at": r[5].isoformat() if r[5] else None,
            "last_used_at": r[6].isoformat() if r[6] else None,
            "username": r[7],
        }
        for r in rows
    ]


def delete_api_key(key_id: UUID) -> bool:
    engine = shared_db.get_engine()
    with engine.begin() as conn:
        result = conn.execute(
            text("DELETE FROM relay_api_keys WHERE id = :id"),
            {"id": str(key_id)},
        )
    return result.rowcount > 0


def toggle_api_key(key_id: UUID, enabled: bool) -> bool:
    engine = shared_db.get_engine()
    with engine.begin() as conn:
        result = conn.execute(
            text("UPDATE relay_api_keys SET enabled = :en WHERE id = :id"),
            {"en": enabled, "id": str(key_id)},
        )
    return result.rowcount > 0


def _verify_api_key(api_key: str) -> UUID | None:
    key_hash = _hash_key(api_key)
    engine = shared_db.get_engine()
    with engine.begin() as conn:
        row = conn.execute(
            text(
                """
                UPDATE relay_api_keys
                SET last_used_at = now()
                WHERE key_hash = :kh AND enabled = true
                RETURNING user_id
                """
            ),
            {"kh": key_hash},
        ).fetchone()
    if row is None:
        return None
    return UUID(str(row[0]))


def verify_relay_access(request: Request) -> UUID | None:
    settings = get_settings()

    whitelist = settings.get("ip_whitelist", [])
    if whitelist:
        client_ip = request.client.host if request.client else ""
        if client_ip not in whitelist:
            raise HTTPException(status_code=403, detail="IP not in whitelist")

    if not settings.get("auth_enabled", False):
        return None

    auth_header = request.headers.get("Authorization", "")
    if not auth_header.startswith("Bearer "):
        raise HTTPException(status_code=401, detail="Missing API key")
    api_key = auth_header[7:]

    user_id = _verify_api_key(api_key)
    if user_id is None:
        raise HTTPException(status_code=401, detail="Invalid API key")
    return user_id
