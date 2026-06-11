"""chat 路由：POST /chat 支持流式（SSE）与非流式（JSON）两种响应。

流式判定优先级（任务 2.3.4）：
  1. req.stream（请求体）显式传值优先
  2. Accept: text/event-stream 头次之
  3. .env 中 LLM_STREAM_ENABLED 默认兜底

SSE 帧格式：
  event: delta   data: {"text": "..."}        # 每个文本片段一帧
  event: meta    data: {"session_id": "...", "memory_id": "...", "turn_id": N, "retrieved_memory_ids": [...]}
  event: done    data: {}
  event: error   data: {"message": "..."}     # 异常时

任务 3.3.2：从 JWT token 提取 user_id，移除请求体中的 user_id 字段。
"""
from __future__ import annotations

from fastapi import APIRouter, Depends, Header
from fastapi.responses import StreamingResponse

from app.modules.auth.dependencies import get_current_user
from app.modules.chat import service
from app.modules.chat.schemas import ChatRequest, ChatResponse
from app.shared import config

router = APIRouter()


def _decide_stream(req_stream: bool | None, accept: str) -> bool:
    if req_stream is not None:
        return req_stream
    if accept and "text/event-stream" in accept.lower():
        return True
    return config.LLM_STREAM_ENABLED


@router.post("")
def chat(
    req: ChatRequest,
    current_user: dict = Depends(get_current_user),
    accept: str = Header(default=""),
):
    """对话接口（任务 3.3.2：从 JWT token 提取 user_id）。"""
    user_id = current_user["user_id"]

    if _decide_stream(req.stream, accept):
        return StreamingResponse(
            service.chat_stream(req, user_id=user_id),
            media_type="text/event-stream",
            headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
        )
    response_model: ChatResponse = service.chat_sync(req, user_id=user_id)
    return response_model


@router.get("/models")
def list_models(current_user: dict = Depends(get_current_user)) -> dict:
    """返回前端可选的 LLM 模型白名单 + 默认模型。

    数据源：admin/model-configs（DB），enabled=true 的全部 LLM 配置构成白名单，
    is_active=true 的那条作为默认。需登录访问。
    """
    _ = current_user
    from app.modules.model_config import repository as mc_repo
    from app.modules.model_config import service as mc_service

    rows = mc_repo.list_by_type("llm", only_enabled=True)
    models = []
    seen: set[str] = set()
    for row in rows:
        name = row["model_name"]
        if name in seen:
            continue
        seen.add(name)
        models.append(name)

    default = None
    try:
        default = mc_service.get_active_provider("llm").model_name
    except Exception:  # noqa: BLE001
        # 未激活时默认值返回 None；前端自行兜底
        default = models[0] if models else None

    return {"models": models, "default": default}
