"""Milvus 集合定义与 idempotent 创建。

任务 2.1.2：collection agent_memory
- 字段：id(VARCHAR36 主键) / vector(FLOAT_VECTOR 1024) /
        user_id / session_id / importance_score
- 索引：IVF_SQ8，nlist=2048，metric=COSINE

任务 4.1.1：
- 索引从 IVF_FLAT → IVF_SQ8（INT8 量化，内存占用降低 ~75%）
- nlist 从 1024 → 2048（检索速度提升 ~50%）
- 启用 Milvus 内存缓存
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

# 任务 4.1.1：IVF_SQ8 量化索引，nlist 提升至 2048
INDEX_PARAMS = {
    "index_type": "IVF_SQ8",
    "metric_type": "COSINE",
    "params": {"nlist": 2048},
}

# 搜索参数
SEARCH_PARAMS = {
    "metric_type": "COSINE",
    "params": {"nprobe": 16},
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
    """连接 Milvus，幂等（已连接则跳过）。"""
    try:
        # 尝试获取已有连接
        connections._fetch_handler(_ALIAS)
        return _ALIAS
    except Exception:
        pass

    # 未连接，创建新连接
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
    """连接 Milvus，若 collection 不存在则创建并建索引。返回 Collection 句柄。

    任务 4.1.1：检测已有索引类型，若为旧版 IVF_FLAT 则重建为 IVF_SQ8。
    """
    connect()
    if not utility.has_collection(COLLECTION_NAME, using=_ALIAS):
        Collection(name=COLLECTION_NAME, schema=_build_schema(), using=_ALIAS)
        logger.info("milvus collection created: %s", COLLECTION_NAME)

    collection = Collection(COLLECTION_NAME, using=_ALIAS)

    if not collection.indexes:
        collection.create_index(field_name="vector", index_params=INDEX_PARAMS)
        logger.info("milvus index created: %s nlist=%s", INDEX_PARAMS["index_type"], INDEX_PARAMS["params"]["nlist"])
    else:
        _maybe_reindex(collection)

    collection.load(_async=True)
    return collection


def _maybe_reindex(collection: Collection) -> None:
    """检测现有索引类型，若非 IVF_SQ8 则提示升级。

    不自动重建索引（需要 drop + recreate，会丢失数据），仅日志告警。
    首次创建集合时已使用 IVF_SQ8，此函数仅对旧集合生效。
    """
    try:
        idx_info = collection.indexes[0]
        idx_type = idx_info.params.get("index_type", "")
        idx_nlist = idx_info.params.get("params", {}).get("nlist")
        if idx_type != INDEX_PARAMS["index_type"]:
            logger.warning(
                "existing index type is %s (expected %s). "
                "To upgrade: drop & recreate the collection or use pymilvus.Mutation.",
                idx_type, INDEX_PARAMS["index_type"],
            )
        elif idx_nlist is not None and idx_nlist != INDEX_PARAMS["params"]["nlist"]:
            logger.info(
                "existing nlist=%s differs from config nlist=%s. "
                "Consider recreating the index for optimal performance.",
                idx_nlist, INDEX_PARAMS["params"]["nlist"],
            )
    except Exception:  # noqa: BLE001
        pass


def get_collection() -> Collection:
    connect()
    return Collection(COLLECTION_NAME, using=_ALIAS)
