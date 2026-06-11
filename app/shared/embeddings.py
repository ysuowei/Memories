"""远程嵌入服务封装。

任务 2.2.1：接入 OpenAI 兼容的嵌入端点（默认 SiliconFlow）。
- 同步接口：embed / embed_batch
- 自动分片：超出 EMBEDDING_BATCH_SIZE 时按批拆分
- 维度校验：返回向量长度必须 == EMBEDDING_DIM，否则视为远端协议异常

任务 4.1.2 嵌入模型优化：
- 双层缓存：内存 LRU（热点） + Redis（跨进程共享）
- 批量去重：embed_batch 内相同文本只调用一次
- 命中率统计：通过日志暴露

签名保持与任务 2.1 占位版兼容（list[float]），memory/service.py 调用点无需改动。
"""
from __future__ import annotations

import hashlib
import json
import logging
from collections import OrderedDict
from typing import Any

import httpx

from app.shared import config, database, http_client
from app.shared.exceptions import ConfigError, RemoteServiceError

logger = logging.getLogger(__name__)

# ── 缓存层 ────────────────────────────────────────────────
_LRU_MAX = 1024  # 内存 LRU 最多缓存 1024 条向量（~4MB @1024dim）
_lru: "OrderedDict[str, list[float]]" = OrderedDict()
_REDIS_PREFIX = "embed:"
_REDIS_TTL_SECONDS = 7 * 24 * 3600  # 7 天

# 命中率统计
_stats = {"lru_hit": 0, "redis_hit": 0, "miss": 0}


def _cache_key(text: str, model: str) -> str:
    """嵌入缓存 key：model + sha256(text)。模型变更时缓存自动失效。"""
    h = hashlib.sha256(text.encode("utf-8")).hexdigest()
    return f"{model}:{h}"


def _lru_get(key: str) -> list[float] | None:
    if key in _lru:
        _lru.move_to_end(key)
        return _lru[key]
    return None


def _lru_put(key: str, vec: list[float]) -> None:
    if key in _lru:
        _lru.move_to_end(key)
        _lru[key] = vec
        return
    _lru[key] = vec
    if len(_lru) > _LRU_MAX:
        _lru.popitem(last=False)


def _redis_get(key: str) -> list[float] | None:
    try:
        client = database.get_redis()
        raw = client.get(_REDIS_PREFIX + key)
        if raw is None:
            return None
        return json.loads(raw)
    except Exception as exc:  # noqa: BLE001
        logger.debug("redis embed cache get failed: %s", exc)
        return None


def _redis_put(key: str, vec: list[float]) -> None:
    try:
        client = database.get_redis()
        client.set(_REDIS_PREFIX + key, json.dumps(vec), ex=_REDIS_TTL_SECONDS)
    except Exception as exc:  # noqa: BLE001
        logger.debug("redis embed cache put failed: %s", exc)


def _cache_lookup(text: str, model: str) -> list[float] | None:
    """两级查询：LRU → Redis。命中后回填 LRU。"""
    key = _cache_key(text, model)
    vec = _lru_get(key)
    if vec is not None:
        _stats["lru_hit"] += 1
        return vec
    vec = _redis_get(key)
    if vec is not None:
        _stats["redis_hit"] += 1
        _lru_put(key, vec)
        return vec
    _stats["miss"] += 1
    return None


def _cache_store(text: str, vec: list[float], model: str) -> None:
    key = _cache_key(text, model)
    _lru_put(key, vec)
    _redis_put(key, vec)


def get_cache_stats() -> dict[str, int]:
    """返回累计命中率统计（监控用）。"""
    total = sum(_stats.values())
    if total == 0:
        return {**_stats, "hit_rate_pct": 0}
    hits = _stats["lru_hit"] + _stats["redis_hit"]
    return {**_stats, "hit_rate_pct": round(hits * 100 / total, 1)}


def _require_provider():
    """惰性导入避免与 model_config 模块循环依赖。"""
    from app.modules.model_config import service as model_config_service

    return model_config_service.get_active_provider("embedding")


def _post_embeddings(inputs: list[str]) -> tuple[list[list[float]], str]:
    """单次远端请求；不分片，由 embed_batch 控制分片粒度。

    Returns:
        (vectors, model_name) — 调用方需要 model_name 用作缓存 key。
    """
    provider = _require_provider()
    if not provider.api_key:
        raise ConfigError("active embedding api_key is empty")

    url = provider.base_url.rstrip("/") + "/embeddings"
    payload: dict[str, Any] = {
        "model": provider.model_name,
        "input": inputs,
    }
    headers = {
        "Authorization": f"Bearer {provider.api_key}",
        "Content-Type": "application/json",
    }
    try:
        response = http_client.get_client().post(
            url,
            json=payload,
            headers=headers,
            timeout=config.EMBEDDING_TIMEOUT_SECONDS,
        )
    except httpx.HTTPError as exc:
        raise RemoteServiceError("embeddings", f"request failed: {exc}") from exc

    if response.status_code >= 400:
        raise RemoteServiceError(
            "embeddings",
            f"http {response.status_code}: {response.text[:200]}",
            status_code=response.status_code,
        )

    try:
        body = response.json()
        data = body["data"]
        vectors = [item["embedding"] for item in data]
    except (KeyError, ValueError, TypeError) as exc:
        raise RemoteServiceError("embeddings", f"invalid response body: {exc}") from exc

    if len(vectors) != len(inputs):
        raise RemoteServiceError(
            "embeddings",
            f"vector count mismatch: expected {len(inputs)}, got {len(vectors)}",
        )
    for vec in vectors:
        if len(vec) != config.EMBEDDING_DIM:
            raise RemoteServiceError(
                "embeddings",
                f"vector dim mismatch: expected {config.EMBEDDING_DIM}, got {len(vec)}",
            )
    return vectors, provider.model_name


def embed(text: str) -> list[float]:
    """单条嵌入。命中缓存直接返回，否则远端调用并回写缓存。"""
    if not text:
        raise ValueError("embed() requires non-empty text")
    # 先取 active model 名以构造缓存 key（避免命中其他模型缓存）
    from app.modules.model_config import service as model_config_service

    provider = model_config_service.get_active_provider("embedding")
    cached = _cache_lookup(text, provider.model_name)
    if cached is not None:
        return cached
    vectors, model_name = _post_embeddings([text])
    _cache_store(text, vectors[0], model_name)
    return vectors[0]


def embed_batch(texts: list[str]) -> list[list[float]]:
    """批量嵌入。

    优化策略（任务 4.1.2）：
    1. 先查缓存，未命中的进入待请求列表
    2. 批内去重：相同文本只远端调用一次
    3. 按 EMBEDDING_BATCH_SIZE 分片调用
    4. 结果按入参顺序回填 + 写回缓存
    """
    if not texts:
        return []

    from app.modules.model_config import service as model_config_service

    active_model = model_config_service.get_active_provider("embedding").model_name

    # 先查缓存 + 批内去重
    results: list[list[float] | None] = [None] * len(texts)
    miss_text_to_indices: dict[str, list[int]] = {}

    for i, text in enumerate(texts):
        if not text:
            raise ValueError(f"embed_batch() requires non-empty text at index {i}")
        cached = _cache_lookup(text, active_model)
        if cached is not None:
            results[i] = cached
        else:
            miss_text_to_indices.setdefault(text, []).append(i)

    if not miss_text_to_indices:
        return [v for v in results if v is not None]  # 全部命中

    unique_misses = list(miss_text_to_indices.keys())
    batch_size = max(1, config.EMBEDDING_BATCH_SIZE)

    new_vectors: list[list[float]] = []
    used_model = active_model
    for i in range(0, len(unique_misses), batch_size):
        chunk = unique_misses[i : i + batch_size]
        vectors, used_model = _post_embeddings(chunk)
        new_vectors.extend(vectors)

    # 写回结果 + 写入缓存
    for text, vec in zip(unique_misses, new_vectors):
        _cache_store(text, vec, used_model)
        for idx in miss_text_to_indices[text]:
            results[idx] = vec

    return [v for v in results if v is not None]
