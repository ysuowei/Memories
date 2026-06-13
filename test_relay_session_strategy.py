"""测试中转接口的会话 ID 策略。

测试场景：
1. 未配置 default_session_id，客户端未传 session_id → 使用自动创建的固定默认会话
2. 配置了 default_session_id，客户端未传 session_id → 使用配置的会话
3. 客户端传入 session_id → 直接使用客户端传入的

前置条件：
- 后端服务运行在 http://localhost:8000
- 已创建测试用户并生成 API Key
"""
import requests
import uuid

BASE_URL = "http://localhost:8000"

def login_as_admin():
    """管理员登录获取 JWT token"""
    resp = requests.post(f"{BASE_URL}/auth/login", json={
        "username": "admin",
        "password": "admin123"
    })
    resp.raise_for_status()
    return resp.json()["access_token"]

def get_relay_settings(token):
    """获取中转设置"""
    resp = requests.get(f"{BASE_URL}/admin/relay-settings", headers={
        "Authorization": f"Bearer {token}"
    })
    resp.raise_for_status()
    return resp.json()

def update_relay_settings(token, updates):
    """更新中转设置"""
    resp = requests.put(f"{BASE_URL}/admin/relay-settings", json=updates, headers={
        "Authorization": f"Bearer {token}"
    })
    resp.raise_for_status()
    return resp.json()

def create_test_session(token, user_id):
    """创建测试会话"""
    resp = requests.post(f"{BASE_URL}/sessions", json={
        "user_id": user_id
    }, headers={
        "Authorization": f"Bearer {token}"
    })
    resp.raise_for_status()
    return resp.json()["session_id"]

def call_relay_api(api_key, session_id=None):
    """调用中转接口"""
    payload = {
        "model": "Qwen/Qwen2.5-7B-Instruct",
        "messages": [{"role": "user", "content": f"测试消息 {uuid.uuid4().hex[:8]}"}]
    }
    if session_id:
        payload["session_id"] = session_id

    resp = requests.post(f"{BASE_URL}/v1/chat/completions", json=payload, headers={
        "Authorization": f"Bearer {api_key}"
    })
    resp.raise_for_status()
    return resp.json()

def get_memories(token, user_id, session_id):
    """获取指定会话的记忆"""
    resp = requests.get(f"{BASE_URL}/memories", params={
        "session_id": session_id
    }, headers={
        "Authorization": f"Bearer {token}"
    })
    resp.raise_for_status()
    return resp.json()

def main():
    print("=" * 60)
    print("中转接口会话 ID 策略测试")
    print("=" * 60)

    # 1. 管理员登录
    print("\n[1] 管理员登录...")
    admin_token = login_as_admin()
    print("✓ 登录成功")

    # 2. 获取当前设置
    print("\n[2] 获取当前中转设置...")
    settings = get_relay_settings(admin_token)
    print(f"✓ 当前设置: {settings['settings']}")

    # 3. 获取 API Key（假设已存在）
    api_keys = settings.get("api_keys", [])
    if not api_keys:
        print("✗ 没有可用的 API Key，请先在管理界面创建")
        return

    test_key = None
    for key in api_keys:
        if key.get("enabled"):
            test_key = f"sk-relay-{key['key_prefix']}"  # 需要完整 key
            user_id = key['user_id']
            print(f"✓ 使用 API Key: {key['key_prefix']}... (user: {key['username']})")
            break

    if not test_key:
        print("✗ 注意：需要使用完整的 API Key（包含私钥部分）")
        print("   请从管理界面重新生成一个 Key 用于测试")
        return

    # 4. 测试场景 1：未配置 default_session_id
    print("\n[场景 1] 未配置 default_session_id，客户端未传 session_id")
    print("清空 default_session_id...")
    update_relay_settings(admin_token, {"default_session_id": None})

    print("调用中转接口（不传 session_id）...")
    try:
        result1 = call_relay_api(test_key)
        print(f"✓ 调用成功，响应: {result1.get('choices', [{}])[0].get('message', {}).get('content', '')[:50]}...")
    except Exception as e:
        print(f"✗ 调用失败: {e}")

    # 5. 测试场景 2：配置 default_session_id
    print("\n[场景 2] 配置 default_session_id")
    print("创建测试会话...")
    test_session_id = create_test_session(admin_token, user_id)
    print(f"✓ 测试会话 ID: {test_session_id}")

    print("设置为默认会话...")
    update_relay_settings(admin_token, {"default_session_id": test_session_id})

    print("调用中转接口（不传 session_id，应使用配置的默认会话）...")
    try:
        result2 = call_relay_api(test_key)
        print(f"✓ 调用成功")
    except Exception as e:
        print(f"✗ 调用失败: {e}")

    # 6. 测试场景 3：客户端传入 session_id
    print("\n[场景 3] 客户端传入自定义 session_id")
    custom_session_id = create_test_session(admin_token, user_id)
    print(f"✓ 自定义会话 ID: {custom_session_id}")

    print("调用中转接口（传入自定义 session_id）...")
    try:
        result3 = call_relay_api(test_key, session_id=custom_session_id)
        print(f"✓ 调用成功")
    except Exception as e:
        print(f"✗ 调用失败: {e}")

    # 7. 恢复设置
    print("\n[7] 恢复原始设置...")
    original_default = settings['settings'].get('default_session_id')
    update_relay_settings(admin_token, {"default_session_id": original_default})
    print("✓ 已恢复")

    print("\n" + "=" * 60)
    print("测试完成")
    print("=" * 60)

if __name__ == "__main__":
    main()
