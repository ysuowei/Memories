"""实体消歧归一：surface 字符串 → canonical 规范实体。

设计要点（见知识图谱深化方案 A）：
- norm_key：保守归一（去空白、全角转半角、英文小写、去装饰标点），
  绝不做“北京市→北京”这类截断，避免在线写入误并。激进合并交给
  离线相似度建议（suggestions）+ 人工确认。
- upsert 流程：surface_map 命中 → 直接返回；norm_key 命中 → 追加别名；
  否则新建 canonical。每次累加 mention_count。
"""
from __future__ import annotations

import logging
import re
import unicodedata
import uuid
from uuid import UUID

from sqlalchemy import func, select, update
from sqlalchemy.dialects.postgresql import insert as pg_insert

from app.modules.memory.models import canonical_entities, entity_surface_map
from app.shared import db

logger = logging.getLogger(__name__)

# 装饰性标点：仅剥离首尾的“包裹/标点”类字符。刻意排除 + # . - _ 等
# 技术术语常用字符，避免把 “C++”→“c”、“.NET”→“net”、“Vue-3” 破坏掉。
_EDGE_PUNCT = "\"'`,;:!?()[]{}<>，。、；：！？「」『』（）【】《》“”‘’ \t　"


def norm_key(surface: str) -> str:
    """产出保守归一化匹配键。

    步骤：NFKC 规范化（全角→半角、兼容字符合并）→ 折叠内部空白 →
    英文小写 → 去首尾装饰标点。返回空串表示该 surface 无效。
    """
    if not surface:
        return ""
    text = unicodedata.normalize("NFKC", surface)
    text = re.sub(r"\s+", " ", text).strip()
    text = text.lower()
    text = text.strip(_EDGE_PUNCT).strip()
    return text


def upsert_canonical(
    user_id: UUID,
    surface: str,
    *,
    entity_type: str = "unknown",
    increment: bool = True,
) -> UUID | None:
    """将一个 surface 归一到 canonical 实体，返回 canonical_id。

    Args:
        user_id: 用户隔离
        surface: 原始字符串（memories 的 entity/topic）
        entity_type: 实体类型；新建时写入，已存在且原为 unknown 时补全
        increment: 是否累加 mention_count（批量灌入存量时按出现次数累加）

    Returns:
        canonical_id；surface 归一后为空则返回 None
    """
    key = norm_key(surface)
    if not key:
        return None

    engine = db.get_engine()
    with engine.begin() as conn:
        # 1. surface_map 命中 → 直接返回（最快路径）
        mapped = conn.execute(
            select(entity_surface_map.c.canonical_id)
            .where(entity_surface_map.c.user_id == user_id)
            .where(entity_surface_map.c.surface == surface)
        ).first()

        if mapped is not None:
            canonical_id = mapped[0]
            if increment:
                conn.execute(
                    update(canonical_entities)
                    .where(canonical_entities.c.id == canonical_id)
                    .values(
                        mention_count=canonical_entities.c.mention_count + 1,
                        updated_at=func.now(),
                    )
                )
            return canonical_id

        # 2. norm_key 命中 → 追加别名 + 建立 map
        existing = conn.execute(
            select(canonical_entities.c.id, canonical_entities.c.aliases,
                   canonical_entities.c.entity_type)
            .where(canonical_entities.c.user_id == user_id)
            .where(canonical_entities.c.norm_key == key)
        ).first()

        if existing is not None:
            canonical_id = existing[0]
            aliases = list(existing[1] or [])
            new_aliases = aliases if surface in aliases else aliases + [surface]
            # 原类型为 unknown 且本次有明确类型 → 补全
            new_type = entity_type if existing[2] == "unknown" and entity_type != "unknown" else existing[2]
            conn.execute(
                update(canonical_entities)
                .where(canonical_entities.c.id == canonical_id)
                .values(
                    aliases=new_aliases,
                    entity_type=new_type,
                    mention_count=canonical_entities.c.mention_count + (1 if increment else 0),
                    updated_at=func.now(),
                )
            )
            _ensure_surface_map(conn, user_id, surface, canonical_id)
            return canonical_id

        # 3. 全新实体
        canonical_id = uuid.uuid4()
        conn.execute(
            canonical_entities.insert().values(
                id=canonical_id,
                user_id=user_id,
                canonical_name=surface,
                norm_key=key,
                entity_type=entity_type,
                aliases=[surface],
                mention_count=1 if increment else 0,
            )
        )
        _ensure_surface_map(conn, user_id, surface, canonical_id)
        return canonical_id


def _ensure_surface_map(conn, user_id: UUID, surface: str, canonical_id: UUID) -> None:
    """写入 surface → canonical 映射（幂等，冲突时忽略）。"""
    stmt = pg_insert(entity_surface_map).values(
        user_id=user_id, surface=surface, canonical_id=canonical_id
    ).on_conflict_do_nothing(index_elements=["user_id", "surface"])
    conn.execute(stmt)
