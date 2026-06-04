"""导出路由：POST /memories/export。

注册前缀在 main.py 中拼为 /memories/export，必须在 memories `/{memory_id}`
之前生效——FastAPI 对静态路径优先级天然高于动态路径，无须额外排序。
"""
from __future__ import annotations

from urllib.parse import quote

from fastapi import APIRouter, Depends
from fastapi.responses import StreamingResponse

from app.modules.auth.dependencies import get_current_user
from app.modules.export.schemas import ExportRequest
from app.modules.export.service import export_memories

router = APIRouter()


@router.post("/export")
def export(req: ExportRequest, current_user: dict = Depends(get_current_user)):
    user_id = current_user["user_id"]
    username = current_user.get("username") or ""

    stream, media_type, filename = export_memories(user_id, username, req)

    headers = {
        "Content-Disposition": (
            f"attachment; filename=\"{filename}\"; "
            f"filename*=UTF-8''{quote(filename)}"
        ),
        # 让浏览器 fetch / axios 能从 JS 侧读到 Content-Disposition
        "Access-Control-Expose-Headers": "Content-Disposition",
        "Cache-Control": "no-store",
    }
    return StreamingResponse(stream, media_type=media_type, headers=headers)
