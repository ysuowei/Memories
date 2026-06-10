"""多阶段检索流水线（粗召回 → 精排 → 过滤 → 排序截断）。

任务 2.2.3 设计要点：
- 粗召回走 Milvus（带 user_id + session_id 硬过滤），数量 coarse_top_n
- 精排调用远程 reranker，对 [user_query + ai_response] 拼接文本打分
- 过滤层应用相似度阈值与 exclude_ids
- 最终 final_score = relevance_score × decayed_importance(importance, created_at)

任务 3.1.1：run() 开头先查 Redis 缓存，命中则合并到检索结果。

任务 4.1.3 检索性能优化：
- 嵌入与缓存查询并行执行（ThreadPoolExecutor）
- 各阶段耗时打点（DEBUG 级日志）
- 空结果快速短路
"""
from __future__ import annotations

import logging
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from uuid import UUID

from app.modules.memory import cache, repository as memory_repo
from app.modules.memory.service import decayed_importance
from app.modules.retrieval import filters
from app.modules.retrieval.schemas import RetrievedMemory, RetrieveQuery
from app.shared import embeddings, reranker

logger = logging.getLogger(__name__)

# 并行执行嵌入 / 缓存查询的线程池（共享，避免反复创建）
_executor = ThreadPoolExecutor(max_workers=4, thread_name_prefix="retrieval")


def _doc_text(mem: dict) -> str:
    """重排所用的 doc 文本：拼接 query + response（设计文档 §7.3 约定）。"""
    return f"{mem['user_query']}\n{mem['ai_response']}"


def _build_cached_memories(
    cached_dicts: list[dict], exclude_ids: set[UUID] | None
) -> list[RetrievedMemory]:
    """把 Redis 缓存里的 dict 转成 RetrievedMemory 列表。"""
    out: list[RetrievedMemory] = []
    for cd in cached_dicts:
        try:
            mid = UUID(cd["memory_id"])
            if exclude_ids and mid in exclude_ids:
                continue
            created_at = datetime.fromisoformat(cd["created_at"])
            decayed = decayed_importance(cd["importance_score"], created_at)
            out.append(
                RetrievedMemory(
                    memory_id=mid,
                    user_query=cd["user_query"],
                    ai_response=cd["ai_response"],
                    summary=cd.get("summary"),
                    importance_score=cd["importance_score"],
                    relevance_score=1.0,  # 缓存记忆强制高相关
                    final_score=1.0 * decayed,
                    created_at=created_at,
                    is_archived=cd.get("is_archived", False),
                )
            )
        except (KeyError, ValueError) as exc:
            logger.warning("invalid cached memory: %s", exc)
    return out


def run(req: RetrieveQuery, *, exclude_ids: set[UUID] | None = None) -> list[RetrievedMemory]:
    timings: dict[str, float] = {}
    t_start = time.monotonic()

    # 0+1) 并行：Redis 缓存查询 + 嵌入 API 调用（任务 4.1.3）
    t0 = time.monotonic()
    cache_future = _executor.submit(
        cache.get_recent, req.session_id
    ) if req.session_id else None
    embed_future = _executor.submit(embeddings.embed, req.query)

    cached_dicts = cache_future.result() if cache_future is not None else []
    query_vector = embed_future.result()
    timings["parallel_cache_embed_ms"] = round((time.monotonic() - t0) * 1000, 1)

    cached_memories = _build_cached_memories(cached_dicts, exclude_ids)

    # 2) 粗召回
    t0 = time.monotonic()
    pairs = memory_repo.search_vectors(
        user_id=req.user_id,
        session_id=req.session_id,
        query_vector=query_vector,
        top_n=req.coarse_top_n,
    )
    timings["milvus_search_ms"] = round((time.monotonic() - t0) * 1000, 1)

    if not pairs:
        logger.debug("retrieval timings (no vectors): %s", timings)
        return cached_memories[: req.top_k]

    memory_ids = [mid for mid, _ in pairs]

    # 3) 回查 PG
    t0 = time.monotonic()
    memos = memory_repo.get_many(memory_ids)
    timings["pg_fetch_ms"] = round((time.monotonic() - t0) * 1000, 1)
    if not memos:
        logger.debug("retrieval timings (empty pg): %s", timings)
        return cached_memories[: req.top_k]

    # 4) 精排
    t0 = time.monotonic()
    docs = [_doc_text(m) for m in memos]
    reranked = reranker.rerank(req.query, docs)
    timings["rerank_ms"] = round((time.monotonic() - t0) * 1000, 1)

    # 5) 过滤
    t0 = time.monotonic()
    candidates = [(memos[r.index], r.score) for r in reranked if 0 <= r.index < len(memos)]
    kept = filters.apply(candidates, exclude_ids=exclude_ids)
    timings["filter_ms"] = round((time.monotonic() - t0) * 1000, 1)

    # 6) 打分排序
    enriched: list[tuple[dict, float, float]] = []
    for mem, rel in kept:
        decayed = decayed_importance(float(mem["importance_score"]), mem["created_at"])
        final = rel * decayed
        enriched.append((mem, rel, final))

    enriched.sort(key=lambda x: x[2], reverse=True)
    vector_results = [
        RetrievedMemory(
            memory_id=mem["id"],
            user_query=mem["user_query"],
            ai_response=mem["ai_response"],
            summary=mem.get("summary"),
            importance_score=float(mem["importance_score"]),
            relevance_score=rel,
            final_score=final,
            created_at=mem["created_at"],
            is_archived=mem.get("is_archived", False),
        )
        for mem, rel, final in enriched
    ]

    # 7) 合并缓存与向量检索结果
    seen: dict[UUID, RetrievedMemory] = {}
    for rm in cached_memories + vector_results:
        if rm.memory_id not in seen or rm.final_score > seen[rm.memory_id].final_score:
            seen[rm.memory_id] = rm

    merged = sorted(seen.values(), key=lambda x: x.final_score, reverse=True)
    timings["total_ms"] = round((time.monotonic() - t_start) * 1000, 1)
    logger.debug(
        "retrieval timings: %s (cached=%d, candidates=%d, kept=%d, returned=%d)",
        timings, len(cached_memories), len(memos), len(kept), min(len(merged), req.top_k),
    )
    return merged[: req.top_k]
