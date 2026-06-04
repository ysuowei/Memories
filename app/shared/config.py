"""共享配置：加载 .env，集中暴露环境变量。

任务 1.1.3 字面采用 python-dotenv + os.getenv 风格，不引入 pydantic-settings。
所有需要从环境读取的常量统一放本文件，业务代码不再直接调用 os.getenv。

任务 2.2 起，嵌入 / 重排走远程 API；LLM 段落仍处于 D1 冻结期，
仅暴露占位字段，2.3.1 决策后回填值并启用 app/shared/llm.py。
"""
from __future__ import annotations

import os
from pathlib import Path

from dotenv import load_dotenv

_PROJECT_ROOT = Path(__file__).resolve().parents[2]
load_dotenv(_PROJECT_ROOT / ".env", override=False)


def _int(name: str, default: int) -> int:
    raw = os.getenv(name)
    if raw is None or raw.strip() == "":
        return default
    try:
        return int(raw)
    except ValueError:
        return default


def _float(name: str, default: float) -> float:
    raw = os.getenv(name)
    if raw is None or raw.strip() == "":
        return default
    try:
        return float(raw)
    except ValueError:
        return default


def _bool(name: str, default: bool) -> bool:
    raw = os.getenv(name)
    if raw is None or raw.strip() == "":
        return default
    return raw.strip().lower() in ("1", "true", "yes", "on")


ENV: str = os.getenv("ENV", "development")

API_HOST: str = os.getenv("API_HOST", "0.0.0.0")
API_PORT: int = _int("API_PORT", 8000)

MILVUS_URI: str = os.getenv("MILVUS_URI", "http://localhost:19530")
POSTGRES_URL: str = os.getenv(
    "POSTGRES_URL",
    "postgresql://postgres:postgres@localhost:5432/agent_memory",
)
REDIS_URL: str = os.getenv("REDIS_URL", "redis://localhost:6379/0")
REDIS_CACHE_TTL: int = _int("REDIS_CACHE_TTL", 3600)
REDIS_RECENT_TURNS_LIMIT: int = _int("REDIS_RECENT_TURNS_LIMIT", 10)

# ── 嵌入服务（远程 API，OpenAI 兼容）──────────────────────────
EMBEDDING_API_BASE_URL: str = os.getenv(
    "EMBEDDING_API_BASE_URL", "https://api.siliconflow.cn/v1"
)
EMBEDDING_API_KEY: str = os.getenv("EMBEDDING_API_KEY", "")
EMBEDDING_MODEL: str = os.getenv("EMBEDDING_MODEL", "BAAI/bge-m3")
EMBEDDING_DIM: int = _int("EMBEDDING_DIM", 1024)
EMBEDDING_TIMEOUT_SECONDS: float = _float("EMBEDDING_TIMEOUT_SECONDS", 30.0)
EMBEDDING_BATCH_SIZE: int = _int("EMBEDDING_BATCH_SIZE", 32)

# ── 重排服务（远程 API，OpenAI 兼容 rerank）───────────────────
RERANKER_API_BASE_URL: str = os.getenv(
    "RERANKER_API_BASE_URL", "https://api.siliconflow.cn/v1"
)
RERANKER_API_KEY: str = os.getenv("RERANKER_API_KEY", "")
RERANKER_MODEL: str = os.getenv("RERANKER_MODEL", "BAAI/bge-reranker-v2-m3")
RERANKER_TIMEOUT_SECONDS: float = _float("RERANKER_TIMEOUT_SECONDS", 30.0)
RERANKER_SCORE_THRESHOLD: float = _float("RERANKER_SCORE_THRESHOLD", 0.6)

# ── LLM 占位（D1 冻结，2.3.1 决策后启用）─────────────────────
LLM_API_BASE_URL: str = os.getenv("LLM_API_BASE_URL", "https://api.siliconflow.cn/v1")
LLM_API_KEY: str = os.getenv("LLM_API_KEY", "")
LLM_MODEL: str = os.getenv("LLM_MODEL", "Qwen/Qwen2.5-7B-Instruct")
LLM_TIMEOUT_SECONDS: float = _float("LLM_TIMEOUT_SECONDS", 60.0)
LLM_STREAM_ENABLED: bool = _bool("LLM_STREAM_ENABLED", True)
LLM_MAX_TOKENS: int = _int("LLM_MAX_TOKENS", 2048)
LLM_TEMPERATURE: float = _float("LLM_TEMPERATURE", 0.7)
LLM_CONTEXT_WINDOW: int = _int("LLM_CONTEXT_WINDOW", 32768)  # Qwen2.5-7B 上下文窗口


def _csv_list(name: str, default: list[str]) -> list[str]:
    raw = os.getenv(name, "").strip()
    if not raw:
        return default
    return [item.strip() for item in raw.split(",") if item.strip()]


# 模型白名单：前端可选模型必须在此列表内，避免任意字符串穿透到上游
LLM_ALLOWED_MODELS: list[str] = _csv_list("LLM_ALLOWED_MODELS", [LLM_MODEL])

# ── 高级检索过滤 ──────────────────────────────────────────
RETRIEVAL_TIME_DECAY_DAYS: int = _int("RETRIEVAL_TIME_DECAY_DAYS", 365)
RETRIEVAL_OLD_MEMORY_THRESHOLD: float = _float("RETRIEVAL_OLD_MEMORY_THRESHOLD", 0.85)
RETRIEVAL_DEDUP_THRESHOLD: float = _float("RETRIEVAL_DEDUP_THRESHOLD", 0.9)

# ── JWT 认证（任务 3.3.1）─────────────────────────────────
# ── 日志（任务 4.3.2）─────────────────────────────────────
LOG_LEVEL: str = os.getenv("LOG_LEVEL", "INFO")
LOG_FORMAT: str = os.getenv("LOG_FORMAT", "console")  # "console" | "json"

# ── JWT 认证（任务 3.3.1）─────────────────────────────────
JWT_SECRET_KEY: str = os.getenv("JWT_SECRET_KEY", "dev-secret-key-change-in-production")
JWT_ALGORITHM: str = os.getenv("JWT_ALGORITHM", "HS256")
JWT_EXPIRE_DAYS: int = _int("JWT_EXPIRE_DAYS", 30)


def get_llm_api_key() -> str:
    """LLM_API_KEY 留空时 fallback 到 EMBEDDING_API_KEY。

    采用函数式而非常量：常量在 import 阶段固化，无法响应运行时 .env 变更；
    且 fallback 逻辑放在调用点，语义更清晰。
    """
    return LLM_API_KEY or EMBEDDING_API_KEY
