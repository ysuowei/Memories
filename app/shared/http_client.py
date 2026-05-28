"""共享 httpx 客户端单例。

为远程嵌入 / 重排 / LLM 调用提供同一个连接池，避免每次请求新建 TCP 连接。
- 懒初始化：首次 get_client() 才构造
- close(): 由 lifespan 在关停时调用
- 不在此处统一超时：每次请求传入差异化的 timeout（不同服务 SLA 不同）
"""
from __future__ import annotations

from typing import Optional

import httpx

_client: Optional[httpx.Client] = None


def get_client() -> httpx.Client:
    global _client
    if _client is None:
        _client = httpx.Client(
            limits=httpx.Limits(max_connections=20, max_keepalive_connections=10),
            follow_redirects=True,
        )
    return _client


def close() -> None:
    global _client
    if _client is not None:
        try:
            _client.close()
        except Exception:  # noqa: BLE001
            pass
    _client = None
