"""session 模块的请求 / 响应 schema。"""
from __future__ import annotations

from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


class SessionCreate(BaseModel):
    user_id: UUID | None = None
    title: str | None = Field(default=None, max_length=100)


class SessionResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True, populate_by_name=True)

    session_id: UUID = Field(alias="id", serialization_alias="session_id")
    user_id: UUID
    title: str | None
    created_at: datetime
    updated_at: datetime


class SessionListItem(BaseModel):
    model_config = ConfigDict(from_attributes=True, populate_by_name=True)

    session_id: UUID = Field(alias="id", serialization_alias="session_id")
    title: str | None
    updated_at: datetime


class SessionTurnItem(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    memory_id: UUID
    turn_id: int
    user_query: str
    ai_response: str
    created_at: datetime


class SessionDetail(SessionResponse):
    turns: list[SessionTurnItem] = Field(default_factory=list)
