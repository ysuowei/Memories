"""导出模块的请求/响应模型。

支持三种数据源（ids / filters / query）和两种格式（markdown / json）。
"""
from __future__ import annotations

from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, Field, model_validator


ExportFormat = Literal["markdown", "json"]


class ExportFilters(BaseModel):
    session_id: UUID | None = None
    start_date: datetime | None = None
    end_date: datetime | None = None
    min_importance: float | None = Field(default=None, ge=0, le=1)
    keyword: str | None = None
    is_archived: bool | None = None


class ExportQuery(BaseModel):
    text: str = Field(..., min_length=1)
    top_k: int = Field(default=20, ge=1, le=100)


class ExportSource(BaseModel):
    """三选一：按 ids / filters / query 之一确定要导出的记忆集合。"""
    ids: list[UUID] | None = Field(default=None, max_length=2000)
    filters: ExportFilters | None = None
    query: ExportQuery | None = None

    @model_validator(mode="after")
    def _exactly_one(self) -> "ExportSource":
        provided = [
            self.ids is not None and len(self.ids) > 0,
            self.filters is not None,
            self.query is not None,
        ]
        if sum(provided) != 1:
            raise ValueError("source must specify exactly one of: ids / filters / query")
        return self


class ExportRequest(BaseModel):
    source: ExportSource
    format: ExportFormat = "markdown"
    include_graph: bool = True
    max_records: int = Field(default=2000, ge=1, le=5000)


class ExportMeta(BaseModel):
    """导出文件头部元信息。"""
    schema_version: str = "memory-export-v1"
    exported_at: datetime
    username: str
    user_id: UUID
    source_kind: Literal["ids", "filters", "query"]
    source_desc: str
    record_count: int
    include_graph: bool
