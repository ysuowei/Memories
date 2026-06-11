"""远程重排服务封装。

任务 2.2.2：OpenAI 兼容的 rerank 端点（默认 SiliconFlow）。
- rerank(query, docs, top_n=None) -> list[RerankedDoc]
- 仅返回 (index, score)，不持有业务对象；调用方按 index 回查
- 不在此层做阈值过滤（阈值是过滤层职责，避免双重过滤）
"""
from __future__ import annotations

import logging
from dataclasses import dataclass
from typing import Any

import httpx

from app.shared import config, http_client
from app.shared.exceptions import ConfigError, RemoteServiceError

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class RerankedDoc:
    index: int
    score: float


def rerank(query: str, docs: list[str], top_n: int | None = None) -> list[RerankedDoc]:
    if not query:
        raise ValueError("rerank() requires non-empty query")
    if not docs:
        return []

    from app.modules.model_config import service as model_config_service

    provider = model_config_service.get_active_provider("reranker")
    if not provider.api_key:
        raise ConfigError("active reranker api_key is empty")

    url = provider.base_url.rstrip("/") + "/rerank"
    payload: dict[str, Any] = {
        "model": provider.model_name,
        "query": query,
        "documents": docs,
    }
    payload["top_n"] = top_n if top_n is not None else len(docs)

    headers = {
        "Authorization": f"Bearer {provider.api_key}",
        "Content-Type": "application/json",
    }
    try:
        response = http_client.get_client().post(
            url,
            json=payload,
            headers=headers,
            timeout=config.RERANKER_TIMEOUT_SECONDS,
        )
    except httpx.HTTPError as exc:
        raise RemoteServiceError("reranker", f"request failed: {exc}") from exc

    if response.status_code >= 400:
        raise RemoteServiceError(
            "reranker",
            f"http {response.status_code}: {response.text[:200]}",
            status_code=response.status_code,
        )

    try:
        body = response.json()
        items = body["results"]
        reranked = [
            RerankedDoc(index=int(it["index"]), score=float(it["relevance_score"]))
            for it in items
        ]
    except (KeyError, ValueError, TypeError) as exc:
        raise RemoteServiceError("reranker", f"invalid response body: {exc}") from exc

    reranked.sort(key=lambda d: d.score, reverse=True)
    return reranked
