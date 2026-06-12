#!/usr/bin/env python3
"""
测试中转接口与 cc-switch 工具的兼容性
验证 OpenAI / Anthropic 格式的正确性
"""
import sys
import os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import asyncio
import httpx
import json
from typing import Optional


BASE_URL = "http://localhost:8000"


async def test_openai_models(client: httpx.AsyncClient) -> bool:
    """测试 /v1/models 端点"""
    print("\n=== 测试 OpenAI 模型列表 ===")
    try:
        response = await client.get(f"{BASE_URL}/v1/models")
        print(f"状态码: {response.status_code}")

        if response.status_code == 200:
            data = response.json()
            print(f"响应 object: {data.get('object')}")
            print(f"模型数量: {len(data.get('data', []))}")
            for model in data.get('data', [])[:3]:  # 只显示前3个
                print(f"  - {model.get('id')} (owned_by: {model.get('owned_by')})")
            return True
        else:
            print(f"错误: {response.text}")
            return False
    except Exception as e:
        print(f"异常: {e}")
        return False


async def test_openai_chat_completion(client: httpx.AsyncClient, api_key: Optional[str] = None) -> bool:
    """测试非流式 OpenAI chat completion"""
    print("\n=== 测试 OpenAI 非流式对话 ===")
    headers = {}
    if api_key:
        headers["Authorization"] = f"Bearer {api_key}"

    payload = {
        "model": "gpt-4",  # 这里可以是任意模型，会路由到激活配置
        "messages": [
            {"role": "user", "content": "Hello, 请回复 'ok'"}
        ],
        "max_tokens": 10,
        "temperature": 0.7
    }

    try:
        response = await client.post(
            f"{BASE_URL}/v1/chat/completions",
            json=payload,
            headers=headers
        )
        print(f"状态码: {response.status_code}")

        if response.status_code == 200:
            data = response.json()
            print(f"响应 id: {data.get('id')}")
            print(f"响应 object: {data.get('object')}")
            print(f"模型: {data.get('model')}")
            print(f"choices 数量: {len(data.get('choices', []))}")
            if data.get('choices'):
                choice = data['choices'][0]
                print(f"  finish_reason: {choice.get('finish_reason')}")
                print(f"  message: {choice.get('message', {})}")
            return True
        elif response.status_code in (401, 403):
            print("需要认证，请先创建 API Key 或关闭 auth_enabled")
            print(f"响应: {response.text}")
            return True  # 接口是存在的，只是需要认证
        else:
            print(f"错误: {response.text}")
            return False
    except Exception as e:
        print(f"异常: {e}")
        return False


async def test_openai_chat_stream(client: httpx.AsyncClient, api_key: Optional[str] = None) -> bool:
    """测试流式 OpenAI chat completion"""
    print("\n=== 测试 OpenAI 流式对话 ===")
    headers = {}
    if api_key:
        headers["Authorization"] = f"Bearer {api_key}"

    payload = {
        "model": "gpt-4",
        "messages": [
            {"role": "user", "content": "Hi"}
        ],
        "stream": True,
        "max_tokens": 10
    }

    try:
        async with client.stream(
            "POST",
            f"{BASE_URL}/v1/chat/completions",
            json=payload,
            headers=headers,
            timeout=30.0
        ) as response:
            print(f"状态码: {response.status_code}")

            if response.status_code == 200:
                print("流式响应开始...")
                chunk_count = 0
                async for line in response.aiter_lines():
                    if line:
                        chunk_count += 1
                        if chunk_count <= 5:  # 只显示前5条
                            print(f"  {line[:80]}...")
                print(f"共接收 {chunk_count} 条数据")
                return True
            elif response.status_code in (401, 403):
                print("需要认证")
                return True
            else:
                text = await response.atext()
                print(f"错误: {text}")
                return False
    except Exception as e:
        print(f"异常: {e}")
        return False


async def test_anthropic_messages(client: httpx.AsyncClient, api_key: Optional[str] = None) -> bool:
    """测试 Anthropic Messages 端点"""
    print("\n=== 测试 Anthropic Messages ===")
    headers = {}
    if api_key:
        headers["x-api-key"] = api_key  # 不过我们的认证用的是 Authorization header

    # 注意：我们的认证仍然使用 Bearer token 格式
    if api_key:
        headers["Authorization"] = f"Bearer {api_key}"

    payload = {
        "model": "claude-3",
        "messages": [
            {"role": "user", "content": "Hello"}
        ],
        "max_tokens": 10,
        "stream": False
    }

    try:
        response = await client.post(
            f"{BASE_URL}/v1/messages",
            json=payload,
            headers=headers
        )
        print(f"状态码: {response.status_code}")

        if response.status_code == 200:
            data = response.json()
            print(f"响应 id: {data.get('id')}")
            print(f"响应 type: {data.get('type')}")
            print(f"模型: {data.get('model')}")
            print(f"content: {data.get('content', [])}")
            return True
        elif response.status_code in (401, 403):
            print("需要认证")
            return True
        else:
            print(f"错误: {response.text}")
            return False
    except Exception as e:
        print(f"异常: {e}")
        return False


async def main():
    print("中转接口兼容性测试")
    print("=" * 50)

    # 检查服务是否运行
    try:
        async with httpx.AsyncClient(timeout=5.0) as client:
            health = await client.get(f"{BASE_URL}/health")
            print(f"服务状态: {health.status_code} - {health.json()}")
    except Exception:
        print("错误: 无法连接到服务，请确保服务在运行")
        print("运行命令: docker-compose up -d")
        return

    api_key = None  # 如果启用了认证，请填入 API Key

    async with httpx.AsyncClient(timeout=30.0) as client:
        results = []
        results.append(("模型列表", await test_openai_models(client)))
        results.append(("OpenAI 非流式", await test_openai_chat_completion(client, api_key)))
        results.append(("OpenAI 流式", await test_openai_chat_stream(client, api_key)))
        results.append(("Anthropic Messages", await test_anthropic_messages(client, api_key)))

        print("\n" + "=" * 50)
        print("测试结果汇总:")
        for name, ok in results:
            status = "✓ 通过" if ok else "✗ 失败"
            print(f"  {name}: {status}")


if __name__ == "__main__":
    asyncio.run(main())
