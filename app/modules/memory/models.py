"""memory 模块的 SQLAlchemy Core 表定义。"""
from __future__ import annotations

from sqlalchemy import (
    Boolean,
    Column,
    DateTime,
    ForeignKey,
    Integer,
    Float,
    Text,
    Table,
    func,
)
from sqlalchemy.dialects.postgresql import ARRAY, UUID

from app.shared.db import metadata


memories = Table(
    "memories",
    metadata,
    Column("id", UUID(as_uuid=True), primary_key=True),
    Column("user_id", UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
    Column("session_id", UUID(as_uuid=True), ForeignKey("sessions.id", ondelete="CASCADE"), nullable=False),
    Column("turn_id", Integer, nullable=False),
    Column("user_query", Text, nullable=False),
    Column("ai_response", Text, nullable=False),
    Column("summary", Text),
    Column("entities", ARRAY(Text), nullable=False, server_default="{}"),
    Column("topics", ARRAY(Text), nullable=False, server_default="{}"),
    Column("importance_score", Float, nullable=False, server_default="0.5"),
    Column("is_archived", Boolean, nullable=False, server_default="false"),
    Column("is_pinned", Boolean, nullable=False, server_default="false"),
    Column("created_at", DateTime, nullable=False, server_default=func.now()),
)


# ── 知识图谱：规范实体层（迁移 0010）──────────────────────────

canonical_entities = Table(
    "canonical_entities",
    metadata,
    Column("id", UUID(as_uuid=True), primary_key=True),
    Column("user_id", UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
    Column("canonical_name", Text, nullable=False),
    Column("norm_key", Text, nullable=False),
    Column("entity_type", Text, nullable=False, server_default="unknown"),
    Column("aliases", ARRAY(Text), nullable=False, server_default="{}"),
    Column("mention_count", Integer, nullable=False, server_default="0"),
    Column("created_at", DateTime, nullable=False, server_default=func.now()),
    Column("updated_at", DateTime, nullable=False, server_default=func.now()),
)


entity_surface_map = Table(
    "entity_surface_map",
    metadata,
    Column("user_id", UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), primary_key=True),
    Column("surface", Text, primary_key=True),
    Column("canonical_id", UUID(as_uuid=True), ForeignKey("canonical_entities.id", ondelete="CASCADE"), nullable=False),
)


entity_merge_suggestions = Table(
    "entity_merge_suggestions",
    metadata,
    Column("id", UUID(as_uuid=True), primary_key=True),
    Column("user_id", UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
    Column("left_id", UUID(as_uuid=True), ForeignKey("canonical_entities.id", ondelete="CASCADE"), nullable=False),
    Column("right_id", UUID(as_uuid=True), ForeignKey("canonical_entities.id", ondelete="CASCADE"), nullable=False),
    Column("reason", Text, nullable=False, server_default="similarity"),
    Column("score", Float, nullable=False, server_default="0"),
    Column("status", Text, nullable=False, server_default="pending"),
    Column("created_at", DateTime, nullable=False, server_default=func.now()),
)
