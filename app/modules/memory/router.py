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
  GET    /memories/export       # 导出（JSON / CSV）
  GET    /memories/{id}         # 详情
  PUT    /memories/{id}         # 更新（仅 importance_score / is_pinned）
  DELETE /memories/{id}         # 删除（PG + Milvus + Redis）
"""
from __future__ import annotations

import csv
import io
from datetime import datetime
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import StreamingResponse

from app.modules.auth.dependencies import get_current_user
from app.modules.memory import service
from app.modules.memory.schemas import (
    BatchOperationRequest,
    BatchOperationResponse,
    CleanupConfigResponse,
    CleanupConfigUpdate,
    KnowledgeGraphResponse,
    MemoryListQuery,
    MemoryListResponse,
    MemoryMergeRequest,
    MemoryMergeResponse,
    MemoryResponse,
    MemoryUpdate,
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
) -> KnowledgeGraphResponse:
    """获取知识图谱数据。"""
    user_id = current_user["user_id"]
    return service.build_knowledge_graph(user_id, limit=limit, min_importance=min_importance)


@router.get("/export")
def export_memories(
    current_user: dict = Depends(get_current_user),
    format: str = Query("json", regex="^(json|csv)$"),
    session_id: UUID | None = Query(None),
    start_date: datetime | None = Query(None),
    end_date: datetime | None = Query(None),
    min_importance: float | None = Query(None, ge=0, le=1),
) -> StreamingResponse:
    """导出记忆。"""
    user_id = current_user["user_id"]
    query = MemoryListQuery(
        session_id=session_id,
        start_date=start_date,
        end_date=end_date,
        min_importance=min_importance,
        keyword=None,
        limit=100000,
        offset=0,
    )
    result = service.list_memories(user_id, query)
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    filename = f"memories_{timestamp}.{format}"

    if format == "json":
        import json
        content = json.dumps(
            [item.model_dump(mode="json") for item in result.items],
            ensure_ascii=False,
            indent=2,
        )
        return StreamingResponse(
            io.StringIO(content),
            media_type="application/json",
            headers={"Content-Disposition": f'attachment; filename="{filename}"'},
        )
    else:
        output = io.StringIO()
        if result.items:
            fieldnames = [
                "memory_id", "session_id", "turn_id", "user_query",
                "ai_response", "summary", "importance_score", "created_at",
            ]
            writer = csv.DictWriter(output, fieldnames=fieldnames)
            writer.writeheader()
            for item in result.items:
                writer.writerow({
                    "memory_id": str(item.memory_id),
                    "session_id": str(item.session_id),
                    "turn_id": item.turn_id,
                    "user_query": item.user_query,
                    "ai_response": item.ai_response,
                    "summary": item.summary or "",
                    "importance_score": item.importance_score,
                    "created_at": item.created_at.isoformat(),
                })
        output.seek(0)
        return StreamingResponse(
            output,
            media_type="text/csv",
            headers={"Content-Disposition": f'attachment; filename="{filename}"'},
        )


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
