"""多阶段检索流水线（粗召回 → 精排 → 过滤 → 排序截断）。

任务 2.2.3 设计要点：
- 粗召回走 Milvus（带 user_id + session_id 硬过滤），数量 coarse_top_n
- 精排调用远程 reranker，对 [user_query + ai_response] 拼接文本打分
- 过滤层应用相似度阈值与 exclude_ids
- 最终 final_score = relevance_score × decayed_importance(importance, created_at)
"""
from __future__ import annotations

import logging
from uuid import UUID

from app.modules.memory import repository as memory_repo
from app.modules.memory.service import decayed_importance
from app.modules.retrieval import filters
from app.modules.retrieval.schemas import RetrievedMemory, RetrieveQuery
from app.shared import embeddings, reranker

logger = logging.getLogger(__name__)


def _doc_text(mem: dict) -> str:
    """重排所用的 doc 文本：拼接 query + response（设计文档 §7.3 约定）。"""
    return f"{mem['user_query']}\n{mem['ai_response']}"


def run(req: RetrieveQuery, *, exclude_ids: set[UUID] | None = None) -> list[RetrievedMemory]:
    # 1) 粗召回
    query_vector = embeddings.embed(req.query)
    pairs = memory_repo.search_vectors(
        user_id=req.user_id,
        session_id=req.session_id,
        query_vector=query_vector,
        top_n=req.coarse_top_n,
    )
    if not pairs:
        return []

    memory_ids = [mid for mid, _ in pairs]

    # 2) 回查 PG（按 memory_ids 入参顺序对齐返回）
    memos = memory_repo.get_many(memory_ids)
    if not memos:
        return []

    # 3) 精排
    docs = [_doc_text(m) for m in memos]
    reranked = reranker.rerank(req.query, docs)

    # 4) 过滤（相似度阈值 + exclude_ids）
    candidates = [(memos[r.index], r.score) for r in reranked if 0 <= r.index < len(memos)]
    kept = filters.apply(candidates, exclude_ids=exclude_ids)

    # 5) 打分排序：final_score = relevance × decayed_importance
    enriched: list[tuple[dict, float, float]] = []
    for mem, rel in kept:
        decayed = decayed_importance(float(mem["importance_score"]), mem["created_at"])
        final = rel * decayed
        enriched.append((mem, rel, final))

    enriched.sort(key=lambda x: x[2], reverse=True)
    top = enriched[: req.top_k]

    return [
        RetrievedMemory(
            memory_id=mem["id"],
            user_query=mem["user_query"],
            ai_response=mem["ai_response"],
            summary=mem.get("summary"),
            importance_score=float(mem["importance_score"]),
            relevance_score=rel,
            final_score=final,
            created_at=mem["created_at"],
        )
        for mem, rel, final in top
    ]
