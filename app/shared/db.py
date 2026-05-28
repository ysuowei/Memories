"""SQLAlchemy Core 引擎与连接管理。

只用 Core（不引 ORM 模型层）。Engine 懒初始化：
- 首次调用 get_engine() 才会构造，避免 import 期网络访问
- pool_pre_ping=True：自动剔除已失效连接（docker 重启场景）
"""
from __future__ import annotations

from typing import Optional

from sqlalchemy import MetaData
from sqlalchemy.engine import Engine, create_engine

from app.shared import config

_engine: Optional[Engine] = None

metadata = MetaData()


def get_engine() -> Engine:
    global _engine
    if _engine is None:
        _engine = create_engine(
            config.POSTGRES_URL,
            pool_pre_ping=True,
            pool_size=5,
            max_overflow=10,
            future=True,
        )
    return _engine


def dispose_engine() -> None:
    global _engine
    if _engine is not None:
        _engine.dispose()
        _engine = None
