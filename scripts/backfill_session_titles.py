"""一次性回填脚本：扫描尚无 title 的 session，从首轮 user_query 派生标题。

用法：
    # 干跑（仅打印，不写库）
    python scripts/backfill_session_titles.py --dry-run

    # 实际回填
    python scripts/backfill_session_titles.py

    # 限制处理数量
    python scripts/backfill_session_titles.py --limit 100

设计要点：
    - 仅处理 title IS NULL OR title = '' 的 session
    - 每条 session 取 turn_id 最小（首轮）的 user_query
    - 通过 derive_title_from_query 派生（截断 30 字 + 省略号）
    - 利用 update_title_if_empty 的幂等条件，并发安全
    - 分批处理（默认每批 500 条），避免一次性加载过多
"""
from __future__ import annotations

import argparse
import logging
import sys
from pathlib import Path

# 让脚本可以直接 python scripts/xxx.py 运行
ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app.modules.session import repository  # noqa: E402
from app.modules.session.service import derive_title_from_query  # noqa: E402

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
)
logger = logging.getLogger("backfill_session_titles")


def run(*, dry_run: bool, batch_size: int, total_limit: int | None) -> dict:
    processed = 0
    updated = 0
    skipped_no_query = 0
    skipped_no_title = 0
    offset = 0

    while True:
        # 注意：每轮已成功更新的 session 会从结果集中消失（title 不再为空），
        # 所以 offset 始终保持 0，否则会跳过未处理的 session。
        # 但若 dry_run 时不写库，则需要用 offset 推进，避免死循环。
        fetch_offset = offset if dry_run else 0
        rows = repository.list_sessions_without_title(limit=batch_size, offset=fetch_offset)
        if not rows:
            break

        for row in rows:
            if total_limit is not None and processed >= total_limit:
                break
            session_id = row["id"]
            processed += 1

            user_query = repository.get_first_user_query(session_id)
            if not user_query:
                skipped_no_query += 1
                logger.debug("skip session=%s: no first turn", session_id)
                continue

            title = derive_title_from_query(user_query)
            if title is None:
                skipped_no_title += 1
                continue

            if dry_run:
                logger.info("[DRY] session=%s -> %r", session_id, title)
                updated += 1
            else:
                ok = repository.update_title_if_empty(session_id, title)
                if ok:
                    updated += 1
                    logger.info("session=%s -> %r", session_id, title)
                else:
                    # 已被其他写路径填充
                    skipped_no_title += 1

        if total_limit is not None and processed >= total_limit:
            break

        if dry_run:
            offset += batch_size
        # 非 dry_run 时不前进 offset，由 WHERE title IS NULL 自然过滤已更新的

    return {
        "processed": processed,
        "updated": updated,
        "skipped_no_query": skipped_no_query,
        "skipped_already_titled": skipped_no_title,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="回填 session.title")
    parser.add_argument("--dry-run", action="store_true", help="仅打印，不写库")
    parser.add_argument("--batch-size", type=int, default=500, help="每批扫描数量（默认 500）")
    parser.add_argument("--limit", type=int, default=None, help="最多处理多少条（默认无限制）")
    args = parser.parse_args()

    logger.info("start backfill (dry_run=%s, batch_size=%d, limit=%s)",
                args.dry_run, args.batch_size, args.limit)
    stats = run(dry_run=args.dry_run, batch_size=args.batch_size, total_limit=args.limit)
    logger.info("done: %s", stats)


if __name__ == "__main__":
    main()
