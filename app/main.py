"""FastAPI 入口：注册 CORS、lifespan、路由、健康检查。

任务 2.1：lifespan 启动时执行 PG 迁移 + Milvus 集合创建，注册 session.router。
失败仅日志告警，不阻止启动，使 /health 始终可用。
"""
from __future__ import annotations

import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.exceptions import RequestValidationError
from fastapi.responses import StreamingResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.shared import config, database, db, http_client, migrations, milvus
from app.shared.logging_config import setup_logging
from app.shared.middleware import request_logging_middleware
from app.shared.exceptions import (
    AppError,
    app_error_handler,
    generic_exception_handler,
    http_exception_handler,
    validation_exception_handler,
)
from app.modules.session.router import router as session_router
from app.modules.chat.router import router as chat_router
from app.modules.memory.router import router as memory_router
from app.modules.auth.router import router as auth_router
from app.modules.admin.router import router as admin_router
from app.modules.export.router import router as export_router
from app.modules.model_config.router import router as model_config_router
from app.modules.model_config.seed import seed_from_env
from app.modules.relay.router import relay_router
from app.modules.relay.router import admin_router as relay_admin_router
from app.modules.relay import auth as relay_auth, service as relay_service
from app.modules.relay.schemas import (
    AnthropicMessageRequest,
    OpenAIChatRequest,
)

setup_logging()
logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(_: FastAPI):
    try:
        executed = migrations.apply()
        logger.info("migrations applied: %s", executed)
    except Exception as exc:  # noqa: BLE001
        logger.error("migrations failed: %s", exc)

    try:
        milvus.ensure_collection()
        logger.info("milvus collection ensured")
    except Exception as exc:  # noqa: BLE001
        logger.error("milvus ensure_collection failed: %s", exc)

    try:
        database.get_redis()
    except Exception as exc:  # noqa: BLE001
        logger.warning("redis connect failed: %s", exc)

    try:
        seeded = seed_from_env()
        logger.info("model_config seed result: %s", seeded)
    except Exception as exc:  # noqa: BLE001
        logger.error("model_config seed failed: %s", exc)

    try:
        yield
    finally:
        http_client.close()
        database.close_all()
        milvus.disconnect()
        db.dispose_engine()


app = FastAPI(
    title="Agent Memory System",
    version="0.1.0",
    lifespan=lifespan,
)

# ── 中间件 ────────────────────────────────────────────────
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)
app.middleware("http")(request_logging_middleware)

# ── 全局异常处理器（任务 4.3.1）──────────────────────
app.add_exception_handler(AppError, app_error_handler)
app.add_exception_handler(StarletteHTTPException, http_exception_handler)
app.add_exception_handler(RequestValidationError, validation_exception_handler)
app.add_exception_handler(Exception, generic_exception_handler)


# ── 健康检查（放在最前面避免被通配路由拦截）─────────────────
@app.get("/health")
async def health() -> dict:
    return {"status": "ok", "env": config.ENV}


app.include_router(session_router, prefix="/sessions", tags=["session"])
app.include_router(chat_router, prefix="/chat", tags=["chat"])
app.include_router(memory_router, prefix="/memories", tags=["memory"])
app.include_router(export_router, prefix="/memories", tags=["export"])
app.include_router(auth_router, prefix="/auth", tags=["auth"])
app.include_router(admin_router, prefix="/admin", tags=["admin"])
app.include_router(model_config_router, prefix="/admin/model-configs", tags=["model-config"])
app.include_router(relay_router, prefix="/v1", tags=["relay"])
app.include_router(relay_admin_router, prefix="/admin/relay-settings", tags=["relay-admin"])


# ── 兼容性路由：处理 cc-switch 等工具错误拼接路径的情况 ──────

@app.post("/{path:path}", include_in_schema=False)
async def relay_compat_post(path: str, request: Request):
    """处理路径被错误重复拼接的情况，例如：/v1/messages/v1/messages"""
    url_path = request.url.path

    # 检查是否是重复的中转路径
    if "/v1/chat/completions" in url_path or url_path.endswith("/chat/completions"):
        # 尝试解析为 OpenAI 格式
        try:
            body = await request.json()
            req = OpenAIChatRequest(**body)
            user_id = relay_auth.verify_relay_access(request)
            if req.stream:
                return StreamingResponse(
                    relay_service.chat_completions_stream(req, user_id),
                    media_type="text/event-stream",
                    headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
                )
            return relay_service.chat_completions(req, user_id)
        except Exception as e:
            logger.warning(f"Compat route failed for {url_path}: {e}")

    if "/v1/messages" in url_path or url_path.endswith("/messages"):
        # 尝试解析为 Anthropic 格式
        try:
            body = await request.json()
            req = AnthropicMessageRequest(**body)
            user_id = relay_auth.verify_relay_access(request)
            if req.stream:
                return StreamingResponse(
                    relay_service.messages_stream(req, user_id),
                    media_type="text/event-stream",
                    headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
                )
            return relay_service.messages(req, user_id)
        except Exception as e:
            logger.warning(f"Compat route failed for {url_path}: {e}")
            # 也尝试 OpenAI 格式
            try:
                body = await request.json()
                req = OpenAIChatRequest(**body)
                user_id = relay_auth.verify_relay_access(request)
                if req.stream:
                    return StreamingResponse(
                        relay_service.chat_completions_stream(req, user_id),
                        media_type="text/event-stream",
                        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
                    )
                return relay_service.chat_completions(req, user_id)
            except Exception:
                pass

    # 如果是 HEAD 请求（一些工具的探测），返回 405 但提示正确路径
    if request.method == "HEAD":
        from fastapi import HTTPException
        raise HTTPException(405, "Method Not Allowed")

    from fastapi import HTTPException
    raise HTTPException(404, "Not Found")


@app.get("/{path:path}", include_in_schema=False)
async def relay_compat_get(path: str, request: Request):
    """处理 GET 请求的路径重复拼接问题，主要是 /models"""
    url_path = request.url.path

    if "/v1/models" in url_path or url_path.endswith("/models"):
        try:
            relay_auth.verify_relay_access(request)
            return relay_service.list_models_openai()
        except Exception as e:
            logger.warning(f"Compat route failed for {url_path}: {e}")

    from fastapi import HTTPException
    raise HTTPException(404, "Not Found")
