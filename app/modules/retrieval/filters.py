"""检索流水线的过滤规则。

任务 2.2.3 本期仅落地两条硬规则（CLAUDE.md §7.3 子集）：
  1. 相似度 < RERANKER_SCORE_THRESHOLD 的条目丢弃
  2. exclude_ids 中的 memory_id 不重复注入

时间过滤 / 内容相似度去重 / 矛盾合并显式标记 TODO(3.1.x / 3.2.x)。
"""
from __future__ import annotations

from typing import Iterable
from uuid import UUID

from app.shared import config


def apply(
    candidates: Iterable[tuple[dict, float]],
    *,
    threshold: float | None = None,
    exclude_ids: set[UUID] | None = None,
) -> list[tuple[dict, float]]:
    """过滤候选 [(memory_dict, relevance_score), ...]。

    返回结构与入参一致，由调用方继续做"打分 × importance × 截断 top_k"。
    """
    th = threshold if threshold is not None else config.RERANKER_SCORE_THRESHOLD
    exclude = exclude_ids or set()

    kept: list[tuple[dict, float]] = []
    for mem, score in candidates:
        if score < th:
            continue
        if mem["id"] in exclude:
            continue
        # TODO(3.1.x): 时间过滤（>1 年且 score < 0.85 丢弃）
        # TODO(3.2.x): 内容相似度 > 0.9 时去重保留最新；矛盾合并保留最新
        kept.append((mem, score))
    return kept
