"""记忆管理 HTTP 路由（任务 3.2.1 + 3.2.2 + 3.2.3）。

接口：
  GET    /memories              # 列表（分页 + 过滤）
  GET    /memories/{id}         # 详情
  PUT    /memories/{id}         # 更新（仅 importance_score / is_pinned）
  DELETE /memories/{id}         # 删除（PG + Milvus + Redis）
  GET    /memories/export       # 导出（JSON / CSV）

任务 3.3.2：改为从 JWT token 提取 user_id，移除 X-User-ID Header。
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
    MemoryListQuery,
    MemoryListResponse,
    MemoryResponse,
    MemoryUpdate,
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
    """查询记忆列表（任务 3.3.2：从 JWT token 提取 user_id）。"""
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


@router.get("/{memory_id}", response_model=MemoryResponse)
def get_memory(
    memory_id: UUID,
    current_user: dict = Depends(get_current_user),
) -> MemoryResponse:
    """查询记忆详情（任务 3.3.2：从 JWT token 提取 user_id）。"""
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
    """更新记忆（任务 3.3.2：从 JWT token 提取 user_id）。"""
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
    """删除记忆（任务 3.3.2：从 JWT token 提取 user_id）。"""
    user_id = current_user["user_id"]
    deleted = service.delete_memory(memory_id, user_id)
    if not deleted:
        raise HTTPException(status_code=404, detail="Memory not found")
    return {"message": "deleted"}


@router.get("/export")
def export_memories(
    current_user: dict = Depends(get_current_user),
    format: str = Query("json", regex="^(json|csv)$"),
    session_id: UUID | None = Query(None),
    start_date: datetime | None = Query(None),
    end_date: datetime | None = Query(None),
    min_importance: float | None = Query(None, ge=0, le=1),
) -> StreamingResponse:
    """导出记忆（任务 3.3.2：从 JWT token 提取 user_id）。"""
    user_id = current_user["user_id"]

    # 查询全部符合条件的记忆（不分页）
    query = MemoryListQuery(
        session_id=session_id,
        start_date=start_date,
        end_date=end_date,
        min_importance=min_importance,
        keyword=None,
        limit=100000,  # 大数值，实际由数据库限制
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
    else:  # csv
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
