#!/usr/bin/env python3
"""快速测试"""
import httpx

BASE_URL = "http://localhost:8000"
API_KEY = "sk-relay-f21d0f51c8bbc69dda75748960f06e058f5edde2c430cd2ea77248f4c94a9c82"


async def main():
    async with httpx.AsyncClient(timeout=60.0) as client:
        print("发送聊天请求...")
        resp = await client.post(
            f"{BASE_URL}/v1/chat/completions",
            headers={"Authorization": f"Bearer {API_KEY}"},
            json={
                "model": "gpt-4",
                "messages": [{"role": "user", "content": "你好，我是测试用户"}]
            }
        )
        print(f"状态码: {resp.status_code}")
        if resp.status_code == 200:
            result = resp.json()
            print(f"AI 回复: {result['choices'][0]['message']['content']}")


if __name__ == "__main__":
    import asyncio
    asyncio.run(main())
