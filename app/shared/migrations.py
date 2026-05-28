"""启动时迁移：读取 migrations/*.sql 并按序执行。

所有脚本必须是幂等的（IF NOT EXISTS / OR REPLACE）。
本轮不引入 Alembic，按数字前缀字典序执行；不记录已执行版本。
"""
from __future__ import annotations

import logging
from pathlib import Path

from sqlalchemy import text

from app.shared import db

logger = logging.getLogger(__name__)

MIGRATIONS_DIR = Path(__file__).resolve().parents[2] / "migrations"


def apply(migrations_dir: Path = MIGRATIONS_DIR) -> list[str]:
    """按文件名顺序执行 migrations_dir 下的所有 .sql 脚本。返回已执行的脚本名列表。"""
    if not migrations_dir.exists():
        logger.warning("migrations dir not found: %s", migrations_dir)
        return []

    scripts = sorted(p for p in migrations_dir.glob("*.sql"))
    executed: list[str] = []

    engine = db.get_engine()
    with engine.begin() as conn:
        for script in scripts:
            sql = script.read_text(encoding="utf-8")
            if not sql.strip():
                continue
            conn.execute(text(sql))
            executed.append(script.name)
            logger.info("migration applied: %s", script.name)

    return executed
