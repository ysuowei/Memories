"""结构化日志配置（任务 4.3.2）。

支持两种格式：
  - json：JSON Lines，适合生产环境日志聚合
  - console：彩色控制台，适合开发调试

通过 LOG_FORMAT 环境变量切换，默认 console。
"""
from __future__ import annotations

import json
import logging
import sys
from datetime import datetime, timezone


class _JsonFormatter(logging.Formatter):
    """JSON Lines 格式化器，输出 machine-readable 日志。"""

    def format(self, record: logging.LogRecord) -> str:
        ts = datetime.fromtimestamp(record.created, tz=timezone.utc).isoformat()
        entry: dict = {
            "ts": ts,
            "level": record.levelname,
            "logger": record.name,
            "msg": record.getMessage(),
        }
        if record.exc_info and record.exc_info[1]:
            entry["exc"] = str(record.exc_info[1])
        return json.dumps(entry, ensure_ascii=False)


class _ConsoleFormatter(logging.Formatter):
    """带颜色的控制台格式化器。"""

    _COLORS = {
        "DEBUG": "\033[36m",     # cyan
        "INFO": "\033[32m",      # green
        "WARNING": "\033[33m",   # yellow
        "ERROR": "\033[31m",     # red
        "CRITICAL": "\033[35m",  # magenta
    }
    _RESET = "\033[0m"
    _BOLD = "\033[1m"

    def format(self, record: logging.LogRecord) -> str:
        color = self._COLORS.get(record.levelname, "")
        ts = datetime.fromtimestamp(record.created).strftime("%H:%M:%S")
        level = f"{color}{record.levelname:<8}{self._RESET}"
        name = f"{self._BOLD}{record.name}{self._RESET}"
        msg = record.getMessage()
        line = f"{ts}  {level}  {name}  {msg}"
        if record.exc_info and record.exc_info[1]:
            line += "\n" + self.formatException(record.exc_info)
        return line


def setup_logging() -> None:
    """初始化全局日志配置，在 FastAPI app 创建前调用一次。

    后续各模块通过 logging.getLogger(__name__) 获取 logger，
    无需额外配置。
    """
    from app.shared import config

    log_level = getattr(logging, config.LOG_LEVEL.upper(), logging.INFO)
    log_format = config.LOG_FORMAT.lower()

    root = logging.getLogger()
    root.setLevel(log_level)

    handler = logging.StreamHandler(sys.stderr)
    handler.setLevel(log_level)

    if log_format == "json":
        handler.setFormatter(_JsonFormatter())
    else:
        handler.setFormatter(_ConsoleFormatter())

    # 替换 root logger 已有 handler（清除 uvicorn 自带的）
    root.handlers.clear()
    root.addHandler(handler)

    # 抑制过于嘈杂的外部库日志
    logging.getLogger("httpx").setLevel(logging.WARNING)
    logging.getLogger("httpcore").setLevel(logging.WARNING)
    logging.getLogger("pymilvus").setLevel(logging.WARNING)
    logging.getLogger("urllib3").setLevel(logging.WARNING)
