"""规范实体服务：存量灌入、按实体查记忆、合并建议、手动合并。

依赖 entity_norm.upsert_canonical 做保守归一；激进合并以“建议”形式
产出（substring 包含 + embedding 相似度），需人工确认才执行。

数据隔离：所有函数透传 user_id。
"""
from __future__ import annotations

import logging
import uuid
from typing import Any
from uuid import UUID

from sqlalchemy import func, or_, select, update
from sqlalchemy.dialects.postgresql import insert as pg_insert

from app.modules.memory import entity_norm
from app.modules.memory.models import (
    canonical_entities,
    entity_merge_suggestions,
    entity_surface_map,
    memories,
)
from app.modules.memory.schemas import (
    EntityListResponse,
    EntityMergeResponse,
    EntityResponse,
    MergeSuggestionItem,
    MergeSuggestionListResponse,
    NormalizeResponse,
)
from app.shared import db

logger = logging.getLogger(__name__)

# 相似度合并建议阈值（canonical_name 的 embedding 余弦）
_SIMILARITY_THRESHOLD = 0.88
# 扫描建议时每用户最多比较的实体数（控制 O(n²) 成本）
_SUGGEST_SCAN_LIMIT = 300


def _row_to_entity(row: Any) -> EntityResponse:
    return EntityResponse(
        id=row.id,
        canonical_name=row.canonical_name,
        entity_type=row.entity_type,
        aliases=list(row.aliases or []),
        mention_count=row.mention_count,
    )


def normalize_existing(user_id: UUID, *, limit: int = 500) -> NormalizeResponse:
    """存量灌入：扫描 memories 的 entities（surface）归一到 canonical。

    topics 不入规范实体层（它们本就是受控标签），只处理 entities。
    按 surface 出现次数累加 mention_count。
    """
    engine = db.get_engine()
    with engine.connect() as conn:
        rows = conn.execute(
            select(memories.c.entities)
            .where(memories.c.user_id == user_id)
            .order_by(memories.c.created_at.desc())
            .limit(limit)
        ).all()

    # 统计每个 surface 的出现次数
    surface_counts: dict[str, int] = {}
    for row in rows:
        for surface in (row.entities or []):
            surface_counts[surface] = surface_counts.get(surface, 0) + 1

    scanned = sum(surface_counts.values())
    for surface, count in surface_counts.items():
        cid = entity_norm.upsert_canonical(user_id, surface, increment=False)
        if cid is None:
            continue
        # 一次性补足出现次数（upsert 的 increment=False 不计数）
        with engine.begin() as conn:
            conn.execute(
                update(canonical_entities)
                .where(canonical_entities.c.id == cid)
                .values(mention_count=canonical_entities.c.mention_count + count)
            )

    # 灌入后统计总数 + 产出合并建议
    suggestions = scan_merge_suggestions(user_id)
    with engine.connect() as conn:
        total = conn.execute(
            select(func.count())
            .select_from(canonical_entities)
            .where(canonical_entities.c.user_id == user_id)
        ).scalar_one()

    return NormalizeResponse(
        scanned=scanned, canonical_count=int(total), suggestions=suggestions
    )


def list_entities(
    user_id: UUID, *, keyword: str | None = None, limit: int = 50, offset: int = 0
) -> EntityListResponse:
    """规范实体列表（按提及次数降序）。"""
    engine = db.get_engine()
    base = select(canonical_entities).where(canonical_entities.c.user_id == user_id)
    count_q = (
        select(func.count())
        .select_from(canonical_entities)
        .where(canonical_entities.c.user_id == user_id)
    )
    if keyword:
        like = f"%{keyword}%"
        cond = canonical_entities.c.canonical_name.ilike(like)
        base = base.where(cond)
        count_q = count_q.where(cond)

    with engine.connect() as conn:
        total = conn.execute(count_q).scalar_one()
        rows = conn.execute(
            base.order_by(canonical_entities.c.mention_count.desc())
            .limit(limit)
            .offset(offset)
        ).all()

    return EntityListResponse(
        total=int(total), items=[_row_to_entity(r) for r in rows]
    )


def get_surfaces(user_id: UUID, canonical_id: UUID) -> list[str]:
    """获取某规范实体的全部 surface（含 canonical_name 与 aliases）。"""
    engine = db.get_engine()
    with engine.connect() as conn:
        rows = conn.execute(
            select(entity_surface_map.c.surface)
            .where(entity_surface_map.c.user_id == user_id)
            .where(entity_surface_map.c.canonical_id == canonical_id)
        ).all()
    return [r.surface for r in rows]


def get_graph_lookup(user_id: UUID) -> tuple[dict[str, str], dict[str, dict]]:
    """构建图谱聚合所需的查找表。

    Returns:
        (surface_to_canonical_id, canonical_meta)
        - surface_to_canonical_id: {surface: canonical_id_str}
        - canonical_meta: {canonical_id_str: {name, entity_type, aliases}}
    """
    engine = db.get_engine()
    with engine.connect() as conn:
        map_rows = conn.execute(
            select(entity_surface_map.c.surface, entity_surface_map.c.canonical_id)
            .where(entity_surface_map.c.user_id == user_id)
        ).all()
        ent_rows = conn.execute(
            select(canonical_entities.c.id, canonical_entities.c.canonical_name,
                   canonical_entities.c.entity_type, canonical_entities.c.aliases)
            .where(canonical_entities.c.user_id == user_id)
        ).all()

    surface_to_cid = {r.surface: str(r.canonical_id) for r in map_rows}
    meta = {
        str(r.id): {
            "name": r.canonical_name,
            "entity_type": r.entity_type,
            "aliases": list(r.aliases or []),
        }
        for r in ent_rows
    }
    return surface_to_cid, meta


def find_memory_ids_by_entity(
    user_id: UUID, canonical_id: UUID, *, limit: int = 50, offset: int = 0
) -> tuple[int, list[UUID]]:
    """精确查询：包含该规范实体任一 surface 的记忆 id（含已归档）。

    用 PG 数组重叠运算符 && 在 entities 列上匹配，替代前端 includes 过滤。
    """
    surfaces = get_surfaces(user_id, canonical_id)
    if not surfaces:
        return 0, []

    engine = db.get_engine()
    # entities && ARRAY[...] —— 数组有交集
    overlap = memories.c.entities.op("&&")(surfaces)
    with engine.connect() as conn:
        total = conn.execute(
            select(func.count())
            .select_from(memories)
            .where(memories.c.user_id == user_id)
            .where(overlap)
        ).scalar_one()
        rows = conn.execute(
            select(memories.c.id)
            .where(memories.c.user_id == user_id)
            .where(overlap)
            .order_by(memories.c.created_at.desc())
            .limit(limit)
            .offset(offset)
        ).all()
    return int(total), [r.id for r in rows]


# ── 合并建议：substring 包含 + embedding 相似度 ──────────────


def _cosine(a: list[float], b: list[float]) -> float:
    import math

    dot = sum(x * y for x, y in zip(a, b))
    na = math.sqrt(sum(x * x for x in a))
    nb = math.sqrt(sum(y * y for y in b))
    if na == 0 or nb == 0:
        return 0.0
    return dot / (na * nb)


def scan_merge_suggestions(user_id: UUID) -> int:
    """扫描产出合并建议（不自动合并）。返回新增建议数。

    规则：
      1. substring 包含：一个 canonical_name 是另一个的子串（如“北京”⊂“北京市”），score=0.95
      2. embedding 相似度：canonical_name 向量余弦 > 阈值，score=余弦值
    已存在（任意方向）或已处理过的实体对不重复产出。
    """
    from app.shared import embeddings

    engine = db.get_engine()
    with engine.connect() as conn:
        rows = conn.execute(
            select(canonical_entities.c.id, canonical_entities.c.canonical_name)
            .where(canonical_entities.c.user_id == user_id)
            .order_by(canonical_entities.c.mention_count.desc())
            .limit(_SUGGEST_SCAN_LIMIT)
        ).all()

    if len(rows) < 2:
        return 0

    ids = [r.id for r in rows]
    names = [r.canonical_name for r in rows]

    # 已存在的实体对（任意方向 / 任意状态）跳过
    with engine.connect() as conn:
        existing_rows = conn.execute(
            select(entity_merge_suggestions.c.left_id, entity_merge_suggestions.c.right_id)
            .where(entity_merge_suggestions.c.user_id == user_id)
        ).all()
    existing: set[frozenset] = {frozenset((e.left_id, e.right_id)) for e in existing_rows}

    # 计算 embeddings（带缓存，批量）
    try:
        vectors = embeddings.embed_batch(names)
    except Exception as exc:  # noqa: BLE001
        logger.warning("suggestion embeddings failed, fallback to substring only: %s", exc)
        vectors = None

    candidates: list[tuple[UUID, UUID, str, float]] = []
    n = len(rows)
    for i in range(n):
        for j in range(i + 1, n):
            if frozenset((ids[i], ids[j])) in existing:
                continue
            ni, nj = names[i], names[j]
            reason = ""
            score = 0.0
            if ni and nj and (ni in nj or nj in ni) and ni != nj:
                reason, score = "substring", 0.95
            elif vectors is not None:
                cos = _cosine(vectors[i], vectors[j])
                if cos >= _SIMILARITY_THRESHOLD:
                    reason, score = "similarity", round(cos, 4)
            if reason:
                candidates.append((ids[i], ids[j], reason, score))

    if not candidates:
        return 0

    with engine.begin() as conn:
        for left_id, right_id, reason, score in candidates:
            stmt = pg_insert(entity_merge_suggestions).values(
                id=uuid.uuid4(),
                user_id=user_id,
                left_id=left_id,
                right_id=right_id,
                reason=reason,
                score=score,
                status="pending",
            ).on_conflict_do_nothing(index_elements=["user_id", "left_id", "right_id"])
            conn.execute(stmt)

    return len(candidates)


def list_merge_suggestions(user_id: UUID) -> MergeSuggestionListResponse:
    """列出待确认的合并建议（status=pending），含两端实体详情。"""
    engine = db.get_engine()
    ce = canonical_entities
    with engine.connect() as conn:
        sug_rows = conn.execute(
            select(entity_merge_suggestions)
            .where(entity_merge_suggestions.c.user_id == user_id)
            .where(entity_merge_suggestions.c.status == "pending")
            .order_by(entity_merge_suggestions.c.score.desc())
        ).all()
        if not sug_rows:
            return MergeSuggestionListResponse(items=[])

        # 批量取两端实体
        entity_ids = {s.left_id for s in sug_rows} | {s.right_id for s in sug_rows}
        ent_rows = conn.execute(
            select(ce).where(ce.c.id.in_(entity_ids))
        ).all()
    ent_map = {r.id: _row_to_entity(r) for r in ent_rows}

    items = []
    for s in sug_rows:
        left = ent_map.get(s.left_id)
        right = ent_map.get(s.right_id)
        if left is None or right is None:
            continue
        items.append(MergeSuggestionItem(
            id=s.id, left=left, right=right, reason=s.reason, score=s.score
        ))
    return MergeSuggestionListResponse(items=items)


def reject_suggestion(user_id: UUID, suggestion_id: UUID) -> bool:
    """忽略一条合并建议。"""
    engine = db.get_engine()
    with engine.begin() as conn:
        result = conn.execute(
            update(entity_merge_suggestions)
            .where(entity_merge_suggestions.c.id == suggestion_id)
            .where(entity_merge_suggestions.c.user_id == user_id)
            .values(status="rejected")
        )
    return result.rowcount > 0


def merge_entities(
    user_id: UUID, keep_id: UUID, merge_ids: list[UUID]
) -> EntityMergeResponse | None:
    """手动合并：把 merge_ids 并入 keep_id。

    迁移 surface_map、累加 aliases 与 mention_count、删除被并实体、
    解决相关 pending 建议。被并实体的类型若 keep 为 unknown 则补全。
    """
    merge_ids = [m for m in merge_ids if m != keep_id]
    if not merge_ids:
        return None

    engine = db.get_engine()
    ce = canonical_entities
    with engine.begin() as conn:
        keep = conn.execute(
            select(ce).where(ce.c.id == keep_id).where(ce.c.user_id == user_id)
        ).first()
        if keep is None:
            return None

        merged_rows = conn.execute(
            select(ce).where(ce.c.id.in_(merge_ids)).where(ce.c.user_id == user_id)
        ).all()
        if not merged_rows:
            return None
        valid_ids = [r.id for r in merged_rows]

        # 1. surface_map 指向 keep
        conn.execute(
            update(entity_surface_map)
            .where(entity_surface_map.c.user_id == user_id)
            .where(entity_surface_map.c.canonical_id.in_(valid_ids))
            .values(canonical_id=keep_id)
        )

        # 2. 累加别名 / 计数 / 补类型
        aliases = list(keep.aliases or [])
        added_count = 0
        keep_type = keep.entity_type
        for r in merged_rows:
            for a in (r.aliases or []):
                if a not in aliases:
                    aliases.append(a)
            added_count += r.mention_count
            if keep_type == "unknown" and r.entity_type != "unknown":
                keep_type = r.entity_type

        conn.execute(
            update(ce).where(ce.c.id == keep_id).values(
                aliases=aliases,
                entity_type=keep_type,
                mention_count=keep.mention_count + added_count,
                updated_at=func.now(),
            )
        )

        # 3. 关闭涉及这些实体的 pending 建议（必须在删除前，否则 FK CASCADE
        #    会先删掉涉及 valid_ids 的建议行，accepted 标记将失效）
        conn.execute(
            update(entity_merge_suggestions)
            .where(entity_merge_suggestions.c.user_id == user_id)
            .where(entity_merge_suggestions.c.status == "pending")
            .where(or_(
                entity_merge_suggestions.c.left_id.in_(valid_ids + [keep_id]),
                entity_merge_suggestions.c.right_id.in_(valid_ids + [keep_id]),
            ))
            .values(status="accepted")
        )

        # 4. 删除被并实体（surface_map 已迁移到 keep，不会误删记忆映射）
        conn.execute(ce.delete().where(ce.c.id.in_(valid_ids)))

        keep_after = conn.execute(select(ce).where(ce.c.id == keep_id)).first()

    return EntityMergeResponse(
        merged=_row_to_entity(keep_after), removed_ids=valid_ids
    )
