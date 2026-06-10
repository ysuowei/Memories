"""Redis 短期记忆缓存（任务 3.1.1）。

当前会话最近 N 轮对话缓存到 Redis，TTL 1 小时，加速高频查询。
数据结构：Redis List，key 格式 `session:{session_id}:recent`。
"""
from __future__ import annotations

import json
import logging
from datetime import datetime
from typing import TYPE_CHECKING
from uuid import UUID

from app.shared import config, database

if TYPE_CHECKING:
    from redis import Redis

logger = logging.getLogger(__name__)


def _get_key(session_id: UUID) -> str:
    return f"session:{session_id}:recent"


def push_recent(
    session_id: UUID,
    *,
    memory_id: UUID,
    user_query: str,
    ai_response: str,
    summary: str | None,
    importance_score: float,
    created_at: datetime,
    is_archived: bool = False,
) -> None:
    """将新记忆推入会话的 Redis 缓存（LPUSH + LTRIM + EXPIRE）。

    Args:
        session_id: 会话 ID
        memory_id: 记忆 ID
        user_query: 用户问题
        ai_response: AI 回答
        summary: 摘要（可选）
        importance_score: 重要性评分
        created_at: 创建时间
        is_archived: 是否已归档
    """
    try:
        redis: Redis = database.get_redis()
        key = _get_key(session_id)
        payload = json.dumps(
            {
                "memory_id": str(memory_id),
                "user_query": user_query,
                "ai_response": ai_response,
                "summary": summary,
                "importance_score": importance_score,
                "created_at": created_at.isoformat(),
                "is_archived": is_archived,
            },
            ensure_ascii=False,
        )
        redis.lpush(key, payload)
        redis.ltrim(key, 0, config.REDIS_RECENT_TURNS_LIMIT - 1)
        redis.expire(key, config.REDIS_CACHE_TTL)
    except Exception as exc:  # noqa: BLE001
        logger.warning("push_recent failed for session=%s: %s", session_id, exc)


def get_recent(session_id: UUID) -> list[dict]:
    """获取会话的 Redis 缓存记忆（LRANGE 0 -1）。

    Args:
        session_id: 会话 ID

    Returns:
        记忆字典列表，按时间倒序（最新在前）
    """
    try:
        redis: Redis = database.get_redis()
        key = _get_key(session_id)
        raw_list = redis.lrange(key, 0, -1)
        result = []
        for raw in raw_list:
            try:
                result.append(json.loads(raw))
            except json.JSONDecodeError:
                logger.warning("invalid json in redis key=%s: %s", key, raw)
        return result
    except Exception as exc:  # noqa: BLE001
        logger.warning("get_recent failed for session=%s: %s", session_id, exc)
        return []


def clear_recent(session_id: UUID) -> None:
    """清空会话的 Redis 缓存（DEL key）。

    Args:
        session_id: 会话 ID
    """
    try:
        redis: Redis = database.get_redis()
        key = _get_key(session_id)
        redis.delete(key)
    except Exception as exc:  # noqa: BLE001
        logger.warning("clear_recent failed for session=%s: %s", session_id, exc)
