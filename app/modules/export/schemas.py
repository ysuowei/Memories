"""导出模块的请求/响应模型。

支持三种数据源（ids / filters / query）和三种格式（markdown / json / custom）。
"""
from __future__ import annotations

from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, Field, model_validator


ExportFormat = Literal["markdown", "json", "custom"]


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


class MarkdownOptions(BaseModel):
    """Markdown 文本格式的精简/排版选项。

    默认走"轻量元信息"风格：单行行内元信息 + 引用块问答，去掉笨重的
    YAML 代码块。需要可反向解析回灌时，把 use_yaml_frontmatter 打开即可
    恢复成旧版 front matter 结构。
    """
    # 文档头信息表（导出时间/用户/范围/条数等）
    include_doc_header: bool = True
    # 每条记忆是否输出 YAML 代码块（True=旧版可回灌；False=单行行内元信息）
    use_yaml_frontmatter: bool = False
    # 单行元信息中包含的字段（仅在 use_yaml_frontmatter=False 时生效）
    show_created_at: bool = True
    show_importance: bool = True
    show_entities: bool = True
    show_topics: bool = True
    show_summary: bool = True
    # 问答正文是否用引用块（>）呈现
    quote_qa: bool = True
    # 记忆条目标题级别（## ~ ######）
    heading_level: int = Field(default=3, ge=2, le=6)


class CustomTemplate(BaseModel):
    """自定义文本格式（占位符模板）。

    支持的占位符（{name} 形式，缺失值渲染为空串）：
      {index} {memory_id} {session_id} {turn_id} {turn}
      {query} {response} {summary}
      {entities} {topics} {importance} {created_at} {created_date}
    list_separator 控制 {entities}/{topics} 的连接符。
    header/footer 在整篇前后各渲染一次，item 对每条记忆渲染一次。
    """
    item: str = Field(..., min_length=1, max_length=8000)
    header: str = Field(default="", max_length=4000)
    footer: str = Field(default="", max_length=4000)
    separator: str = Field(default="\n", max_length=200)
    list_separator: str = Field(default=", ", max_length=50)
    date_format: str = Field(default="%Y-%m-%d %H:%M", max_length=100)
    file_extension: str = Field(default="txt", max_length=10)


class ExportRequest(BaseModel):
    source: ExportSource
    format: ExportFormat = "markdown"
    include_graph: bool = True
    max_records: int = Field(default=2000, ge=1, le=5000)
    # 仅 format=markdown 时生效，None 用默认精简风格
    markdown_options: MarkdownOptions | None = None
    # format=custom 时必填
    custom_template: CustomTemplate | None = None

    @model_validator(mode="after")
    def _require_template_for_custom(self) -> "ExportRequest":
        if self.format == "custom" and self.custom_template is None:
            raise ValueError("format=custom 时必须提供 custom_template")
        return self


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
