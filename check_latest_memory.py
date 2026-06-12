#!/usr/bin/env python3
"""检查最新记忆"""
import httpx

BASE_URL = "http://localhost:8000"
ADMIN_TOKEN = "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.eyJzdWIiOiI5YTljNTcwMS03MzIyLTQ3YzQtOTRlNC1kYWRkZDIwMWJjZTIiLCJ1c2VybmFtZSI6ImFkbWluIiwiaXNfYWRtaW4iOnRydWUsImV4cCI6MTc4Mzg0NTY3N30.Y2doZZoQ9Cw5cWLBxRaC-d38oFcVf-USAJqesrgi2RE"


async def main():
    async with httpx.AsyncClient(timeout=30.0) as client:
        # 获取记忆
        resp = await client.get(
            f"{BASE_URL}/memories",
            headers={"Authorization": f"Bearer {ADMIN_TOKEN}"}
        )
        memories = resp.json()
        items = memories.get('items', [])

        print(f"总记忆数: {len(items)}")
        if items:
            latest = items[-1]  # 最后一个是最新的
            print(f"\n最新记忆详情:")
            print(f"  用户输入: {latest['user_query']}")
            print(f"  AI 回复: {latest['ai_response']}")
            print(f"  会话 ID: {latest['session_id']}")
            print(f"  创建时间: {latest['created_at']}")


if __name__ == "__main__":
    import asyncio
    asyncio.run(main())
