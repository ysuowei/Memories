"""FastAPI 中间件（任务 4.3.2）。

请求日志中间件：记录每个 HTTP 请求的方法、路径、状态码、耗时。
"""
from __future__ import annotations

import logging
import time

from fastapi import Request

logger = logging.getLogger("app.middleware")


async def request_logging_middleware(request: Request, call_next):
    """记录每个 HTTP 请求的方法、路径、状态码和耗时。"""
    start = time.monotonic()
    response = await call_next(request)
    elapsed_ms = round((time.monotonic() - start) * 1000, 2)
    logger.info(
        "%s %s → %s (%s ms)",
        request.method,
        request.url.path,
        response.status_code,
        elapsed_ms,
    )
    return response
