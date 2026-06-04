"""数据源解析：将 ExportSource 解析为 list[MemoryResponse]。

三种来源：
- ids:     按 memory_id 精确取，越权（user_id 不匹配）会被丢弃
- filters: 复用 memory.service.list_memories
- query:   复用 retrieval.service.retrieve_memories

所有路径强制走 user_id 过滤，确保数据隔离。
"""
from __future__ import annotations

import logging
from uuid import UUID

from app.modules.export.schemas import ExportSource
from app.modules.memory import service as memory_service
from app.modules.memory.schemas import MemoryListQuery, MemoryResponse

logger = logging.getLogger(__name__)


def resolve_memories(
    user_id: UUID,
    source: ExportSource,
    max_records: int,
) -> tuple[list[MemoryResponse], str, str]:
    """根据 source 取记忆列表。

    Returns:
        (memories, source_kind, source_desc)
    """
    if source.ids:
        memories = _by_ids(user_id, source.ids, max_records)
        return memories, "ids", f"按 ID 选择 {len(source.ids)} 条"

    if source.filters is not None:
        memories = _by_filters(user_id, source.filters, max_records)
        return memories, "filters", _describe_filters(source.filters)

    if source.query is not None:
        memories = _by_query(user_id, source.query.text, source.query.top_k)
        return memories, "query", f"语义检索: {source.query.text!r} (top_k={source.query.top_k})"

    # 通常被 ExportSource 的 model_validator 拦下
    raise ValueError("ExportSource is empty")


def _by_ids(user_id: UUID, ids: list[UUID], max_records: int) -> list[MemoryResponse]:
    capped = ids[:max_records]
    out: list[MemoryResponse] = []
    for mid in capped:
        mem = memory_service.get_memory(mid, user_id)
        if mem is not None:
            out.append(mem)
        else:
            logger.info("export: memory %s not found or not owned by user %s", mid, user_id)
    return out


def _by_filters(user_id: UUID, f, max_records: int) -> list[MemoryResponse]:
    query = MemoryListQuery(
        session_id=f.session_id,
        start_date=f.start_date,
        end_date=f.end_date,
        min_importance=f.min_importance,
        keyword=f.keyword,
        is_archived=f.is_archived,
        limit=min(max_records, 100),
        offset=0,
    )

    collected: list[MemoryResponse] = []
    while True:
        page = memory_service.list_memories(user_id, query)
        collected.extend(page.items)
        if len(collected) >= max_records:
            return collected[:max_records]
        if len(page.items) < query.limit:
            return collected
        if len(collected) >= page.total:
            return collected
        query = query.model_copy(update={"offset": query.offset + query.limit})


def _by_query(user_id: UUID, text: str, top_k: int) -> list[MemoryResponse]:
    from app.modules.memory.schemas import SemanticSearchRequest

    res = memory_service.semantic_search(
        user_id,
        SemanticSearchRequest(query=text, top_k=top_k),
    )
    return [item.memory for item in res.items]


def _describe_filters(f) -> str:
    parts: list[str] = []
    if f.session_id:
        parts.append(f"session_id={f.session_id}")
    if f.keyword:
        parts.append(f"keyword={f.keyword!r}")
    if f.start_date:
        parts.append(f"start={f.start_date.isoformat()}")
    if f.end_date:
        parts.append(f"end={f.end_date.isoformat()}")
    if f.min_importance is not None:
        parts.append(f"min_importance={f.min_importance}")
    if f.is_archived is not None:
        parts.append(f"is_archived={f.is_archived}")
    return "筛选: " + ("; ".join(parts) if parts else "全部")
