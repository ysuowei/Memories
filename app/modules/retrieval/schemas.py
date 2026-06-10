"""retrieval 模块的请求 / 响应模型。

任务 2.2.3：检索域为纯业务能力，无独立 HTTP 路由（CLAUDE.md §五·3）。
schemas 仅供其他模块（chat 等）通过 service 入口调用时使用。
"""
from __future__ import annotations

from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, Field


class RetrieveQuery(BaseModel):
    user_id: UUID
    session_id: UUID | None = None      # None 表示跨会话检索
    query: str = Field(..., min_length=1)
    top_k: int = Field(5, ge=1, le=50)
    coarse_top_n: int = Field(50, ge=1, le=500)


class RetrievedMemory(BaseModel):
    memory_id: UUID
    user_query: str
    ai_response: str
    summary: str | None = None
    importance_score: float
    relevance_score: float       # 来自重排的 0~1 分数
    final_score: float           # relevance_score × decayed_importance
    created_at: datetime
    is_archived: bool = False    # 是否已归档
