"""集成测试：端到端 chat 流程（任务 4.2.2）。

需要真实服务：PostgreSQL / Redis / Milvus / 嵌入 API。
运行前确保：
1. docker-compose up -d postgres redis milvus
2. .env 中配置 EMBEDDING_API_KEY
3. pytest -m integration（或设置 RUN_INTEGRATION_TESTS=1）
"""
from __future__ import annotations

import os
import uuid
from datetime import datetime, timezone

import pytest

from app.modules.chat.chain import retrieve_step, build_step, writeback_step
from app.modules.chat.schemas import ChatRequest
from app.modules.memory.repository import insert_pg, insert_vector
from app.modules.session.repository import create as create_session
from app.shared import embeddings, milvus
from app.shared.db import get_engine

# 跳过集成测试（除非显式启用）
pytestmark = pytest.mark.skipif(
    not os.getenv("RUN_INTEGRATION_TESTS"),
    reason="Integration tests require RUN_INTEGRATION_TESTS=1 and real services"
)


@pytest.fixture(scope="module")
def setup_db():
    """确保数据库连接 + Milvus 集合已创建。"""
    # 确保连接已建立
    from app.shared import db, database
    db.get_engine()
    database.get_redis()
    milvus.ensure_collection()
    yield


@pytest.fixture
def test_user_id():
    """创建测试用户并返回 user_id。"""
    from app.modules.session.models import users
    from sqlalchemy import insert
    user_id = uuid.uuid4()
    engine = get_engine()
    with engine.begin() as conn:
        conn.execute(
            insert(users).values(
                id=user_id,
                username=f"test_user_{user_id.hex[:8]}",
                password_hash="dummy_hash",
                is_admin=False,
            )
        )
    return user_id


@pytest.fixture
def test_session_id(test_user_id):
    """创建测试会话。"""
    row = create_session(user_id=test_user_id, title="集成测试会话")
    return row["id"]


@pytest.fixture
def cleanup_test_data(test_user_id):
    """测试后清理数据。"""
    yield
    # 清理 PG（级联删除会自动清理 memories）
    from app.modules.session.models import users, sessions
    from sqlalchemy import delete
    engine = get_engine()
    with engine.begin() as conn:
        conn.execute(delete(sessions).where(sessions.c.user_id == test_user_id))
        conn.execute(delete(users).where(users.c.id == test_user_id))


class TestChatEndToEnd:
    """端到端测试：写入记忆 → 检索 → 构建 prompt → 回写。"""

    def test_full_chat_flow(self, setup_db, test_user_id, test_session_id, cleanup_test_data):
        # 1. 写入一条历史记忆
        user_query = "我喜欢吃苹果"
        ai_response = "好的，我记住了你喜欢吃苹果"
        vec = embeddings.embed(f"{user_query}\n{ai_response}")

        pg_row = insert_pg(
            user_id=test_user_id,
            session_id=test_session_id,
            turn_id=1,
            user_query=user_query,
            ai_response=ai_response,
            summary=None,
            entities=["苹果"],
            topics=["饮食偏好"],
            importance_score=0.8,
        )
        memory_id = pg_row["id"]

        insert_vector(
            memory_id=memory_id,
            vector=vec,
            user_id=test_user_id,
            session_id=test_session_id,
            importance_score=0.8,
        )

        # 2. 新一轮对话：检索
        req = ChatRequest(
            session_id=test_session_id,
            message="我喜欢吃什么水果？",
        )
        session_id, retrieved = retrieve_step(req, user_id=test_user_id)
        assert session_id == test_session_id
        assert len(retrieved) >= 1
        # 应该召回刚才写入的记忆
        found = any(m.user_query == user_query for m in retrieved)
        assert found, "应该召回历史记忆"

        # 3. 构建 prompt
        messages = build_step(req.message, retrieved)
        assert len(messages) == 2
        assert messages[0].role == "system"
        assert messages[1].role == "user"
        assert "苹果" in messages[0].content or "苹果" in messages[1].content

        # 4. 回写（模拟 LLM 回答）
        fake_reply = "你喜欢吃苹果"
        mem_resp = writeback_step(
            user_id=test_user_id,
            session_id=session_id,
            user_message=req.message,
            ai_reply=fake_reply,
        )
        assert mem_resp.memory_id is not None
        assert mem_resp.turn_id == 2


class TestRetrievalWithCache:
    """测试 Redis 短期记忆缓存生效。"""

    def test_recent_memory_cached(self, setup_db, test_user_id, test_session_id, cleanup_test_data):
        from app.modules.memory import cache

        # 写入一条记忆并加入缓存
        user_query = "今天天气很好"
        ai_response = "是的，适合出门"
        vec = embeddings.embed(f"{user_query}\n{ai_response}")

        pg_row = insert_pg(
            user_id=test_user_id,
            session_id=test_session_id,
            turn_id=1,
            user_query=user_query,
            ai_response=ai_response,
            summary=None,
            entities=[],
            topics=["天气"],
            importance_score=0.5,
        )
        memory_id = pg_row["id"]

        insert_vector(
            memory_id=memory_id,
            vector=vec,
            user_id=test_user_id,
            session_id=test_session_id,
            importance_score=0.5,
        )

        # 手动加入 Redis 缓存
        cache.add_recent(
            session_id=test_session_id,
            memory_id=str(memory_id),
            user_query=user_query,
            ai_response=ai_response,
            summary=None,
            importance_score=0.5,
            created_at=datetime.now(timezone.utc),
        )

        # 检索时应该从缓存命中
        req = ChatRequest(session_id=test_session_id, message="天气怎么样")
        _, retrieved = retrieve_step(req, user_id=test_user_id)
        assert len(retrieved) >= 1
        # 缓存记忆的 relevance_score 强制为 1.0
        cached = [m for m in retrieved if m.relevance_score == 1.0]
        assert len(cached) >= 1


class TestCrossSessionRetrieval:
    """测试跨会话检索（session_id=None）。"""

    def test_retrieve_across_sessions(self, setup_db, test_user_id, cleanup_test_data):
        # 创建两个会话
        s1 = create_session(user_id=test_user_id, title="会话1")
        s2 = create_session(user_id=test_user_id, title="会话2")

        # 在会话1写入记忆
        user_query = "我的生日是1月1日"
        ai_response = "好的，记住了"
        vec = embeddings.embed(f"{user_query}\n{ai_response}")

        pg_row = insert_pg(
            user_id=test_user_id,
            session_id=s1["id"],
            turn_id=1,
            user_query=user_query,
            ai_response=ai_response,
            summary=None,
            entities=["1月1日"],
            topics=["个人信息"],
            importance_score=0.9,
        )
        memory_id = pg_row["id"]

        insert_vector(
            memory_id=memory_id,
            vector=vec,
            user_id=test_user_id,
            session_id=s1["id"],
            importance_score=0.9,
        )

        # 在会话2检索（跨会话）
        req = ChatRequest(session_id=None, message="我的生日是什么时候")
        _, retrieved = retrieve_step(req, user_id=test_user_id)
        # 应该能召回会话1的记忆
        found = any("1月1日" in m.user_query or "1月1日" in m.ai_response for m in retrieved)
        assert found, "跨会话检索应该召回其他会话的记忆"
