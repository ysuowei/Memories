"""Locust 性能测试：模拟真实用户负载（任务 4.2.3）。

运行方式：
1. 启动服务：docker-compose up -d
2. 启动 Locust：locust -f tests/perf/locustfile.py --host=http://localhost:8000
3. 浏览器访问：http://localhost:8089
4. 配置用户数 / 增长速率，开始测试

测试场景：
- 登录获取 token
- 创建会话
- 多轮对话（触发检索 + LLM 调用）
- 查询记忆列表
"""
from __future__ import annotations

import random
import uuid

from locust import HttpUser, TaskSet, task, between


class ChatBehavior(TaskSet):
    """模拟用户对话行为。"""

    def on_start(self):
        """初始化：登录 + 创建会话。"""
        # 1. 登录（使用默认管理员账号）
        response = self.client.post(
            "/auth/login",
            json={"username": "admin", "password": "admin123"},
            name="/auth/login",
        )
        if response.status_code == 200:
            data = response.json()
            self.token = data["access_token"]
            self.user_id = data["user_id"]
        else:
            self.token = None
            self.user_id = None
            return

        # 2. 创建会话
        response = self.client.post(
            "/sessions",
            json={"title": f"压测会话_{uuid.uuid4().hex[:8]}"},
            headers={"Authorization": f"Bearer {self.token}"},
            name="/sessions [POST]",
        )
        if response.status_code == 200:
            self.session_id = response.json()["session_id"]
        else:
            self.session_id = None

    @task(5)
    def chat_with_context(self):
        """发起对话（触发检索 + LLM）。"""
        if not self.token or not self.session_id:
            return

        questions = [
            "今天天气怎么样？",
            "我喜欢吃什么水果？",
            "帮我总结一下最近的对话",
            "我的生日是什么时候？",
            "推荐一部电影",
        ]
        message = random.choice(questions)

        self.client.post(
            "/chat",
            json={"session_id": self.session_id, "message": message},
            headers={"Authorization": f"Bearer {self.token}"},
            name="/chat",
        )

    @task(2)
    def list_sessions(self):
        """查询会话列表。"""
        if not self.token:
            return

        self.client.get(
            "/sessions",
            headers={"Authorization": f"Bearer {self.token}"},
            name="/sessions [GET]",
        )

    @task(1)
    def list_memories(self):
        """查询记忆列表。"""
        if not self.token:
            return

        self.client.get(
            "/memories",
            params={"limit": 20},
            headers={"Authorization": f"Bearer {self.token}"},
            name="/memories [GET]",
        )


class WebsiteUser(HttpUser):
    """模拟用户：登录 → 多轮对话 → 查询。"""

    tasks = [ChatBehavior]
    wait_time = between(1, 3)  # 每个任务间隔 1~3 秒

    # 性能指标目标（参考）
    # - /auth/login: < 200ms
    # - /sessions: < 100ms
    # - /chat: < 2000ms（含检索 + LLM）
    # - /memories: < 500ms
