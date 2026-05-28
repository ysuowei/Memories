"""共享业务异常基类。

任务 2.2 引入：嵌入 / 重排走远程 HTTP 调用，需要统一的异常类型，
后续 4.3.1 全局错误处理器可基于此分级映射 HTTP 状态码。
"""
from __future__ import annotations


class AppError(Exception):
    """应用层基础异常。所有自定义异常继承自此。"""


class RemoteServiceError(AppError):
    """调用远端服务（嵌入 / 重排 / LLM 等）失败。"""

    def __init__(self, service: str, message: str, *, status_code: int | None = None):
        self.service = service
        self.status_code = status_code
        super().__init__(f"[{service}] {message}")


class ConfigError(AppError):
    """配置缺失或无效。"""
