"""记忆模块的请求 / 响应模型。

任务 1.3.3 中文档定义的 MemoryCreate / MemoryResponse。
对齐设计文档 §1.1：memory_id / user_id / session_id / turn_id /
user_query / ai_response / summary / entities / topics / importance_score。

任务 3.2.1：新增 MemoryUpdate / MemoryListQuery / MemoryListResponse。
"""
from __future__ import annotations

from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, Field, field_validator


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


class MemoryUpdate(BaseModel):
    """记忆更新请求（任务 3.2.1）。

    仅允许修改 importance_score / is_pinned，禁止修改历史内容。
    """
    importance_score: float | None = None
    is_pinned: bool | None = None

    @field_validator("importance_score")
    @classmethod
    def validate_importance(cls, v: float | None) -> float | None:
        if v is not None and not (0 <= v <= 1):
            raise ValueError("importance_score must be in [0, 1]")
        return v


class MemoryListQuery(BaseModel):
    """记忆列表查询参数（任务 3.2.1 + 3.2.2）。"""
    session_id: UUID | None = None
    start_date: datetime | None = None
    end_date: datetime | None = None
    min_importance: float | None = None
    keyword: str | None = None
    is_archived: bool | None = Field(default=None, description="None=默认过滤已归档, True=仅已归档, False=未归档")
    limit: int = Field(default=20, ge=1, le=100)
    offset: int = Field(default=0, ge=0)


class MemoryListResponse(BaseModel):
    """记忆列表响应（任务 3.2.1）。"""
    total: int
    items: list[MemoryResponse]
