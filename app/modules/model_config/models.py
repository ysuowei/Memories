"""model_configs 表定义（SQLAlchemy Core）。"""
from __future__ import annotations

from sqlalchemy import (
    Boolean,
    Column,
    DateTime,
    Text,
    Table,
    func,
)
from sqlalchemy.dialects.postgresql import UUID

from app.shared.db import metadata


model_configs = Table(
    "model_configs",
    metadata,
    Column("id", UUID(as_uuid=True), primary_key=True),
    Column("provider_type", Text, nullable=False),
    Column("api_type", Text, nullable=False, server_default="openai"),
    Column("name", Text, nullable=False),
    Column("base_url", Text, nullable=False),
    Column("api_key_encrypted", Text, nullable=False),
    Column("model_name", Text, nullable=False),
    Column("is_active", Boolean, nullable=False, server_default="false"),
    Column("enabled", Boolean, nullable=False, server_default="true"),
    Column("remark", Text),
    Column("created_at", DateTime, nullable=False, server_default=func.now()),
    Column("updated_at", DateTime, nullable=False, server_default=func.now()),
)
