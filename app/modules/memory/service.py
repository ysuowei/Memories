"""memory 业务编排：save_memory、importance 评分。

任务 2.1.3：实现"双写 PG + Milvus"的核心流程。
- 摘要 / 实体 / 主题在本轮为空占位，TODO(2.3) 接入 LLM 后填充
- 嵌入由 app/shared/embeddings.embed 提供，本轮为零向量占位
- importance_score 使用不依赖 LLM 的简化规则
"""
from __future__ import annotations

import logging

from app.modules.memory import repository
from app.modules.memory.schemas import MemoryCreate, MemoryResponse
from app.modules.session import repository as session_repo
from app.shared import embeddings

logger = logging.getLogger(__name__)

_IMPORTANCE_KEYWORDS = ("记住", "重要", "记一下", "别忘了", "牢记")


def score_importance(user_query: str, ai_response: str, entities: list[str]) -> float:
    """简化重要性评分（不依赖 LLM）。设计文档 §1.2 的子集。"""
    score = 0.5
    if any(kw in user_query for kw in _IMPORTANCE_KEYWORDS):
        score += 0.2
    if len(ai_response) >= 300:
        score += 0.1
    if len(entities) >= 3:
        score += 0.3
    return min(1.0, round(score, 3))


def save_memory(req: MemoryCreate) -> MemoryResponse:
    turn_id = repository.next_turn_id(req.session_id)

    summary: str | None = None      # TODO(2.3): LLM 生成
    entities: list[str] = []         # TODO(2.3): LLM / jieba 提取
    topics: list[str] = []           # TODO(2.3): LLM 生成

    importance = score_importance(req.user_query, req.ai_response, entities)
    vector = embeddings.embed(f"{req.user_query}\n{req.ai_response}")  # TODO(2.2): BGE-m3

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
