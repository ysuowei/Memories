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
from app.modules.memory.extraction import extract as extract_entities_and_topics
from app.modules.memory.extraction import extract_typed as extract_typed_entities
from app.modules.memory.schemas import (
    BatchOperationResponse,
    CleanupConfigResponse,
    CleanupConfigUpdate,
    GraphEdge,
    GraphNode,
    KnowledgeGraphResponse,
    MarkdownImportRequest,
    MarkdownImportResponse,
    MemoryCreate,
    MemoryListQuery,
    MemoryListResponse,
    MemoryMergeRequest,
    MemoryMergeResponse,
    MemoryResponse,
    MemoryUpdate,
    SemanticSearchItem,
    SemanticSearchRequest,
    SemanticSearchResponse,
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

    typed_entities, topics, summary = extract_typed_entities(
        req.user_query, req.ai_response
    )
    entities = [e["name"] for e in typed_entities]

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
        is_archived=row.get("is_archived", False),
    )

    # 知识图谱深化：实体归一同步（非阻塞，失败不影响主链路）
    _sync_canonical_entities(req.user_id, typed_entities)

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
        is_archived=row.get("is_archived", False),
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
        is_archived=row.get("is_archived", False),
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
        is_archived=row.get("is_archived", False),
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


# ── 语义搜索 ──────────────────────────────────────────────

def semantic_search(user_id: UUID, req: SemanticSearchRequest) -> SemanticSearchResponse:
    """语义搜索：复用检索 pipeline（embed → Milvus → rerank）。"""
    from app.modules.retrieval.schemas import RetrieveQuery
    from app.modules.retrieval.service import retrieve_memories

    results = retrieve_memories(RetrieveQuery(
        user_id=user_id,
        session_id=req.session_id,
        query=req.query,
        top_k=req.top_k,
        coarse_top_n=min(req.top_k * 10, 200),
    ))

    items = []
    for r in results:
        items.append(SemanticSearchItem(
            memory=MemoryResponse(
                memory_id=r.memory_id,
                user_id=user_id,
                session_id=UUID(int=0),  # placeholder
                turn_id=0,
                user_query=r.user_query,
                ai_response=r.ai_response,
                summary=r.summary,
                importance_score=r.importance_score,
                created_at=r.created_at,
                is_archived=r.is_archived,
            ),
            relevance_score=r.relevance_score,
        ))

    # 回填完整信息
    memory_ids = [item.memory.memory_id for item in items]
    if memory_ids:
        rows = {row["id"]: row for row in _batch_get(memory_ids)}
        enriched = []
        for item in items:
            row = rows.get(item.memory.memory_id)
            if row:
                enriched.append(SemanticSearchItem(
                    memory=_row_to_response(row),
                    relevance_score=item.relevance_score,
                ))
        return SemanticSearchResponse(items=enriched)

    return SemanticSearchResponse(items=items)


def _batch_get(memory_ids: list[UUID]) -> list[dict]:
    """批量获取记忆（不做用户过滤，调用方已验证）。"""
    from sqlalchemy import select as sa_select
    from app.modules.memory.models import memories
    from app.shared import db

    engine = db.get_engine()
    with engine.connect() as conn:
        rows = conn.execute(
            sa_select(memories).where(memories.c.id.in_(memory_ids))
        ).all()
    return [dict(r._mapping) for r in rows]


def _row_to_response(row: dict) -> MemoryResponse:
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
        is_archived=row.get("is_archived", False),
    )


# ── 批量操作 ──────────────────────────────────────────────

def batch_delete_memories(user_id: UUID, memory_ids: list[UUID]) -> BatchOperationResponse:
    """批量删除记忆。"""
    success_count, failed_ids = repository.batch_delete(memory_ids, user_id)
    return BatchOperationResponse(success_count=success_count, failed_ids=failed_ids)


def batch_archive_memories(user_id: UUID, memory_ids: list[UUID]) -> BatchOperationResponse:
    """批量归档记忆。"""
    count = repository.batch_archive(memory_ids, user_id)
    failed = memory_ids[count:] if count < len(memory_ids) else []
    return BatchOperationResponse(success_count=count, failed_ids=failed)


def batch_unarchive_memories(user_id: UUID, memory_ids: list[UUID]) -> BatchOperationResponse:
    """批量取消归档记忆。"""
    count = repository.batch_unarchive(memory_ids, user_id)
    failed = memory_ids[count:] if count < len(memory_ids) else []
    return BatchOperationResponse(success_count=count, failed_ids=failed)


# ── 记忆合并 ──────────────────────────────────────────────

def merge_memories(user_id: UUID, req: MemoryMergeRequest) -> MemoryMergeResponse:
    """合并多条记忆为一条摘要记忆。"""
    from app.shared.llm import ChatMessage

    # 获取所有待合并记忆
    rows = []
    for mid in req.memory_ids:
        row = repository.get_by_id(mid, user_id)
        if row is None:
            from fastapi import HTTPException
            raise HTTPException(status_code=404, detail=f"Memory {mid} not found")
        rows.append(row)

    # 构造 LLM 合并 prompt
    texts = []
    for i, row in enumerate(rows, 1):
        texts.append(f"{i}. 用户: {row['user_query']}\n   AI: {row['ai_response']}")

    prompt = f"""将以下多段对话记忆合并为一条综合性摘要：

{chr(10).join(texts)}

要求：
1. 保留所有关键信息和结论
2. 去除重复内容
3. 以清晰简洁的方式组织
4. 不超过 300 字

合并摘要："""

    merged_text = llm.chat_complete(
        [ChatMessage(role="user", content=prompt)],
        max_tokens=500,
        temperature=0.3,
    )

    # 提取实体/主题
    all_queries = " ".join(r["user_query"] for r in rows)
    entities, topics, summary = extract_entities_and_topics(all_queries, merged_text)

    # 创建新记忆
    session_id = rows[0]["session_id"]
    turn_id = repository.next_turn_id(session_id)
    max_importance = max(float(r["importance_score"]) for r in rows)

    vector = embeddings.embed(f"【记忆合并】\n{merged_text}")

    new_row = repository.insert_pg(
        user_id=user_id,
        session_id=session_id,
        turn_id=turn_id,
        user_query="【记忆合并】",
        ai_response=merged_text,
        summary=summary or merged_text[:100],
        entities=entities,
        topics=topics,
        importance_score=min(max_importance + 0.1, 1.0),
    )

    repository.insert_vector(
        memory_id=new_row["id"],
        vector=vector,
        user_id=user_id,
        session_id=session_id,
        importance_score=min(max_importance + 0.1, 1.0),
    )

    # 归档原始记忆
    archived_ids: list[UUID] = []
    if req.archive_originals:
        repository.batch_archive(req.memory_ids, user_id)
        archived_ids = list(req.memory_ids)

    return MemoryMergeResponse(
        merged_memory=_row_to_response(new_row),
        archived_ids=archived_ids,
    )


# ── 回填实体/主题 ──────────────────────────────────────────

def backfill_entities(user_id: UUID, *, limit: int = 50) -> dict:
    """回填已有记忆的实体/主题/摘要。

    定位条件：entities 与 topics 同时为空数组的记忆（含已归档）。
    """
    from sqlalchemy import func, or_, select as sa_select, update as sa_update
    from app.modules.memory.models import memories
    from app.shared import db

    engine = db.get_engine()
    with engine.connect() as conn:
        # PG ARRAY 判空：cardinality=0 即长度为 0
        empty_entities = func.coalesce(func.cardinality(memories.c.entities), 0) == 0
        empty_topics = func.coalesce(func.cardinality(memories.c.topics), 0) == 0
        rows = conn.execute(
            sa_select(memories.c.id, memories.c.user_query, memories.c.ai_response)
            .where(memories.c.user_id == user_id)
            .where(empty_entities)
            .where(empty_topics)
            .order_by(memories.c.created_at.desc())
            .limit(limit)
        ).all()

    processed = 0
    failed = 0
    for row in rows:
        try:
            entities, topics, summary = extract_entities_and_topics(
                row.user_query, row.ai_response
            )
            # 抽取仍为空则视为失败，避免把空值再次写回
            if not entities and not topics:
                failed += 1
                continue
            with engine.begin() as conn:
                conn.execute(
                    sa_update(memories)
                    .where(memories.c.id == row.id)
                    .values(entities=entities, topics=topics, summary=summary)
                )
            processed += 1
        except Exception:  # noqa: BLE001
            failed += 1

    return {"scanned": len(rows), "processed": processed, "failed": failed}


# ── 清理配置 ──────────────────────────────────────────────

def get_cleanup_config(user_id: UUID) -> CleanupConfigResponse:
    """获取用户清理配置。"""
    row = repository.get_cleanup_config(user_id)
    if row is None:
        return CleanupConfigResponse()
    return CleanupConfigResponse(
        auto_archive_enabled=row["auto_archive_enabled"],
        importance_threshold=row["importance_threshold"],
        age_days=row["age_days"],
    )


def update_cleanup_config(user_id: UUID, req: CleanupConfigUpdate) -> CleanupConfigResponse:
    """更新用户清理配置。"""
    row = repository.upsert_cleanup_config(
        user_id,
        auto_archive_enabled=req.auto_archive_enabled,
        importance_threshold=req.importance_threshold,
        age_days=req.age_days,
    )
    return CleanupConfigResponse(
        auto_archive_enabled=row["auto_archive_enabled"],
        importance_threshold=row["importance_threshold"],
        age_days=row["age_days"],
    )


# ── 知识图谱 ──────────────────────────────────────────────

def _sync_canonical_entities(
    user_id: UUID, typed_entities: list[dict[str, str]]
) -> None:
    """将本轮抽取的带类型实体归一到 canonical 层（非阻塞）。

    失败仅告警，绝不影响 save_memory 主链路。
    """
    if not typed_entities:
        return
    try:
        from app.modules.memory import entity_norm
        for ent in typed_entities:
            entity_norm.upsert_canonical(
                user_id, ent["name"], entity_type=ent.get("type", "unknown")
            )
    except Exception as exc:  # noqa: BLE001
        logger.warning("canonical entity sync failed (non-blocking): %s", exc)


def build_knowledge_graph(
    user_id: UUID, *, limit: int = 200, min_importance: float = 0.3,
    normalize: bool = True,
) -> KnowledgeGraphResponse:
    """构建知识图谱数据（节点 + 边）。

    normalize=True（默认）：entity 按 canonical 实体聚合（消歧归一后），
      不同写法的同一实体合并为一个节点，节点 id=canonical_id，
      携带 entity_type 与 aliases。topic 仍按字符串聚合。
    normalize=False：退回旧行为（按 surface 字符串聚合）。
    """
    from collections import Counter

    rows = repository.get_entities_topics_for_graph(
        user_id, limit=limit, min_importance=min_importance
    )

    surface_to_cid: dict[str, str] = {}
    canon_meta: dict[str, dict] = {}
    if normalize:
        from app.modules.memory import entity_service
        surface_to_cid, canon_meta = entity_service.get_graph_lookup(user_id)

    def entity_node_id(surface: str) -> str:
        """归一模式下解析 entity surface 到 canonical_id；未归一则用原串。"""
        return surface_to_cid.get(surface, surface) if normalize else surface

    node_counts: Counter[str] = Counter()
    edge_counts: Counter[tuple[str, str]] = Counter()
    node_types: dict[str, str] = {}        # graph 着色用："entity" | "topic"
    node_labels: dict[str, str] = {}
    node_entity_types: dict[str, str] = {}
    node_aliases: dict[str, list[str]] = {}

    for row in rows:
        entities = list(row.get("entities") or [])
        topics = list(row.get("topics") or [])

        ids_in_row: list[str] = []
        for e in entities:
            nid = entity_node_id(e)
            node_counts[nid] += 1
            node_types[nid] = "entity"
            if nid in canon_meta:
                meta = canon_meta[nid]
                node_labels[nid] = meta["name"]
                node_entity_types[nid] = meta["entity_type"]
                node_aliases[nid] = meta["aliases"]
            else:
                node_labels.setdefault(nid, e)
                node_entity_types.setdefault(nid, "unknown")
            ids_in_row.append(nid)
        for t in topics:
            node_counts[t] += 1
            node_types[t] = "topic"
            node_labels.setdefault(t, t)
            node_entity_types.setdefault(t, "topic")
            ids_in_row.append(t)

        # 同一记忆内两两共现边（去重同节点）
        unique_ids = list(dict.fromkeys(ids_in_row))
        for i in range(len(unique_ids)):
            for j in range(i + 1, len(unique_ids)):
                pair = tuple(sorted([unique_ids[i], unique_ids[j]]))
                edge_counts[pair] += 1

    nodes = [
        GraphNode(
            id=nid,
            type=node_types[nid],
            label=node_labels.get(nid, nid),
            weight=count,
            entity_type=node_entity_types.get(nid, "unknown"),
            aliases=node_aliases.get(nid, []),
        )
        for nid, count in node_counts.most_common(100)
    ]
    node_ids = {n.id for n in nodes}

    edges = [
        GraphEdge(source=pair[0], target=pair[1], weight=count)
        for pair, count in edge_counts.most_common(300)
        if pair[0] in node_ids and pair[1] in node_ids
    ]

    return KnowledgeGraphResponse(nodes=nodes, edges=edges)


# ── Markdown 导入 ──────────────────────────────────────────────

def _split_markdown_by_headings(content: str) -> list[tuple[str, str]]:
    """按标题分割 Markdown 内容。"""
    import re

    # 匹配 # 开头的标题行
    heading_pattern = re.compile(r'^(#{1,6})\s+(.+)$', re.MULTILINE)

    # 找到所有标题位置
    matches = list(heading_pattern.finditer(content))

    if not matches:
        # 没有标题，整个作为一段
        return [("文档内容", content.strip())]

    parts = []
    for i, match in enumerate(matches):
        heading = match.group(2).strip()
        start = match.end()
        end = matches[i + 1].start() if i + 1 < len(matches) else len(content)
        section_content = content[start:end].strip()
        if section_content:
            parts.append((heading, section_content))

    return parts


def import_markdown(user_id: UUID, req: MarkdownImportRequest) -> MarkdownImportResponse:
    """导入 Markdown 文档为记忆（自动归档）。"""
    # 创建一个临时会话用于导入
    session_row = session_repo.create(user_id=user_id, title=f"导入: {req.source_name}")
    session_id = session_row["id"]

    imported_memories = []

    if req.auto_split:
        # 按标题分割
        sections = _split_markdown_by_headings(req.content)
        for heading, content in sections:
            # 构造 user_query 和 ai_response
            user_query = f"【{req.source_name}】{heading}"
            ai_response = content

            # 提取实体/主题
            entities, topics, summary = extract_entities_and_topics(user_query, ai_response)
            importance = score_importance(user_query, ai_response, entities)
            vector = embeddings.embed(f"{user_query}\n{ai_response}")

            # 插入到 PG（直接标记为已归档）
            row = repository.insert_pg(
                user_id=user_id,
                session_id=session_id,
                turn_id=repository.next_turn_id(session_id),
                user_query=user_query,
                ai_response=ai_response,
                summary=summary,
                entities=entities,
                topics=topics,
                importance_score=importance,
                is_archived=True,
            )

            # 插入到 Milvus
            repository.insert_vector(
                memory_id=row["id"],
                vector=vector,
                user_id=user_id,
                session_id=session_id,
                importance_score=importance,
            )

            imported_memories.append(_row_to_response(row))
    else:
        # 整个文档作为一条记忆
        user_query = f"【{req.source_name}】文档内容"
        ai_response = req.content

        entities, topics, summary = extract_entities_and_topics(user_query, ai_response)
        importance = score_importance(user_query, ai_response, entities)
        vector = embeddings.embed(f"{user_query}\n{ai_response}")

        row = repository.insert_pg(
            user_id=user_id,
            session_id=session_id,
            turn_id=repository.next_turn_id(session_id),
            user_query=user_query,
            ai_response=ai_response,
            summary=summary,
            entities=entities,
            topics=topics,
            importance_score=importance,
            is_archived=True,
        )

        repository.insert_vector(
            memory_id=row["id"],
            vector=vector,
            user_id=user_id,
            session_id=session_id,
            importance_score=importance,
        )

        imported_memories.append(_row_to_response(row))

    return MarkdownImportResponse(
        imported_count=len(imported_memories),
        memories=imported_memories,
    )
