"""记忆模块的请求 / 响应模型。

任务 1.3.3 中文档定义的 MemoryCreate / MemoryResponse。
对齐设计文档 §1.1：memory_id / user_id / session_id / turn_id /
user_query / ai_response / summary / entities / topics / importance_score。
"""
from __future__ import annotations

from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, Field


class MemoryCreate(BaseModel):
    user_id: UUID
    session_id: UUID
    user_query: str = Field(..., min_length=1)
    ai_response: str = Field(..., min_length=1)


class MemoryResponse(BaseModel):
    memory_id: UUID
    user_id: UUID
    session_id: UUID
    turn_id: int
    user_query: str
    ai_response: str
    summary: str | None = None
    entities: list[str] = Field(default_factory=list)
    topics: list[str] = Field(default_factory=list)
    importance_score: float = 0.5
    created_at: datetime
