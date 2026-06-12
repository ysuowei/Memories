#!/usr/bin/env python3
"""直接查询数据库"""
import sys
import os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from app.shared import db
from sqlalchemy import text


def main():
    engine = db.get_engine()

    # 查询最新会话
    print("=== 最新会话 ===")
    with engine.connect() as conn:
        rows = conn.execute(text(
            "SELECT id, user_id, title, created_at FROM sessions ORDER BY created_at DESC LIMIT 3"
        )).fetchall()
        for r in rows:
            print(f"  id: {r[0]}, title: {r[2]}, created: {r[3]}")

    # 查询最新记忆
    print("\n=== 最新记忆 ===")
    with engine.connect() as conn:
        rows = conn.execute(text(
            "SELECT id, session_id, user_query, LEFT(ai_response, 30) as ai_resp, created_at FROM memories ORDER BY created_at DESC LIMIT 3"
        )).fetchall()
        for r in rows:
            print(f"  id: {r[0]}")
            print(f"  session: {r[1]}")
            print(f"  query: {r[2]}")
            print(f"  resp: {r[3]}...")
            print()


if __name__ == "__main__":
    main()
