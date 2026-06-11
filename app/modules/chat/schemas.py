"""对话模块的请求 / 响应模型。

任务 1.3.3：基础 ChatRequest / ChatResponse
任务 2.3.4：扩展 stream（请求） / memory_id / turn_id（响应）字段
任务 3.3.2：移除 ChatRequest.user_id，改为从 JWT token 提取
"""
from __future__ import annotations

from uuid import UUID

from pydantic import BaseModel, Field


class ChatRequest(BaseModel):
    session_id: UUID | None = None
    message: str = Field(..., min_length=1)
    # None 表示走 .env LLM_STREAM_ENABLED 默认；显式 True/False 时由请求体覆盖
    stream: bool | None = None
    # None 表示用 DB 中 LLM 激活配置的默认模型；前端切换模型时携带，
    # 必须在 DB 中 enabled=true 的 LLM 配置内（白名单），否则忽略并回退默认
    model: str | None = None


class ChatResponse(BaseModel):
    session_id: UUID
    reply: str
    retrieved_memory_ids: list[UUID] = Field(default_factory=list)
    memory_id: UUID
    turn_id: int
