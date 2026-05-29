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
