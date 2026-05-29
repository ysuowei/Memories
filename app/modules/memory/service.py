"""memory 业务编排：save_memory、importance 评分。

任务 2.1.3：实现"双写 PG + Milvus"的核心流程。
任务 2.2.4：score_importance 升级为完整规则版（明确指令 / 弱关键词 / 实体 / 情感 / 人工标记）；
            新增 decayed_importance（写入时不衰减，由检索层在排序前调用）。
任务 3.1.1：save_memory 完成双写后同步推送到 Redis 缓存。
任务 3.2.1：新增 get_memory / list_memories / update_memory / delete_memory。
任务 3.1.2：新增 archive_memories（归档低重要性且超过 1 年的记忆）。
任务 3.1.3：新增 refine_session_memories（提炼会话记忆）。

- 摘要 / 实体 / 主题在本轮为空占位，TODO(2.3) 接入 LLM 后填充
- 嵌入由 app/shared/embeddings.embed 提供（任务 2.2 已接入远程 API）
"""
from __future__ import annotations

import logging
from datetime import datetime, timezone
from uuid import UUID

from app.modules.memory import cache, repository
from app.modules.memory.schemas import (
    MemoryCreate,
    MemoryListQuery,
    MemoryListResponse,
    MemoryResponse,
    MemoryUpdate,
)
from app.modules.session import repository as session_repo
from app.shared import embeddings, llm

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

    # 任务 3.1.1：同步推送到 Redis 缓存
    cache.push_recent(
        req.session_id,
        memory_id=row["id"],
        user_query=row["user_query"],
        ai_response=row["ai_response"],
        summary=row["summary"],
        importance_score=row["importance_score"],
        created_at=row["created_at"],
    )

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


def get_memory(memory_id: UUID, user_id: UUID) -> MemoryResponse | None:
    """查询记忆详情（任务 3.2.1）。

    Args:
        memory_id: 记忆 ID
        user_id: 用户 ID（数据隔离）

    Returns:
        记忆详情，若不存在或不属于当前用户返回 None
    """
    row = repository.get_by_id(memory_id, user_id)
    if row is None:
        return None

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


def list_memories(user_id: UUID, query: MemoryListQuery) -> MemoryListResponse:
    """查询记忆列表（任务 3.2.1 + 3.2.2）。

    Args:
        user_id: 用户 ID（数据隔离）
        query: 查询参数（分页 + 过滤）

    Returns:
        记忆列表响应
    """
    total, rows = repository.list_by_user(
        user_id=user_id,
        session_id=query.session_id,
        start_date=query.start_date,
        end_date=query.end_date,
        min_importance=query.min_importance,
        keyword=query.keyword,
        is_archived=query.is_archived,
        limit=query.limit,
        offset=query.offset,
    )

    items = [
        MemoryResponse(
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
        for row in rows
    ]

    return MemoryListResponse(total=total, items=items)


def update_memory(
    memory_id: UUID,
    user_id: UUID,
    update_data: MemoryUpdate,
) -> MemoryResponse | None:
    """更新记忆（任务 3.2.1）。

    Args:
        memory_id: 记忆 ID
        user_id: 用户 ID（数据隔离）
        update_data: 更新数据（仅 importance_score / is_pinned）

    Returns:
        更新后的记忆详情，若不存在或不属于当前用户返回 None
    """
    row = repository.update_by_id(
        memory_id,
        user_id,
        importance_score=update_data.importance_score,
        is_pinned=update_data.is_pinned,
    )
    if row is None:
        return None

    # 清空 Redis 缓存（importance_score 变化会影响检索排序）
    cache.clear_recent(row["session_id"])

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


def delete_memory(memory_id: UUID, user_id: UUID) -> bool:
    """删除记忆（任务 3.2.1）。

    Args:
        memory_id: 记忆 ID
        user_id: 用户 ID（数据隔离）

    Returns:
        是否删除成功
    """
    # 先查询获取 session_id（用于清空缓存）
    row = repository.get_by_id(memory_id, user_id)
    if row is None:
        return False

    session_id = row["session_id"]

    # 删除 PG 记录
    deleted = repository.delete_by_id(memory_id, user_id)
    if not deleted:
        return False

    # 删除 Milvus 向量
    repository.delete_vector(memory_id)

    # 清空 Redis 缓存
    cache.clear_recent(session_id)

    return True


def archive_memories(
    importance_threshold: float = 0.3,
    age_days: int = 365,
    dry_run: bool = False,
) -> dict:
    """归档低重要性且超过指定天数的记忆（任务 3.1.2）。

    Args:
        importance_threshold: 重要性阈值
        age_days: 年龄阈值（天）
        dry_run: 仅统计不实际归档

    Returns:
        {"archived_count": int, "affected_users": int, "oldest_archived": datetime | None}
    """
    return repository.archive_old_memories(
        importance_threshold=importance_threshold,
        age_days=age_days,
        dry_run=dry_run,
    )


def refine_session_memories(
    session_id: UUID | None = None,
    limit: int = 10,
    dry_run: bool = False,
) -> dict:
    """提炼会话记忆（任务 3.1.3）。

    Args:
        session_id: 指定会话 ID（可选）
        limit: 最多处理会话数
        dry_run: 仅统计不实际提炼

    Returns:
        {"refined_count": int, "generated_memories": int, "failed_sessions": list[UUID]}
    """
    # 查询符合条件的会话
    if session_id is not None:
        # 指定会话
        sessions_to_refine = [{"session_id": session_id}]
    else:
        # 查询所有符合条件的会话
        sessions_to_refine = repository.get_sessions_for_refine(
            min_memory_count=5,
            inactive_days=7,
            limit=limit,
        )

    if dry_run:
        return {
            "refined_count": len(sessions_to_refine),
            "generated_memories": 0,
            "failed_sessions": [],
        }

    # 逐个会话提炼
    generated_count = 0
    failed_sessions = []

    for session_info in sessions_to_refine:
        sid = session_info["session_id"]
        try:
            # 查询会话记忆
            memories = repository.get_session_memories(sid)
            if len(memories) < 5:
                continue

            # 构造 LLM prompt
            memory_texts = []
            for i, mem in enumerate(memories, 1):
                memory_texts.append(
                    f"{i}. 用户：{mem['user_query']}\n   AI：{mem['ai_response']}"
                )

            prompt = f"""以下是用户在一次会话中的对话记录，请提炼出核心主题和关键信息：

{chr(10).join(memory_texts)}

请以简洁的方式总结这次会话的核心内容（不超过 200 字），包括：
1. 主要讨论的主题
2. 用户的核心需求或问题
3. 关键结论或建议

总结："""

            # 调用 LLM 生成摘要
            summary = llm.chat_complete([{"role": "user", "content": prompt}])

            # 生成嵌入向量
            vector = embeddings.embed(summary)

            # 保存提炼记忆
            user_id = memories[0]["user_id"]
            turn_id = repository.next_turn_id(sid)

            row = repository.insert_pg(
                user_id=user_id,
                session_id=sid,
                turn_id=turn_id,
                user_query="【会话提炼】",
                ai_response=summary,
                summary=summary,
                entities=[],
                topics=["会话提炼"],
                importance_score=0.8,
            )

            repository.insert_vector(
                memory_id=row["id"],
                vector=vector,
                user_id=user_id,
                session_id=sid,
                importance_score=0.8,
            )

            generated_count += 1

        except Exception as exc:  # noqa: BLE001
            logger.exception("refine session %s failed: %s", sid, exc)
            failed_sessions.append(sid)

    return {
        "refined_count": len(sessions_to_refine),
        "generated_memories": generated_count,
        "failed_sessions": failed_sessions,
    }
