"""启动时种子：当 model_configs 表为空时，用 .env 现有值生成 active 记录。

设计目标：升级现有部署 0 配置工作。.env 中的 *_API_BASE_URL / *_API_KEY / *_MODEL
经此模块自动写入 DB；首启后下次启动若用户已修改 DB 配置，本模块不会再覆盖
（仅在 count=0 时种入）。
"""
from __future__ import annotations

import logging
import os

from app.shared import config
from app.modules.model_config import crypto, repository

logger = logging.getLogger(__name__)


def _resolve_llm_key() -> str:
    """LLM_API_KEY 留空时 fallback 到 EMBEDDING_API_KEY（与 config.get_llm_api_key 行为一致）。"""
    return os.getenv("LLM_API_KEY", "") or config.EMBEDDING_API_KEY


def _seed_one(provider_type: str, base_url: str, api_key: str, model_name: str) -> bool:
    """若该 provider_type 下没有任何记录，则种入一条并设为 active。"""
    if not (base_url and model_name):
        logger.info(
            "skip seeding %s: missing base_url or model_name in .env", provider_type
        )
        return False
    existing = repository.list_by_type(provider_type)
    if existing:
        return False
    if not api_key:
        logger.warning(
            "seeding %s with empty api_key from .env; please update via admin UI",
            provider_type,
        )
    repository.create(
        provider_type=provider_type,
        api_type="openai",
        name="default",
        base_url=base_url.rstrip("/"),
        api_key_encrypted=crypto.encrypt(api_key or ""),
        model_name=model_name,
        is_active=True,
        enabled=True,
        remark="auto-seeded from .env",
    )
    logger.info("seeded model_config: %s -> %s @ %s", provider_type, model_name, base_url)
    return True


def seed_from_env() -> dict[str, bool]:
    """根据 .env 现值在空表中种入三类默认配置；返回每类是否实际写入。"""
    return {
        "llm": _seed_one(
            "llm",
            config.LLM_API_BASE_URL,
            _resolve_llm_key(),
            config.LLM_MODEL,
        ),
        "embedding": _seed_one(
            "embedding",
            config.EMBEDDING_API_BASE_URL,
            config.EMBEDDING_API_KEY,
            config.EMBEDDING_MODEL,
        ),
        "reranker": _seed_one(
            "reranker",
            config.RERANKER_API_BASE_URL,
            config.RERANKER_API_KEY,
            config.RERANKER_MODEL,
        ),
    }
