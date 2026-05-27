"""共享配置：加载 .env，集中暴露环境变量。

任务 1.1.3 字面采用 python-dotenv + os.getenv 风格，不引入 pydantic-settings。
所有需要从环境读取的常量统一放本文件，业务代码不再直接调用 os.getenv。
"""
from __future__ import annotations

import os
from pathlib import Path

from dotenv import load_dotenv

_PROJECT_ROOT = Path(__file__).resolve().parents[2]
load_dotenv(_PROJECT_ROOT / ".env", override=False)


ENV: str = os.getenv("ENV", "development")

API_HOST: str = os.getenv("API_HOST", "0.0.0.0")
API_PORT: int = int(os.getenv("API_PORT", "8000"))

MILVUS_URI: str = os.getenv("MILVUS_URI", "http://localhost:19530")
POSTGRES_URL: str = os.getenv(
    "POSTGRES_URL",
    "postgresql://postgres:postgres@localhost:5432/agent_memory",
)
REDIS_URL: str = os.getenv("REDIS_URL", "redis://localhost:6379/0")

EMBEDDING_MODEL: str = os.getenv("EMBEDDING_MODEL", "BAAI/bge-m3")
RERANKER_MODEL: str = os.getenv("RERANKER_MODEL", "BAAI/bge-reranker-v2-m3")
LLM_MODEL: str = os.getenv("LLM_MODEL", "qwen2.5:14b")
OLLAMA_BASE_URL: str = os.getenv("OLLAMA_BASE_URL", "http://localhost:11434")
