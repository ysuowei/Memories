"""FastAPI 入口：注册 CORS、lifespan、路由、健康检查。

任务 2.1：lifespan 启动时执行 PG 迁移 + Milvus 集合创建，注册 session.router。
失败仅日志告警，不阻止启动，使 /health 始终可用。
"""
from __future__ import annotations

import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.exceptions import RequestValidationError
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


app.include_router(session_router, prefix="/sessions", tags=["session"])
app.include_router(chat_router, prefix="/chat", tags=["chat"])
app.include_router(memory_router, prefix="/memories", tags=["memory"])
app.include_router(export_router, prefix="/memories", tags=["export"])
app.include_router(auth_router, prefix="/auth", tags=["auth"])
app.include_router(admin_router, prefix="/admin", tags=["admin"])
app.include_router(model_config_router, prefix="/admin/model-configs", tags=["model-config"])
app.include_router(relay_router, prefix="/v1", tags=["relay"])
app.include_router(relay_admin_router, prefix="/admin/relay-settings", tags=["relay-admin"])


@app.get("/health")
async def health() -> dict:
    return {"status": "ok", "env": config.ENV}
