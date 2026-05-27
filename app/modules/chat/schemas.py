"""对话模块的请求 / 响应模型。

任务 1.3.3 中文档定义的 ChatRequest / ChatResponse。
"""
from __future__ import annotations

from uuid import UUID

from pydantic import BaseModel, Field


class ChatRequest(BaseModel):
    user_id: UUID
    session_id: UUID | None = None
    message: str = Field(..., min_length=1)


class ChatResponse(BaseModel):
    session_id: UUID
    reply: str
    retrieved_memory_ids: list[UUID] = Field(default_factory=list)
