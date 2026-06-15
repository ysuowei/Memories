"""记忆管理 HTTP 路由。

接口：
  GET    /memories              # 列表（分页 + 过滤）
  POST   /memories/search       # 语义搜索
  POST   /memories/batch-delete # 批量删除
  POST   /memories/batch-archive# 批量归档
  POST   /memories/merge        # 记忆合并
  POST   /memories/backfill-entities # 回填实体/主题
  GET    /memories/cleanup-config    # 获取清理配置
  PUT    /memories/cleanup-config    # 更新清理配置
  GET    /memories/graph        # 知识图谱数据
  GET    /memories/{id}         # 详情
  PUT    /memories/{id}         # 更新（仅 importance_score / is_pinned）
  DELETE /memories/{id}         # 删除（PG + Milvus + Redis）

导出能力由 app.modules.export.router 提供（POST /memories/export）。
"""
from __future__ import annotations

from datetime import datetime
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query

from app.modules.auth.dependencies import get_current_user
from app.modules.memory import entity_service, service
from app.modules.memory.schemas import (
    BatchOperationRequest,
    BatchOperationResponse,
    CleanupConfigResponse,
    CleanupConfigUpdate,
    EntityListResponse,
    EntityMergeRequest,
    EntityMergeResponse,
    KnowledgeGraphResponse,
    MarkdownImportRequest,
    MarkdownImportResponse,
    MemoryListQuery,
    MemoryListResponse,
    MemoryMergeRequest,
    MemoryMergeResponse,
    MemoryResponse,
    MemoryUpdate,
    MergeSuggestionListResponse,
    NormalizeResponse,
    SemanticSearchRequest,
    SemanticSearchResponse,
)

router = APIRouter()


@router.get("", response_model=MemoryListResponse)
def list_memories(
    current_user: dict = Depends(get_current_user),
    session_id: UUID | None = Query(None),
    start_date: datetime | None = Query(None),
    end_date: datetime | None = Query(None),
    min_importance: float | None = Query(None, ge=0, le=1),
    keyword: str | None = Query(None),
    is_archived: bool | None = Query(None, description="None=默认过滤已归档, True=仅已归档, False=未归档"),
    limit: int = Query(20, ge=1, le=100),
    offset: int = Query(0, ge=0),
) -> MemoryListResponse:
    """查询记忆列表。"""
    user_id = current_user["user_id"]
    query = MemoryListQuery(
        session_id=session_id,
        start_date=start_date,
        end_date=end_date,
        min_importance=min_importance,
        keyword=keyword,
        is_archived=is_archived,
        limit=limit,
        offset=offset,
    )
    return service.list_memories(user_id, query)


# ── 固定路径端点（必须在 /{memory_id} 之前） ──────────────


@router.post("/search", response_model=SemanticSearchResponse)
def semantic_search(
    req: SemanticSearchRequest,
    current_user: dict = Depends(get_current_user),
) -> SemanticSearchResponse:
    """语义搜索记忆。"""
    user_id = current_user["user_id"]
    return service.semantic_search(user_id, req)


@router.post("/batch-delete", response_model=BatchOperationResponse)
def batch_delete(
    req: BatchOperationRequest,
    current_user: dict = Depends(get_current_user),
) -> BatchOperationResponse:
    """批量删除记忆。"""
    user_id = current_user["user_id"]
    return service.batch_delete_memories(user_id, req.memory_ids)


@router.post("/batch-archive", response_model=BatchOperationResponse)
def batch_archive(
    req: BatchOperationRequest,
    current_user: dict = Depends(get_current_user),
) -> BatchOperationResponse:
    """批量归档记忆。"""
    user_id = current_user["user_id"]
    return service.batch_archive_memories(user_id, req.memory_ids)


@router.post("/batch-unarchive", response_model=BatchOperationResponse)
def batch_unarchive(
    req: BatchOperationRequest,
    current_user: dict = Depends(get_current_user),
) -> BatchOperationResponse:
    """批量取消归档记忆。"""
    user_id = current_user["user_id"]
    return service.batch_unarchive_memories(user_id, req.memory_ids)


@router.post("/merge", response_model=MemoryMergeResponse)
def merge_memories(
    req: MemoryMergeRequest,
    current_user: dict = Depends(get_current_user),
) -> MemoryMergeResponse:
    """合并多条记忆为一条。"""
    user_id = current_user["user_id"]
    return service.merge_memories(user_id, req)


@router.post("/backfill-entities")
def backfill_entities(
    current_user: dict = Depends(get_current_user),
    limit: int = Query(50, ge=1, le=200),
) -> dict:
    """回填已有记忆的实体/主题。"""
    user_id = current_user["user_id"]
    return service.backfill_entities(user_id, limit=limit)


@router.post("/import-markdown", response_model=MarkdownImportResponse)
def import_markdown(
    req: MarkdownImportRequest,
    current_user: dict = Depends(get_current_user),
) -> MarkdownImportResponse:
    """导入 Markdown 文档为记忆（自动归档）。"""
    user_id = current_user["user_id"]
    return service.import_markdown(user_id, req)


@router.get("/cleanup-config", response_model=CleanupConfigResponse)
def get_cleanup_config(
    current_user: dict = Depends(get_current_user),
) -> CleanupConfigResponse:
    """获取用户清理配置。"""
    user_id = current_user["user_id"]
    return service.get_cleanup_config(user_id)


@router.put("/cleanup-config", response_model=CleanupConfigResponse)
def update_cleanup_config(
    req: CleanupConfigUpdate,
    current_user: dict = Depends(get_current_user),
) -> CleanupConfigResponse:
    """更新用户清理配置。"""
    user_id = current_user["user_id"]
    return service.update_cleanup_config(user_id, req)


@router.get("/graph", response_model=KnowledgeGraphResponse)
def get_knowledge_graph(
    current_user: dict = Depends(get_current_user),
    limit: int = Query(200, ge=1, le=500),
    min_importance: float = Query(0.3, ge=0, le=1),
    normalize: bool = Query(True, description="按 canonical 实体聚合（消歧归一）"),
) -> KnowledgeGraphResponse:
    """获取知识图谱数据。"""
    user_id = current_user["user_id"]
    return service.build_knowledge_graph(
        user_id, limit=limit, min_importance=min_importance, normalize=normalize
    )


# ── 规范实体（消歧归一） ──────────────────────────────────


@router.post("/entities/normalize", response_model=NormalizeResponse)
def normalize_entities(
    current_user: dict = Depends(get_current_user),
    limit: int = Query(500, ge=1, le=2000),
) -> NormalizeResponse:
    """存量灌入：扫描记忆 entities 归一到 canonical，并产出合并建议。"""
    user_id = current_user["user_id"]
    return entity_service.normalize_existing(user_id, limit=limit)


@router.get("/entities/suggestions", response_model=MergeSuggestionListResponse)
def list_merge_suggestions(
    current_user: dict = Depends(get_current_user),
) -> MergeSuggestionListResponse:
    """列出待确认的实体合并建议。"""
    user_id = current_user["user_id"]
    return entity_service.list_merge_suggestions(user_id)


@router.post("/entities/suggestions/{suggestion_id}/reject")
def reject_merge_suggestion(
    suggestion_id: UUID,
    current_user: dict = Depends(get_current_user),
) -> dict:
    """忽略一条合并建议。"""
    user_id = current_user["user_id"]
    ok = entity_service.reject_suggestion(user_id, suggestion_id)
    if not ok:
        raise HTTPException(status_code=404, detail="Suggestion not found")
    return {"message": "rejected"}


@router.post("/entities/merge", response_model=EntityMergeResponse)
def merge_entities(
    req: EntityMergeRequest,
    current_user: dict = Depends(get_current_user),
) -> EntityMergeResponse:
    """手动合并规范实体（merge_ids 并入 keep_id）。"""
    user_id = current_user["user_id"]
    result = entity_service.merge_entities(user_id, req.keep_id, req.merge_ids)
    if result is None:
        raise HTTPException(status_code=404, detail="Entity not found or nothing to merge")
    return result


@router.get("/entities", response_model=EntityListResponse)
def list_entities(
    current_user: dict = Depends(get_current_user),
    keyword: str | None = Query(None),
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0),
) -> EntityListResponse:
    """规范实体列表（按提及次数降序）。"""
    user_id = current_user["user_id"]
    return entity_service.list_entities(user_id, keyword=keyword, limit=limit, offset=offset)


@router.get("/by-entity", response_model=MemoryListResponse)
def memories_by_entity(
    entity_id: UUID = Query(..., description="canonical 实体 id"),
    current_user: dict = Depends(get_current_user),
    limit: int = Query(50, ge=1, le=100),
    offset: int = Query(0, ge=0),
) -> MemoryListResponse:
    """精确查询：包含该规范实体任一 surface 的记忆（含已归档）。"""
    user_id = current_user["user_id"]
    total, memory_ids = entity_service.find_memory_ids_by_entity(
        user_id, entity_id, limit=limit, offset=offset
    )
    if not memory_ids:
        return MemoryListResponse(total=total, items=[])
    items = [service.get_memory(mid, user_id) for mid in memory_ids]
    return MemoryListResponse(total=total, items=[m for m in items if m is not None])


# ── 动态路径端点 ──────────────────────────────────────────


@router.get("/{memory_id}", response_model=MemoryResponse)
def get_memory(
    memory_id: UUID,
    current_user: dict = Depends(get_current_user),
) -> MemoryResponse:
    """查询记忆详情。"""
    user_id = current_user["user_id"]
    memory = service.get_memory(memory_id, user_id)
    if memory is None:
        raise HTTPException(status_code=404, detail="Memory not found")
    return memory


@router.put("/{memory_id}", response_model=MemoryResponse)
def update_memory(
    memory_id: UUID,
    update_data: MemoryUpdate,
    current_user: dict = Depends(get_current_user),
) -> MemoryResponse:
    """更新记忆。"""
    user_id = current_user["user_id"]
    memory = service.update_memory(memory_id, user_id, update_data)
    if memory is None:
        raise HTTPException(status_code=404, detail="Memory not found")
    return memory


@router.delete("/{memory_id}")
def delete_memory(
    memory_id: UUID,
    current_user: dict = Depends(get_current_user),
) -> dict:
    """删除记忆。"""
    user_id = current_user["user_id"]
    deleted = service.delete_memory(memory_id, user_id)
    if not deleted:
        raise HTTPException(status_code=404, detail="Memory not found")
    return {"message": "deleted"}
