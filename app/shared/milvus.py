"""Milvus 集合定义与 idempotent 创建。

任务 2.1.2：collection agent_memory
- 字段：id(VARCHAR36 主键) / vector(FLOAT_VECTOR 1024) /
        user_id / session_id / importance_score
- 索引：IVF_FLAT，nlist=1024，metric=COSINE
"""
from __future__ import annotations

import logging
from urllib.parse import urlparse

from pymilvus import (
    Collection,
    CollectionSchema,
    DataType,
    FieldSchema,
    connections,
    utility,
)

from app.shared import config

logger = logging.getLogger(__name__)

COLLECTION_NAME = "agent_memory"
VECTOR_DIM = 1024
INDEX_PARAMS = {
    "index_type": "IVF_FLAT",
    "metric_type": "COSINE",
    "params": {"nlist": 1024},
}
_ALIAS = "default"


def _alias_in_use() -> bool:
    try:
        existing = connections.list_connections()
    except Exception:  # noqa: BLE001
        return False
    for item in existing or []:
        name = item[0] if isinstance(item, tuple) else item
        if name == _ALIAS:
            return True
    return False


def connect() -> str:
    if not _alias_in_use():
        parsed = urlparse(config.MILVUS_URI)
        connections.connect(
            alias=_ALIAS,
            host=parsed.hostname or "localhost",
            port=str(parsed.port or 19530),
        )
    return _ALIAS


def disconnect() -> None:
    try:
        connections.disconnect(_ALIAS)
    except Exception:  # noqa: BLE001
        pass


def _build_schema() -> CollectionSchema:
    fields = [
        FieldSchema(name="id", dtype=DataType.VARCHAR, max_length=36, is_primary=True, auto_id=False),
        FieldSchema(name="vector", dtype=DataType.FLOAT_VECTOR, dim=VECTOR_DIM),
        FieldSchema(name="user_id", dtype=DataType.VARCHAR, max_length=36),
        FieldSchema(name="session_id", dtype=DataType.VARCHAR, max_length=36),
        FieldSchema(name="importance_score", dtype=DataType.FLOAT),
    ]
    return CollectionSchema(fields=fields, description="agent memory vector store")


def ensure_collection() -> Collection:
    """连接 Milvus，若 collection 不存在则创建并建索引。返回 Collection 句柄。"""
    connect()
    if not utility.has_collection(COLLECTION_NAME, using=_ALIAS):
        Collection(name=COLLECTION_NAME, schema=_build_schema(), using=_ALIAS)
        logger.info("milvus collection created: %s", COLLECTION_NAME)

    collection = Collection(COLLECTION_NAME, using=_ALIAS)
    if not collection.indexes:
        collection.create_index(field_name="vector", index_params=INDEX_PARAMS)
        logger.info("milvus index created on field 'vector'")
    collection.load()
    return collection


def get_collection() -> Collection:
    connect()
    return Collection(COLLECTION_NAME, using=_ALIAS)
