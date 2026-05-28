"""任务 2.1 存储层 smoke 测试脚本。

前置：docker-compose up -d  +  pip install -r requirements.txt
用法：python scripts/smoke_2_1.py

执行步骤：
  1. 触发 migrations（建表）
  2. 触发 milvus.ensure_collection
  3. 插入一条 user
  4. service.create_session 创建会话
  5. memory.service.save_memory 保存 2 轮对话
  6. service.get_session_detail 查询会话详情，打印 turns
"""
from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import insert, select

from app.shared import db, migrations, milvus
from app.modules.memory.schemas import MemoryCreate
from app.modules.memory.service import save_memory
from app.modules.session.models import users
from app.modules.session.schemas import SessionCreate
from app.modules.session.service import create_session, get_session_detail


def _ensure_user() -> uuid.UUID:
    user_id = uuid.uuid4()
    username = f"smoke_{user_id.hex[:8]}"
    engine = db.get_engine()
    with engine.begin() as conn:
        conn.execute(insert(users).values(id=user_id, username=username))
        row = conn.execute(select(users).where(users.c.id == user_id)).one()
    print(f"[OK] user created: id={row.id} username={row.username}")
    return user_id


def main() -> None:
    started_at = datetime.now()
    print("== smoke_2_1 ==")

    print("step 1: apply migrations ...")
    executed = migrations.apply()
    print(f"  applied: {executed}")

    print("step 2: ensure milvus collection ...")
    milvus.ensure_collection()
    print("  ok")

    print("step 3: insert test user ...")
    user_id = _ensure_user()

    print("step 4: create session ...")
    session = create_session(SessionCreate(user_id=user_id, title="smoke session"))
    print(f"  session_id={session.id}")

    print("step 5: save 2 memories ...")
    for i, (q, a) in enumerate(
        [
            ("我叫张三，今年 25 岁", "你好张三，很高兴认识你！"),
            ("我在字节跳动工作，是一名程序员", "字节跳动是一家很棒的公司！请记住这一点。"),
        ],
        start=1,
    ):
        mem = save_memory(MemoryCreate(
            user_id=user_id,
            session_id=session.id,
            user_query=q,
            ai_response=a,
        ))
        print(f"  turn {i}: memory_id={mem.memory_id} importance={mem.importance_score}")

    print("step 6: get session detail ...")
    detail = get_session_detail(session.id)
    print(f"  turns count = {len(detail.turns)}")
    for t in detail.turns:
        print(f"    [{t.turn_id}] Q={t.user_query[:30]!r}  A={t.ai_response[:30]!r}")

    print(f"== done in {(datetime.now() - started_at).total_seconds():.2f}s ==")


if __name__ == "__main__":
    main()
