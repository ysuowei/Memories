#!/usr/bin/env python3
"""测试中转 API 功能"""
import httpx
import json

BASE_URL = "http://localhost:8000"
ADMIN_TOKEN = "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.eyJzdWIiOiI5YTljNTcwMS03MzIyLTQ3YzQtOTRlNC1kYWRkZDIwMWJjZTIiLCJ1c2VybmFtZSI6ImFkbWluIiwiaXNfYWRtaW4iOnRydWUsImV4cCI6MTc4Mzg0NTY3N30.Y2doZZoQ9Cw5cWLBxRaC-d38oFcVf-USAJqesrgi2RE"
USER_ID = "9a9c5701-7322-47c4-94e4-daddd201bce2"
API_KEY = "sk-relay-f21d0f51c8bbc69dda75748960f06e058f5edde2c430cd2ea77248f4c94a9c82"


async def main():
    async with httpx.AsyncClient(timeout=60.0) as client:
        # 1. 测试 OpenAI 模型列表
        print("=== 1. 测试 OpenAI 模型列表 ===")
        resp = await client.get(
            f"{BASE_URL}/v1/models",
            headers={"Authorization": f"Bearer {API_KEY}"}
        )
        print(f"状态: {resp.status_code}")
        if resp.status_code == 200:
            models = resp.json()
            print(f"模型数: {len(models.get('data', []))}")
            if models.get('data'):
                print(f"第一个模型: {models['data'][0]['id']}")

        # 2. 测试 OpenAI 非流式聊天
        print("\n=== 2. 测试 OpenAI 非流式聊天 ===")
        resp = await client.post(
            f"{BASE_URL}/v1/chat/completions",
            headers={"Authorization": f"Bearer {API_KEY}"},
            json={
                "model": "gpt-4",
                "messages": [{"role": "user", "content": "你好，请回复 '中转测试成功'"}]
            }
        )
        print(f"状态: {resp.status_code}")
        if resp.status_code == 200:
            result = resp.json()
            print(f"响应: {result['choices'][0]['message']['content']}")
        else:
            print(f"错误: {resp.text}")

        # 3. 获取会话列表，验证是否创建了会话
        print("\n=== 3. 验证会话是否创建 ===")
        resp = await client.get(
            f"{BASE_URL}/sessions",
            headers={"Authorization": f"Bearer {ADMIN_TOKEN}"}
        )
        print(f"状态: {resp.status_code}")
        sessions = resp.json()
        print(f"会话数: {len(sessions)}")
        if sessions:
            # 获取最新会话
            session = sessions[-1]
            print(f"最新会话标题: {session.get('title')}")
            print(f"会话 ID: {session.get('id')}")

            # 4. 获取该用户的记忆
            print(f"\n=== 4. 验证记忆是否创建 (user: {USER_ID}) ===")
            resp = await client.get(
                f"{BASE_URL}/memories",
                headers={"Authorization": f"Bearer {ADMIN_TOKEN}"}
            )
            memories = resp.json()
            mem_items = memories.get('items', [])
            print(f"记忆总数: {len(mem_items)}")
            if mem_items:
                # 获取最新记忆
                latest_mem = mem_items[-1]
                print(f"\n最新记忆:")
                print(f"  用户输入: {latest_mem['user_query']}")
                print(f"  AI 回复: {latest_mem['ai_response']}")
                print(f"  会话 ID: {latest_mem['session_id']}")


if __name__ == "__main__":
    import asyncio
    asyncio.run(main())
