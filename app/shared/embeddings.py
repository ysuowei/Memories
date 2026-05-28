"""远程嵌入服务封装。

任务 2.2.1：接入 OpenAI 兼容的嵌入端点（默认 SiliconFlow）。
- 同步接口：embed / embed_batch
- 自动分片：超出 EMBEDDING_BATCH_SIZE 时按批拆分
- 维度校验：返回向量长度必须 == EMBEDDING_DIM，否则视为远端协议异常

签名保持与任务 2.1 占位版兼容（list[float]），memory/service.py 调用点无需改动。
"""
from __future__ import annotations

import logging
from typing import Any

import httpx

from app.shared import config, http_client
from app.shared.exceptions import ConfigError, RemoteServiceError

logger = logging.getLogger(__name__)


def _require_key() -> str:
    key = config.EMBEDDING_API_KEY
    if not key:
        raise ConfigError("EMBEDDING_API_KEY is not configured")
    return key


def _post_embeddings(inputs: list[str]) -> list[list[float]]:
    """单次远端请求；不分片，由 embed_batch 控制分片粒度。"""
    url = config.EMBEDDING_API_BASE_URL.rstrip("/") + "/embeddings"
    payload: dict[str, Any] = {
        "model": config.EMBEDDING_MODEL,
        "input": inputs,
    }
    headers = {
        "Authorization": f"Bearer {_require_key()}",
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
    return vectors


def embed(text: str) -> list[float]:
    if not text:
        raise ValueError("embed() requires non-empty text")
    return _post_embeddings([text])[0]


def embed_batch(texts: list[str]) -> list[list[float]]:
    if not texts:
        return []

    batch_size = max(1, config.EMBEDDING_BATCH_SIZE)
    results: list[list[float]] = []
    for i in range(0, len(texts), batch_size):
        chunk = texts[i : i + batch_size]
        results.extend(_post_embeddings(chunk))
    return results
