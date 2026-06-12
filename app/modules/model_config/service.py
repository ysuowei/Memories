"""model_config 业务层。

职责：
- CRUD 操作（含 api_key 加密 / 脱敏转换）
- get_active_provider(provider_type) 给上游 embeddings/reranker/llm 调用
- Redis 缓存激活配置（TTL=60s，写后立即失效）
- list 返回的 api_key_masked 仅前 4 后 4 字符可见

调用链：
  app/shared/embeddings.py  ─┐
  app/shared/reranker.py    ─┼─→ get_active_provider(...)
  app/shared/llm.py         ─┘
"""
from __future__ import annotations

import json
import logging
import time
from dataclasses import dataclass
from typing import Any
from uuid import UUID

import httpx

from app.shared import database, http_client
from app.shared.exceptions import ConfigError, NotFoundError, ValidationError
from app.modules.model_config import crypto, repository
from app.modules.model_config.schemas import (
    ModelConfigCreate,
    ModelConfigListResponse,
    ModelConfigResponse,
    ModelConfigUpdate,
    TestConnectionRequest,
    TestConnectionResponse,
)

logger = logging.getLogger(__name__)


# ── 缓存 ─────────────────────────────────────────────────
_CACHE_PREFIX = "model_cfg_active:"
_CACHE_ID_PREFIX = "model_cfg_id:"
_CACHE_TTL_SECONDS = 60


@dataclass(frozen=True)
class ActiveProvider:
    """运行时使用的解密后激活配置。"""

    provider_type: str
    api_type: str
    name: str
    base_url: str
    api_key: str
    model_name: str


def _row_to_response(row: dict[str, Any]) -> ModelConfigResponse:
    return ModelConfigResponse(
        id=row["id"],
        provider_type=row["provider_type"],
        api_type=row.get("api_type", "openai"),
        name=row["name"],
        base_url=row["base_url"],
        api_key_masked=_mask_key(crypto.decrypt(row["api_key_encrypted"])),
        model_name=row["model_name"],
        is_active=row["is_active"],
        enabled=row["enabled"],
        remark=row.get("remark"),
        created_at=row["created_at"],
        updated_at=row["updated_at"],
    )


def _mask_key(plain: str) -> str:
    if not plain:
        return ""
    if len(plain) <= 8:
        return "****"
    return f"{plain[:4]}...{plain[-4:]}"


def _cache_invalidate(provider_type: str) -> None:
    try:
        database.get_redis().delete(_CACHE_PREFIX + provider_type)
    except Exception as exc:  # noqa: BLE001
        logger.debug("model_config cache invalidate failed: %s", exc)


def _cache_invalidate_id(config_id: UUID) -> None:
    try:
        database.get_redis().delete(_CACHE_ID_PREFIX + str(config_id))
    except Exception as exc:  # noqa: BLE001
        logger.debug("model_config id cache invalidate failed: %s", exc)


def _cache_get_by_id(config_id: UUID) -> ActiveProvider | None:
    try:
        raw = database.get_redis().get(_CACHE_ID_PREFIX + str(config_id))
    except Exception:  # noqa: BLE001
        return None
    if raw is None:
        return None
    try:
        data = json.loads(raw)
        return ActiveProvider(
            provider_type=data["provider_type"],
            api_type=data.get("api_type", "openai"),
            name=data["name"],
            base_url=data["base_url"],
            api_key=data["api_key"],
            model_name=data["model_name"],
        )
    except (KeyError, ValueError, TypeError):
        return None


def _cache_put_by_id(config_id: UUID, p: ActiveProvider) -> None:
    try:
        database.get_redis().set(
            _CACHE_ID_PREFIX + str(config_id),
            json.dumps(p.__dict__),
            ex=_CACHE_TTL_SECONDS,
        )
    except Exception:  # noqa: BLE001
        pass


def _cache_get(provider_type: str) -> ActiveProvider | None:
    try:
        raw = database.get_redis().get(_CACHE_PREFIX + provider_type)
    except Exception as exc:  # noqa: BLE001
        logger.debug("model_config cache get failed: %s", exc)
        return None
    if raw is None:
        return None
    try:
        data = json.loads(raw)
        return ActiveProvider(
            provider_type=data["provider_type"],
            api_type=data.get("api_type", "openai"),
            name=data["name"],
            base_url=data["base_url"],
            api_key=data["api_key"],
            model_name=data["model_name"],
        )
    except (KeyError, ValueError, TypeError):
        return None


def _cache_put(p: ActiveProvider) -> None:
    try:
        database.get_redis().set(
            _CACHE_PREFIX + p.provider_type,
            json.dumps(p.__dict__),
            ex=_CACHE_TTL_SECONDS,
        )
    except Exception as exc:  # noqa: BLE001
        logger.debug("model_config cache put failed: %s", exc)


# ── 对内：被 shared/embeddings|reranker|llm 调用 ─────────

def get_active_provider(provider_type: str) -> ActiveProvider:
    """读取指定 provider_type 的激活配置（含解密后的 api_key）。

    Raises:
        ConfigError: 未配置或未激活
    """
    cached = _cache_get(provider_type)
    if cached is not None:
        return cached

    row = repository.get_active(provider_type)
    if row is None:
        raise ConfigError(
            f"no active model config for provider_type={provider_type!r}; "
            f"please configure via /admin/model-configs"
        )

    provider = ActiveProvider(
        provider_type=row["provider_type"],
        api_type=row.get("api_type", "openai"),
        name=row["name"],
        base_url=row["base_url"],
        api_key=crypto.decrypt(row["api_key_encrypted"]),
        model_name=row["model_name"],
    )
    _cache_put(provider)
    return provider


def get_provider_by_id(config_id: UUID) -> ActiveProvider:
    """按 config_id 精确查找 provider（用于对话接口模型路由）。

    Raises:
        NotFoundError: 配置不存在
        ValidationError: 配置已禁用
    """
    cached = _cache_get_by_id(config_id)
    if cached is not None:
        return cached

    row = repository.get(config_id)
    if row is None:
        raise NotFoundError("model config not found")
    if not row["enabled"]:
        raise ValidationError("model config is disabled")

    provider = ActiveProvider(
        provider_type=row["provider_type"],
        api_type=row.get("api_type", "openai"),
        name=row["name"],
        base_url=row["base_url"],
        api_key=crypto.decrypt(row["api_key_encrypted"]),
        model_name=row["model_name"],
    )
    _cache_put_by_id(config_id, provider)
    return provider


def get_provider_by_model_name(provider_type: str, model_name: str) -> ActiveProvider | None:
    """按 model_name 模糊匹配 enabled 配置，优先 active 记录。

    多条匹配时取排序第一条（is_active DESC）。无匹配返回 None。
    """
    rows = repository.get_enabled_by_model_name(provider_type, model_name)
    if not rows:
        return None
    row = rows[0]
    return ActiveProvider(
        provider_type=row["provider_type"],
        api_type=row.get("api_type", "openai"),
        name=row["name"],
        base_url=row["base_url"],
        api_key=crypto.decrypt(row["api_key_encrypted"]),
        model_name=row["model_name"],
    )


def list_enabled_models(provider_type: str) -> list[str]:
    """返回 enabled=true 的 model_name 列表（chat /models 用）。"""
    rows = repository.list_by_type(provider_type, only_enabled=True)
    seen: set[str] = set()
    out: list[str] = []
    for row in rows:
        name = row["model_name"]
        if name in seen:
            continue
        seen.add(name)
        out.append(name)
    return out


# ── 对外 HTTP 路由调用 ──────────────────────────────────

def list_configs() -> ModelConfigListResponse:
    rows = repository.list_all()
    items = [_row_to_response(r) for r in rows]
    return ModelConfigListResponse(items=items, counts=repository.count_by_type())


def get_config(config_id: UUID) -> ModelConfigResponse:
    row = repository.get(config_id)
    if row is None:
        raise NotFoundError("model config not found")
    return _row_to_response(row)


def _validate_api_type(provider_type: str, api_type: str) -> None:
    if provider_type in ("embedding", "reranker") and api_type != "openai":
        raise ValidationError(
            f"{provider_type!r} only supports api_type='openai' "
            f"(Anthropic has no native {provider_type} endpoint)"
        )


def create_config(req: ModelConfigCreate) -> ModelConfigResponse:
    if repository.get_by_name(req.provider_type, req.name) is not None:
        raise ValidationError(
            f"model config name already exists for provider_type={req.provider_type!r}"
        )
    _validate_api_type(req.provider_type, req.api_type)
    row = repository.create(
        provider_type=req.provider_type,
        api_type=req.api_type,
        name=req.name,
        base_url=req.base_url.rstrip("/"),
        api_key_encrypted=crypto.encrypt(req.api_key),
        model_name=req.model_name,
        is_active=req.is_active,
        enabled=req.enabled,
        remark=req.remark,
    )
    if req.is_active:
        _cache_invalidate(req.provider_type)
    return _row_to_response(row)


def update_config(config_id: UUID, req: ModelConfigUpdate) -> ModelConfigResponse:
    existing = repository.get(config_id)
    if existing is None:
        raise NotFoundError("model config not found")
    if req.name and req.name != existing["name"]:
        dup = repository.get_by_name(existing["provider_type"], req.name)
        if dup is not None and dup["id"] != config_id:
            raise ValidationError("name already exists for this provider_type")
    if req.api_type is not None:
        _validate_api_type(existing["provider_type"], req.api_type)

    encrypted = None
    if req.api_key:  # 空串/None 不覆盖
        encrypted = crypto.encrypt(req.api_key)

    row = repository.update_fields(
        config_id,
        name=req.name,
        api_type=req.api_type,
        base_url=req.base_url.rstrip("/") if req.base_url else None,
        api_key_encrypted=encrypted,
        model_name=req.model_name,
        enabled=req.enabled,
        remark=req.remark,
    )
    if row is None:
        raise NotFoundError("model config not found")
    _cache_invalidate_id(config_id)
    if existing["is_active"]:
        _cache_invalidate(existing["provider_type"])
    return _row_to_response(row)


def activate_config(config_id: UUID) -> ModelConfigResponse:
    existing = repository.get(config_id)
    if existing is None:
        raise NotFoundError("model config not found")
    if not existing["enabled"]:
        raise ValidationError("disabled config cannot be activated; enable it first")
    row = repository.set_active(config_id)
    if row is None:
        raise NotFoundError("model config not found")
    _cache_invalidate(row["provider_type"])
    _cache_invalidate_id(config_id)
    return _row_to_response(row)


def delete_config(config_id: UUID) -> None:
    existing = repository.get(config_id)
    if existing is None:
        raise NotFoundError("model config not found")
    if existing["is_active"]:
        raise ValidationError("cannot delete active config; activate another first")
    if not repository.remove(config_id):
        raise NotFoundError("model config not found")
    _cache_invalidate(existing["provider_type"])
    _cache_invalidate_id(config_id)


# ── 连通性测试 ───────────────────────────────────────────

def test_connection(req: TestConnectionRequest) -> TestConnectionResponse:
    """对 provider_type 发起最小代价的探测调用。

    OpenAI 兼容（chat/completions / embeddings / rerank）：
    - llm:        POST /chat/completions（max_tokens=1 ping）
    - embedding:  POST /embeddings（input=["ping"]）
    - reranker:   POST /rerank（query="ping"，documents=["ping"]）

    Anthropic 原生（仅 LLM）：
    - llm:        POST /messages（max_tokens=1 ping）
    """
    if req.config_id is not None:
        row = repository.get(req.config_id)
        if row is None:
            raise NotFoundError("model config not found")
        provider_type = row["provider_type"]
        api_type = row.get("api_type", "openai")
        base_url = row["base_url"]
        api_key = crypto.decrypt(row["api_key_encrypted"])
        model_name = row["model_name"]
    else:
        if not (req.provider_type and req.base_url and req.api_key and req.model_name):
            raise ValidationError("must provide config_id or full connection params")
        provider_type = req.provider_type
        api_type = req.api_type or "openai"
        base_url = req.base_url
        api_key = req.api_key
        model_name = req.model_name

    _validate_api_type(provider_type, api_type)

    base = base_url.rstrip("/")
    started = time.perf_counter()
    try:
        client = http_client.get_client()
        if api_type == "anthropic":
            url = base + "/messages"
            headers = {
                "x-api-key": api_key,
                "anthropic-version": "2023-06-01",
                "Content-Type": "application/json",
            }
            payload = {
                "model": model_name,
                "max_tokens": 1,
                "messages": [{"role": "user", "content": "ping"}],
            }
        else:
            headers = {
                "Authorization": f"Bearer {api_key}",
                "Content-Type": "application/json",
            }
            if provider_type == "llm":
                url = base + "/chat/completions"
                payload = {
                    "model": model_name,
                    "messages": [{"role": "user", "content": "ping"}],
                    "max_tokens": 1,
                    "stream": False,
                }
            elif provider_type == "embedding":
                url = base + "/embeddings"
                payload = {"model": model_name, "input": ["ping"]}
            else:  # reranker
                url = base + "/rerank"
                payload = {
                    "model": model_name,
                    "query": "ping",
                    "documents": ["ping"],
                    "top_n": 1,
                }
        resp = client.post(url, json=payload, headers=headers, timeout=15.0)
        latency = int((time.perf_counter() - started) * 1000)
        if resp.status_code >= 400:
            return TestConnectionResponse(
                ok=False,
                latency_ms=latency,
                message=f"http {resp.status_code}: {resp.text[:200]}",
            )
        return TestConnectionResponse(ok=True, latency_ms=latency, message="ok")
    except httpx.HTTPError as exc:
        latency = int((time.perf_counter() - started) * 1000)
        return TestConnectionResponse(ok=False, latency_ms=latency, message=str(exc))
