"""任务 2.2 检索层 smoke 测试脚本。

前置：
  1. docker-compose up -d（启动 Milvus / PG / Redis）
  2. pip install -r requirements.txt
  3. .env 中填入 EMBEDDING_API_KEY / RERANKER_API_KEY

用法：python scripts/smoke_2_2.py

执行步骤：
  1. 触发 migrations + milvus.ensure_collection
  2. 插入测试用户
  3. 创建会话
  4. 保存 5 轮对话（含不同重要性关键词）
  5. 调用 retrieval.service.retrieve_memories 检索
  6. 打印检索结果（memory_id / relevance / final_score / query 片段）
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
from app.modules.session.service import create_session
from app.modules.retrieval.schemas import RetrieveQuery
from app.modules.retrieval.service import retrieve_memories


def _ensure_user() -> uuid.UUID:
    user_id = uuid.uuid4()
    username = f"smoke_2_2_{user_id.hex[:8]}"
    engine = db.get_engine()
    with engine.begin() as conn:
        conn.execute(insert(users).values(id=user_id, username=username))
        row = conn.execute(select(users).where(users.c.id == user_id)).one()
    print(f"[OK] user created: id={row.id} username={row.username}")
    return user_id


def main() -> None:
    started_at = datetime.now()
    print("== smoke_2_2: 检索层验证 ==")

    print("step 1: apply migrations + ensure milvus collection ...")
    executed = migrations.apply()
    print(f"  migrations: {executed}")
    milvus.ensure_collection()
    print("  milvus ok")

    print("step 2: insert test user ...")
    user_id = _ensure_user()

    print("step 3: create session ...")
    session = create_session(SessionCreate(user_id=user_id, title="smoke 2.2 检索测试"))
    print(f"  session_id={session.id}")

    print("step 4: save 5 memories (含不同重要性关键词) ...")
    qa_pairs = [
        ("我叫张三，今年 25 岁", "你好张三，很高兴认识你！"),
        ("我在字节跳动工作，是一名程序员", "字节跳动是一家很棒的公司！"),
        ("请记住：我最喜欢的编程语言是 Python", "好的，已记住你最喜欢 Python！"),
        ("我的生日是 1998 年 5 月 20 日", "明白了，你的生日是 5 月 20 日。"),
        ("我住在北京市海淀区中关村", "北京中关村是科技中心，很棒的地方！"),
    ]
    for i, (q, a) in enumerate(qa_pairs, start=1):
        mem = save_memory(MemoryCreate(
            user_id=user_id,
            session_id=session.id,
            user_query=q,
            ai_response=a,
        ))
        print(f"  turn {i}: memory_id={mem.memory_id} importance={mem.importance_score}")

    print("step 5: retrieve memories (query='我的编程语言偏好是什么') ...")
    query = "我的编程语言偏好是什么"
    results = retrieve_memories(RetrieveQuery(
        user_id=user_id,
        session_id=session.id,
        query=query,
        top_k=3,
        coarse_top_n=10,
    ))
    print(f"  retrieved {len(results)} memories:")
    for r in results:
        print(f"    [{r.memory_id}] relevance={r.relevance_score:.3f} final={r.final_score:.3f}")
        print(f"      Q: {r.user_query[:50]!r}")
        print(f"      A: {r.ai_response[:50]!r}")

    elapsed = (datetime.now() - started_at).total_seconds()
    print(f"== done in {elapsed:.2f}s ==")


if __name__ == "__main__":
    main()
