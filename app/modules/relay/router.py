"""中转接口路由：/v1/chat/completions, /v1/messages, /v1/models。

同时包含管理端路由（/admin/relay-settings）。
"""
from __future__ import annotations

from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import StreamingResponse

from app.modules.auth.dependencies import get_current_admin
from app.modules.relay import auth, service, settings
from app.modules.relay.schemas import (
    AnthropicMessageRequest,
    OpenAIChatRequest,
)

# ── 中转路由（/v1）──────────────────────────────────────

relay_router = APIRouter()


@relay_router.post("/chat/completions")
def chat_completions(req: OpenAIChatRequest, request: Request):
    user_id = auth.verify_relay_access(request)
    if req.stream:
        return StreamingResponse(
            service.chat_completions_stream(req, user_id),
            media_type="text/event-stream",
            headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
        )
    return service.chat_completions(req, user_id)


@relay_router.post("/messages")
def messages(req: AnthropicMessageRequest, request: Request):
    user_id = auth.verify_relay_access(request)
    if req.stream:
        return StreamingResponse(
            service.messages_stream(req, user_id),
            media_type="text/event-stream",
            headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
        )
    return service.messages(req, user_id)


@relay_router.get("/models")
def list_models(request: Request):
    auth.verify_relay_access(request)
    return service.list_models_openai()


# ── 管理端路由（/admin/relay-settings）────────────────────

admin_router = APIRouter()


@admin_router.get("")
def get_settings(current_user: dict = Depends(get_current_admin)):
    """获取中转设置 + API Key 列表。"""
    _ = current_user
    return {
        "settings": settings.get_settings(),
        "api_keys": auth.list_api_keys(),
    }


@admin_router.put("")
def update_settings(
    body: dict,
    current_user: dict = Depends(get_current_admin),
):
    """更新中转设置（auth_enabled / rag_enabled / ip_whitelist）。"""
    _ = current_user
    return settings.update_settings(body)


@admin_router.post("/api-keys")
def create_api_key(
    body: dict,
    current_user: dict = Depends(get_current_admin),
):
    """生成新 API Key。body: {user_id, name?}"""
    user_id = body.get("user_id")
    if not user_id:
        raise HTTPException(400, "user_id is required")
    name = body.get("name", "")
    return auth.generate_api_key(UUID(user_id), name)


@admin_router.delete("/api-keys/{key_id}")
def delete_api_key(
    key_id: UUID,
    current_user: dict = Depends(get_current_admin),
):
    """删除 API Key。"""
    _ = current_user
    if not auth.delete_api_key(key_id):
        raise HTTPException(404, "API key not found")
    return {"ok": True}


@admin_router.patch("/api-keys/{key_id}")
def toggle_api_key(
    key_id: UUID,
    body: dict,
    current_user: dict = Depends(get_current_admin),
):
    """启用/禁用 API Key。body: {enabled: bool}"""
    _ = current_user
    enabled = body.get("enabled")
    if enabled is None:
        raise HTTPException(400, "enabled is required")
    if not auth.toggle_api_key(key_id, enabled):
        raise HTTPException(404, "API key not found")
    return {"ok": True}
