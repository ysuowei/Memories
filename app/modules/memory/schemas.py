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
    is_archived: bool = False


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


# ── 语义搜索 ──────────────────────────────────────────────

class SemanticSearchRequest(BaseModel):
    query: str = Field(..., min_length=1)
    top_k: int = Field(default=10, ge=1, le=50)
    session_id: UUID | None = None


class SemanticSearchItem(BaseModel):
    memory: MemoryResponse
    relevance_score: float


class SemanticSearchResponse(BaseModel):
    items: list[SemanticSearchItem]


# ── 批量操作 ──────────────────────────────────────────────

class BatchOperationRequest(BaseModel):
    memory_ids: list[UUID] = Field(..., min_length=1, max_length=100)


class BatchOperationResponse(BaseModel):
    success_count: int
    failed_ids: list[UUID] = Field(default_factory=list)


# ── 记忆合并 ──────────────────────────────────────────────

class MemoryMergeRequest(BaseModel):
    memory_ids: list[UUID] = Field(..., min_length=2, max_length=20)
    archive_originals: bool = True


class MemoryMergeResponse(BaseModel):
    merged_memory: MemoryResponse
    archived_ids: list[UUID] = Field(default_factory=list)


# ── 清理配置 ──────────────────────────────────────────────

class CleanupConfigUpdate(BaseModel):
    auto_archive_enabled: bool | None = None
    importance_threshold: float | None = Field(default=None, ge=0, le=1)
    age_days: int | None = Field(default=None, ge=1, le=3650)


class CleanupConfigResponse(BaseModel):
    auto_archive_enabled: bool = False
    importance_threshold: float = 0.3
    age_days: int = 365


# ── Markdown 导入 ──────────────────────────────────────────────

class MarkdownImportRequest(BaseModel):
    """Markdown 文档导入请求。"""
    content: str = Field(..., min_length=1, description="Markdown 文档内容")
    source_name: str = Field(..., min_length=1, description="文档名称，用于标识来源")
    auto_split: bool = Field(default=True, description="是否按标题自动分割为多条记忆")


class MarkdownImportResponse(BaseModel):
    """Markdown 导入响应。"""
    imported_count: int
    memories: list[MemoryResponse]


# ── 知识图谱 ──────────────────────────────────────────────

class GraphNode(BaseModel):
    id: str                              # 归一后为 canonical_id；未归一时为 surface 字符串
    type: str                            # "entity" | "topic"（兼容旧前端着色）
    label: str
    weight: int
    entity_type: str = "unknown"         # person/place/org/product/term/topic/unknown
    aliases: list[str] = Field(default_factory=list)


class GraphEdge(BaseModel):
    source: str
    target: str
    weight: int


class KnowledgeGraphResponse(BaseModel):
    nodes: list[GraphNode]
    edges: list[GraphEdge]


# ── 规范实体（消歧归一）──────────────────────────────────────

class EntityResponse(BaseModel):
    id: UUID
    canonical_name: str
    entity_type: str
    aliases: list[str] = Field(default_factory=list)
    mention_count: int


class EntityListResponse(BaseModel):
    total: int
    items: list[EntityResponse]


class NormalizeResponse(BaseModel):
    """存量灌入结果。"""
    scanned: int            # 扫描的 surface 总数（去重前）
    canonical_count: int    # 灌入后用户的 canonical 实体总数
    suggestions: int        # 本次新产出的合并建议数


class MergeSuggestionItem(BaseModel):
    id: UUID
    left: EntityResponse
    right: EntityResponse
    reason: str             # substring | similarity
    score: float


class MergeSuggestionListResponse(BaseModel):
    items: list[MergeSuggestionItem]


class EntityMergeRequest(BaseModel):
    keep_id: UUID                                   # 保留的规范实体
    merge_ids: list[UUID] = Field(..., min_length=1, max_length=20)  # 被并入并删除的实体


class EntityMergeResponse(BaseModel):
    merged: EntityResponse
    removed_ids: list[UUID] = Field(default_factory=list)
