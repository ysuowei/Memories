"""任务 2.3 端到端 smoke 脚本。

前置：
  1. docker-compose up -d
  2. pip install -r requirements.txt
  3. .env 中至少填入 EMBEDDING_API_KEY（LLM 默认共用此 key）

用法：python scripts/smoke_2_3.py

执行步骤：
  1. 触发 migrations + milvus.ensure_collection
  2. 插入测试用户
  3. 多轮 chat（非流式）：建立记忆 → 提问 → 验证 AI 能引用之前的事实
  4. 一轮流式 chat：打印 SSE 帧
"""
from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import insert, select

from app.shared import db, migrations, milvus
from app.modules.chat.schemas import ChatRequest
from app.modules.chat.service import chat_stream, chat_sync
from app.modules.session.models import users


def _ensure_user() -> uuid.UUID:
    user_id = uuid.uuid4()
    username = f"smoke_2_3_{user_id.hex[:8]}"
    engine = db.get_engine()
    with engine.begin() as conn:
        conn.execute(insert(users).values(id=user_id, username=username))
        row = conn.execute(select(users).where(users.c.id == user_id)).one()
    print(f"[OK] user created: id={row.id} username={row.username}")
    return user_id


def _do_chat(user_id: uuid.UUID, session_id: uuid.UUID | None, msg: str) -> tuple[uuid.UUID, str, list[uuid.UUID]]:
    resp = chat_sync(ChatRequest(
        user_id=user_id,
        session_id=session_id,
        message=msg,
        stream=False,
    ))
    return resp.session_id, resp.reply, resp.retrieved_memory_ids


def main() -> None:
    started_at = datetime.now()
    print("== smoke_2_3: /chat 端到端验证 ==")

    print("step 1: apply migrations + ensure milvus collection ...")
    migrations.apply()
    milvus.ensure_collection()

    print("step 2: insert test user ...")
    user_id = _ensure_user()

    print("step 3: 非流式多轮对话 ...")
    rounds = [
        "我叫张三，今年 25 岁",
        "请记住：我最喜欢的编程语言是 Python",
        "我住在北京海淀区",
        "我叫什么名字？我最喜欢什么编程语言？我住在哪里？",
    ]
    session_id: uuid.UUID | None = None
    for i, msg in enumerate(rounds, start=1):
        print(f"\n  [round {i}] user: {msg}")
        session_id, reply, retrieved = _do_chat(user_id, session_id, msg)
        print(f"  [round {i}] session={session_id}")
        print(f"  [round {i}] retrieved_count={len(retrieved)}")
        print(f"  [round {i}] AI: {reply[:200]}")

    print("\nstep 4: 流式对话 ...")
    stream_req = ChatRequest(
        user_id=user_id,
        session_id=session_id,
        message="请简要总结一下你了解我哪些事实",
        stream=True,
    )
    delta_count = 0
    meta_seen = False
    done_seen = False
    print("  SSE frames:")
    for raw in chat_stream(stream_req):
        text = raw.decode("utf-8")
        if "event: delta" in text:
            delta_count += 1
            if delta_count <= 5:
                print(f"    {text.strip()}")
        elif "event: meta" in text:
            meta_seen = True
            print(f"    [meta] {text.strip()}")
        elif "event: done" in text:
            done_seen = True
            print(f"    [done] {text.strip()}")
        elif "event: error" in text:
            print(f"    [ERROR] {text.strip()}")
    print(f"  delta_frames={delta_count}  meta_seen={meta_seen}  done_seen={done_seen}")

    elapsed = (datetime.now() - started_at).total_seconds()
    print(f"\n== done in {elapsed:.2f}s ==")


if __name__ == "__main__":
    main()
