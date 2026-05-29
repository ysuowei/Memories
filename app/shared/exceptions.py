"""共享业务异常基类与 FastAPI 全局异常处理器。

任务 4.3.1：扩充异常类型 + 统一错误响应格式 + 全局 handler。
"""
from __future__ import annotations

from fastapi import Request
from fastapi.responses import JSONResponse


# ── 异常类 ──────────────────────────────────────────────

class AppError(Exception):
    """应用层基础异常。"""

    status_code: int = 500
    code: str = "INTERNAL_ERROR"


class NotFoundError(AppError):
    """资源不存在。"""

    status_code: int = 404
    code: str = "NOT_FOUND"


class AuthenticationError(AppError):
    """认证失败（token 无效 / 过期 / 缺失）。"""

    status_code: int = 401
    code: str = "AUTHENTICATION_FAILED"


class ForbiddenError(AppError):
    """权限不足。"""

    status_code: int = 403
    code: str = "FORBIDDEN"


class ValidationError(AppError):
    """请求参数校验失败。"""

    status_code: int = 422
    code: str = "VALIDATION_ERROR"


class ConflictError(AppError):
    """资源冲突（如重复创建）。"""

    status_code: int = 409
    code: str = "CONFLICT"


class RemoteServiceError(AppError):
    """调用远端服务（嵌入 / 重排 / LLM 等）失败。"""

    status_code: int = 502
    code: str = "REMOTE_SERVICE_ERROR"

    def __init__(self, service: str, message: str, *, status_code: int | None = None):
        self.service = service
        self.remote_status_code = status_code
        super().__init__(f"[{service}] {message}")


class ConfigError(AppError):
    """配置缺失或无效。"""

    status_code: int = 500
    code: str = "CONFIG_ERROR"


# ── 统一错误响应格式 ───────────────────────────────────

def _error_response(status_code: int, code: str, message: str, details: dict | None = None) -> JSONResponse:
    body: dict = {"error": {"code": code, "message": message}}
    if details:
        body["error"]["details"] = details
    return JSONResponse(status_code=status_code, content=body)


# ── 全局异常处理器 ──────────────────────────────────────

async def app_error_handler(request: Request, exc: AppError) -> JSONResponse:
    return _error_response(exc.status_code, exc.code, str(exc))


async def http_exception_handler(request: Request, exc: Exception) -> JSONResponse:
    """处理 FastAPI 内置 HTTPException（含 401/403/404/422 等）。"""
    from fastapi.exceptions import HTTPException as FastAPIHTTPException
    from starlette.exceptions import HTTPException as StarletteHTTPException

    if isinstance(exc, (FastAPIHTTPException, StarletteHTTPException)):
        code_map = {
            400: "BAD_REQUEST",
            401: "AUTHENTICATION_FAILED",
            403: "FORBIDDEN",
            404: "NOT_FOUND",
            405: "METHOD_NOT_ALLOWED",
            409: "CONFLICT",
            422: "VALIDATION_ERROR",
            429: "RATE_LIMITED",
        }
        code = code_map.get(exc.status_code, "HTTP_ERROR")
        return _error_response(exc.status_code, code, exc.detail)

    return _error_response(500, "INTERNAL_ERROR", "Internal server error")


async def validation_exception_handler(request: Request, exc: Exception) -> JSONResponse:
    """处理 Pydantic 请求体校验失败，提取字段级错误信息。"""
    from fastapi.exceptions import RequestValidationError

    if isinstance(exc, RequestValidationError):
        field_errors: list[dict] = []
        for error in exc.errors():
            field_errors.append({
                "field": ".".join(str(loc) for loc in error["loc"]),
                "message": error["msg"],
                "type": error["type"],
            })
        return _error_response(422, "VALIDATION_ERROR", "Request validation failed", {"fields": field_errors})

    return _error_response(500, "INTERNAL_ERROR", "Internal server error")


async def generic_exception_handler(request: Request, exc: Exception) -> JSONResponse:
    """兜底：未预期的异常，统一返回 500。"""
    import logging
    logger = logging.getLogger(__name__)
    logger.exception("unhandled exception: %s", exc)
    return _error_response(500, "INTERNAL_ERROR", "Internal server error")
