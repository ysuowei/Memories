"""检索流水线的过滤规则。

任务 2.2.3 本期仅落地两条硬规则（CLAUDE.md §7.3 子集）：
  1. 相似度 < RERANKER_SCORE_THRESHOLD 的条目丢弃
  2. exclude_ids 中的 memory_id 不重复注入

任务 3.4.1：补充时间过滤（记忆 > 1 年且相似度 < 0.85 时过滤）
任务 3.4.2：补充去重逻辑（内容相似度 > 0.9 时保留最新）
任务 3.4.3：补充冲突解决（同一问题的矛盾回答保留最新）
"""
from __future__ import annotations

import difflib
from datetime import datetime, timezone
from typing import Iterable
from uuid import UUID

from app.shared import config


def _filter_by_relevance(
    candidates: Iterable[tuple[dict, float]],
    *,
    threshold: float,
) -> list[tuple[dict, float]]:
    """过滤相似度低于阈值的记忆。"""
    return [(mem, score) for mem, score in candidates if score >= threshold]


def _filter_by_time(
    candidates: Iterable[tuple[dict, float]],
    *,
    max_age_days: int,
    old_memory_threshold: float,
    now: datetime | None = None,
) -> list[tuple[dict, float]]:
    """过滤超过 max_age_days 且相似度低于阈值的记忆（任务 3.4.1）。

    Args:
        candidates: [(memory_dict, relevance_score), ...]
        max_age_days: 记忆超过此天数视为"旧记忆"
        old_memory_threshold: 旧记忆需达到此相似度才保留
        now: 当前时间（测试用，默认 utcnow）

    Returns:
        过滤后的候选列表
    """
    if now is None:
        now = datetime.now(timezone.utc)

    kept: list[tuple[dict, float]] = []
    for mem, score in candidates:
        created_at = mem["created_at"]
        if created_at.tzinfo is None:
            created_at = created_at.replace(tzinfo=timezone.utc)

        age_days = (now - created_at).total_seconds() / 86400.0
        if age_days > max_age_days and score < old_memory_threshold:
            continue  # 过滤掉旧且低相关的记忆
        kept.append((mem, score))
    return kept


def _filter_exclude_ids(
    candidates: Iterable[tuple[dict, float]],
    *,
    exclude_ids: set[UUID],
) -> list[tuple[dict, float]]:
    """过滤 exclude_ids 中的记忆。"""
    return [(mem, score) for mem, score in candidates if mem["id"] not in exclude_ids]


def _text_similarity(text1: str, text2: str) -> float:
    """计算两段文本的相似度（使用 difflib.SequenceMatcher）。

    Returns:
        相似度 [0, 1]，1 表示完全相同
    """
    return difflib.SequenceMatcher(None, text1, text2).ratio()


def _deduplicate(
    candidates: Iterable[tuple[dict, float]],
    *,
    threshold: float,
) -> list[tuple[dict, float]]:
    """去除内容高度相似的记忆，保留最新一条（任务 3.4.2）。

    Args:
        candidates: [(memory_dict, relevance_score), ...]
        threshold: 内容相似度超过此值视为重复

    Returns:
        去重后的候选列表
    """
    # 按 created_at 降序排序（最新在前）
    sorted_candidates = sorted(
        candidates,
        key=lambda x: x[0]["created_at"],
        reverse=True,
    )

    kept: list[tuple[dict, float]] = []
    for mem, score in sorted_candidates:
        current_text = f"{mem['user_query']}\n{mem['ai_response']}"
        is_duplicate = False

        for kept_mem, _ in kept:
            kept_text = f"{kept_mem['user_query']}\n{kept_mem['ai_response']}"
            similarity = _text_similarity(current_text, kept_text)
            if similarity > threshold:
                is_duplicate = True
                break

        if not is_duplicate:
            kept.append((mem, score))

    return kept


def _has_negation(text: str) -> bool:
    """检测文本中是否包含否定词。"""
    negation_words = ("不是", "没有", "错误", "不对", "不", "否", "非", "无")
    return any(word in text for word in negation_words)


def _has_affirmation(text: str) -> bool:
    """检测文本中是否包含肯定词。"""
    affirmation_words = ("是", "有", "正确", "对", "确实", "肯定")
    return any(word in text for word in affirmation_words)


def _resolve_conflicts(
    candidates: Iterable[tuple[dict, float]],
    *,
    question_similarity_threshold: float = 0.85,
) -> list[tuple[dict, float]]:
    """检测同一问题的矛盾回答，保留最新版本（任务 3.4.3）。

    Args:
        candidates: [(memory_dict, relevance_score), ...]
        question_similarity_threshold: 问题相似度超过此值视为同一问题

    Returns:
        冲突解决后的候选列表
    """
    # 按 created_at 降序排序（最新在前）
    sorted_candidates = sorted(
        candidates,
        key=lambda x: x[0]["created_at"],
        reverse=True,
    )

    # 按问题分组
    groups: dict[int, list[tuple[dict, float]]] = {}
    for mem, score in sorted_candidates:
        query = mem["user_query"]
        matched_group = None

        for group_id, group_items in groups.items():
            first_query = group_items[0][0]["user_query"]
            similarity = _text_similarity(query, first_query)
            if similarity > question_similarity_threshold:
                matched_group = group_id
                break

        if matched_group is not None:
            groups[matched_group].append((mem, score))
        else:
            new_group_id = len(groups)
            groups[new_group_id] = [(mem, score)]

    # 每组内检测矛盾
    kept: list[tuple[dict, float]] = []
    for group_items in groups.values():
        if len(group_items) == 1:
            kept.extend(group_items)
            continue

        # 检测是否存在肯定+否定混合（简单矛盾检测）
        has_neg = any(_has_negation(m[0]["ai_response"]) for m in group_items)
        has_aff = any(_has_affirmation(m[0]["ai_response"]) for m in group_items)

        if has_neg and has_aff:
            # 存在矛盾，只保留最新一条（已按时间降序排序）
            kept.append(group_items[0])
        else:
            # 无矛盾，全部保留
            kept.extend(group_items)

    return kept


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

    # 1. 相似度过滤
    kept = _filter_by_relevance(candidates, threshold=th)

    # 2. 时间过滤（任务 3.4.1）
    kept = _filter_by_time(
        kept,
        max_age_days=config.RETRIEVAL_TIME_DECAY_DAYS,
        old_memory_threshold=config.RETRIEVAL_OLD_MEMORY_THRESHOLD,
    )

    # 3. exclude_ids 过滤
    kept = _filter_exclude_ids(kept, exclude_ids=exclude)

    # 4. 去重（任务 3.4.2）
    kept = _deduplicate(kept, threshold=config.RETRIEVAL_DEDUP_THRESHOLD)

    # 5. 冲突解决（任务 3.4.3）
    kept = _resolve_conflicts(kept)

    return kept
