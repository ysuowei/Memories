#!/usr/bin/env python3
"""测试中转 API 功能"""
import httpx
import json

BASE_URL = "http://localhost:8000"
ADMIN_TOKEN = "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.eyJzdWIiOiI5YTljNTcwMS03MzIyLTQ3YzQtOTRlNC1kYWRkZDIwMWJjZTIiLCJ1c2VybmFtZSI6ImFkbWluIiwiaXNfYWRtaW4iOnRydWUsImV4cCI6MTc4Mzg0NTY3N30.Y2doZZoQ9Cw5cWLBxRaC-d38oFcVf-USAJqesrgi2RE"
USER_ID = "9a9c5701-7322-47c4-94e4-daddd201bce2"


async def main():
    async with httpx.AsyncClient(timeout=30.0) as client:
        # 1. 获取中转设置
        print("=== 获取中转设置 ===")
        resp = await client.get(
            f"{BASE_URL}/admin/relay-settings",
            headers={"Authorization": f"Bearer {ADMIN_TOKEN}"}
        )
        print(f"状态: {resp.status_code}")
        settings = resp.json()
        print(json.dumps(settings, indent=2, ensure_ascii=False))

        # 2. 创建 API Key
        print("\n=== 创建 API Key ===")
        resp = await client.post(
            f"{BASE_URL}/admin/relay-settings/api-keys",
            headers={"Authorization": f"Bearer {ADMIN_TOKEN}"},
            json={"user_id": USER_ID, "name": "test-key"}
        )
        print(f"状态: {resp.status_code}")
        api_key_data = resp.json()
        print(json.dumps(api_key_data, indent=2, ensure_ascii=False))
        api_key = api_key_data["key"]

        # 3. 测试 OpenAI 模型列表
        print("\n=== 测试 OpenAI 模型列表 ===")
        resp = await client.get(
            f"{BASE_URL}/v1/models",
            headers={"Authorization": f"Bearer {api_key}"}
        )
        print(f"状态: {resp.status_code}")
        models = resp.json()
        print(f"模型数: {len(models.get('data', []))}")
        if models.get('data'):
            print(f"第一个模型: {models['data'][0]['id']}")

        # 4. 测试 OpenAI 非流式聊天
        print("\n=== 测试 OpenAI 非流式聊天 ===")
        resp = await client.post(
            f"{BASE_URL}/v1/chat/completions",
            headers={"Authorization": f"Bearer {api_key}"},
            json={
                "model": "gpt-4",
                "messages": [{"role": "user", "content": "你好，请回复 '测试成功'"}]
            }
        )
        print(f"状态: {resp.status_code}")
        if resp.status_code == 200:
            result = resp.json()
            print(f"响应: {result['choices'][0]['message']['content']}")
        else:
            print(f"错误: {resp.text}")

        # 5. 获取会话列表，验证是否创建了会话
        print("\n=== 验证会话是否创建 ===")
        resp = await client.get(
            f"{BASE_URL}/sessions",
            headers={"Authorization": f"Bearer {ADMIN_TOKEN}"}
        )
        print(f"状态: {resp.status_code}")
        sessions = resp.json()
        print(f"会话数: {len(sessions)}")
        if sessions:
            print(f"最新会话: {sessions[0]['title']} (id: {sessions[0]['id']})")

            # 6. 获取该会话的记忆
            session_id = sessions[0]['id']
            print(f"\n=== 验证记忆是否创建 (session: {session_id}) ===")
            resp = await client.get(
                f"{BASE_URL}/memories?session_id={session_id}",
                headers={"Authorization": f"Bearer {ADMIN_TOKEN}"}
            )
            memories = resp.json()
            print(f"记忆数: {len(memories.get('items', []))}")
            if memories.get('items'):
                mem = memories['items'][0]
                print(f"用户输入: {mem['user_query']}")
                print(f"AI 回复: {mem['ai_response']}")


if __name__ == "__main__":
    import asyncio
    asyncio.run(main())
