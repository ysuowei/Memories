"""memory 业务编排：save_memory、importance 评分。

任务 2.1.3：实现"双写 PG + Milvus"的核心流程。
任务 2.2.4：score_importance 升级为完整规则版（明确指令 / 弱关键词 / 实体 / 情感 / 人工标记）；
            新增 decayed_importance（写入时不衰减，由检索层在排序前调用）。

- 摘要 / 实体 / 主题在本轮为空占位，TODO(2.3) 接入 LLM 后填充
- 嵌入由 app/shared/embeddings.embed 提供（任务 2.2 已接入远程 API）
"""
from __future__ import annotations

import logging
from datetime import datetime, timezone

from app.modules.memory import repository
from app.modules.memory.schemas import MemoryCreate, MemoryResponse
from app.modules.session import repository as session_repo
from app.shared import embeddings

logger = logging.getLogger(__name__)

# 明确指令类（命中即 +1.0，封顶 1.0）
_DIRECTIVE_PHRASES = ("请记住", "请记下", "牢记", "务必记住", "一定要记住", "帮我记住")
# 弱关键词（+0.2）
_WEAK_KEYWORDS = ("记住", "重要", "记一下", "别忘了")
# 情感词（命中 ≥1 + 感叹号 ≥2 才算"强烈情感"，避免误命中）
_EMOTION_WORDS = (
    "太棒了", "非常", "糟糕", "讨厌", "喜欢", "讨厌", "气死", "开心",
    "难过", "兴奋", "失望", "愤怒",
)


def score_importance(
    user_query: str,
    ai_response: str,
    entities: list[str],
    is_pinned: bool = False,
) -> float:
    """完整重要性评分（CLAUDE.md §7.2）。

    规则（累加，最终 clamp 到 [0, 1]）：
      - 基础 0.5
      - 明确指令"请记住/牢记..." +1.0
      - 弱关键词"记住/重要/..." +0.2（与明确指令互斥，已命中明确指令则不再加）
      - 实体数 ≥ 3 +0.3
      - 强烈情感（情感词 ≥1 且感叹号 ≥2）+0.2
      - 人工标记 is_pinned +0.5
    """
    score = 0.5

    if any(p in user_query for p in _DIRECTIVE_PHRASES):
        score += 1.0
    elif any(kw in user_query for kw in _WEAK_KEYWORDS):
        score += 0.2

    if len(entities) >= 3:
        score += 0.3

    exclam = user_query.count("!") + user_query.count("！")
    if exclam >= 2 and any(w in user_query for w in _EMOTION_WORDS):
        score += 0.2

    if is_pinned:
        score += 0.5

    return round(max(0.0, min(1.0, score)), 3)


def decayed_importance(score: float, created_at: datetime, *, now: datetime | None = None) -> float:
    """对静态 importance 做时间衰减：超 30 天每天 -0.01，下限 0。

    写入路径不调用本函数；由 retrieval pipeline 在最终排序前调用，
    避免衰减信息持久化到数据库（衰减只是"动态视图"，不是事实）。
    """
    if now is None:
        now = datetime.now(timezone.utc)
    if created_at.tzinfo is None:
        created_at = created_at.replace(tzinfo=timezone.utc)

    days = (now - created_at).total_seconds() / 86400.0
    if days <= 30:
        return round(max(0.0, min(1.0, score)), 3)

    decay = (days - 30) * 0.01
    return round(max(0.0, min(1.0, score - decay)), 3)


def save_memory(req: MemoryCreate) -> MemoryResponse:
    turn_id = repository.next_turn_id(req.session_id)

    summary: str | None = None      # TODO(2.3): LLM 生成
    entities: list[str] = []         # TODO(2.3): LLM / jieba 提取
    topics: list[str] = []           # TODO(2.3): LLM 生成

    importance = score_importance(req.user_query, req.ai_response, entities)
    vector = embeddings.embed(f"{req.user_query}\n{req.ai_response}")

    row = repository.insert_pg(
        user_id=req.user_id,
        session_id=req.session_id,
        turn_id=turn_id,
        user_query=req.user_query,
        ai_response=req.ai_response,
        summary=summary,
        entities=entities,
        topics=topics,
        importance_score=importance,
    )

    repository.insert_vector(
        memory_id=row["id"],
        vector=vector,
        user_id=req.user_id,
        session_id=req.session_id,
        importance_score=importance,
    )

    session_repo.touch_updated_at(req.session_id)

    return MemoryResponse(
        memory_id=row["id"],
        user_id=row["user_id"],
        session_id=row["session_id"],
        turn_id=row["turn_id"],
        user_query=row["user_query"],
        ai_response=row["ai_response"],
        summary=row["summary"],
        entities=list(row["entities"]),
        topics=list(row["topics"]),
        importance_score=row["importance_score"],
        created_at=row["created_at"],
    )
