"""FastAPI 入口：注册 CORS、lifespan、健康检查。

任务 1.3.1：启动后 GET /health 返回 200。
开发期 CORS 放宽到 *；生产收紧由阶段 5 部署文档处理。
"""
from __future__ import annotations

import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.shared import config, database

logging.basicConfig(level=logging.INFO)


@asynccontextmanager
async def lifespan(_: FastAPI):
    database.connect_all()
    try:
        yield
    finally:
        database.close_all()


app = FastAPI(
    title="Agent Memory System",
    version="0.1.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/health")
async def health() -> dict:
    return {"status": "ok", "env": config.ENV}
