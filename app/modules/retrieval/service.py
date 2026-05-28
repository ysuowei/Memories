"""检索域对外服务入口。

CLAUDE.md §五·3：检索域无独立 HTTP 路由，仅暴露 service.py 给其他模块（如 chat）调用。
其他模块禁止直接 import pipeline / filters，必须经由本入口。
"""
from __future__ import annotations

from uuid import UUID

from app.modules.retrieval import pipeline
from app.modules.retrieval.schemas import RetrievedMemory, RetrieveQuery


def retrieve_memories(
    req: RetrieveQuery,
    *,
    exclude_ids: set[UUID] | None = None,
) -> list[RetrievedMemory]:
    """多阶段检索唯一入口。exclude_ids 用于排除当前会话已注入的 memory_id。"""
    return pipeline.run(req, exclude_ids=exclude_ids)
