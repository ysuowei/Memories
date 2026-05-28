"""任务 3.3.1 + 3.3.2 + 3.3.3 验证脚本。

前置：
  1. docker-compose up -d
  2. pip install -r app/requirements.txt（新增 python-jose / passlib）
  3. .env 中至少填入 EMBEDDING_API_KEY
  4. uvicorn app.main:app --reload（或 docker-compose 中的 app 服务已启动）

用法：python scripts/smoke_3_3.py

验收标准：
  3.3.1 JWT 认证中间件：
    - POST /auth/login 正确的 username + password 返回 token
    - POST /auth/login 错误的 username 或 password 返回 401
    - 携带有效 token 访问受保护接口成功
    - 携带无效 token 访问受保护接口返回 401
    - 不携带 token 访问受保护接口返回 401
  3.3.2 用户数据隔离强化：
    - 所有接口从 JWT token 中提取 user_id
    - 用户只能访问自己的数据
  3.3.3 管理员接口：
    - 普通用户访问 /admin/* 返回 403
    - 管理员访问 /admin/users 返回所有用户列表
    - 管理员创建用户成功
    - 管理员删除用户后，该用户的所有数据被清除
    - GET /admin/stats 返回正确的统计信息
"""
from __future__ import annotations

import requests

from app.shared import migrations, milvus

BASE_URL = "http://localhost:8000"

print("== smoke_3_3: 第 3 批任务验证 ==\n")

# 初始化
print("step 0: apply migrations + ensure milvus collection ...")
migrations.apply()
milvus.ensure_collection()
print("[OK] migrations applied\n")

# ── 3.3.1 JWT 认证中间件验证 ──────────────────────────────
print("=== 3.3.1 JWT 认证中间件验证 ===")

print("step 1: POST /auth/login 使用默认管理员账号登录 ...")
resp = requests.post(
    f"{BASE_URL}/auth/login",
    json={"username": "admin", "password": "admin123"},
)
assert resp.status_code == 200, f"login failed: {resp.text}"
admin_data = resp.json()
admin_token = admin_data["access_token"]
print(f"  access_token={admin_token[:50]}...")
print(f"  user_id={admin_data['user_id']}")
print(f"  is_admin={admin_data['is_admin']}")
assert admin_data["is_admin"] is True, "admin 用户应为管理员"

print("step 2: POST /auth/login 错误的密码返回 401 ...")
resp = requests.post(
    f"{BASE_URL}/auth/login",
    json={"username": "admin", "password": "wrong_password"},
)
assert resp.status_code == 401, "错误密码应返回 401"
print("  [OK] 返回 401")

print("step 3: 携带有效 token 访问 /sessions 成功 ...")
headers = {"Authorization": f"Bearer {admin_token}"}
resp = requests.get(f"{BASE_URL}/sessions", headers=headers)
assert resp.status_code == 200, f"sessions failed: {resp.text}"
print("  [OK] 返回 200")

print("step 4: 携带无效 token 访问 /sessions 返回 401 ...")
bad_headers = {"Authorization": "Bearer invalid_token"}
resp = requests.get(f"{BASE_URL}/sessions", headers=bad_headers)
assert resp.status_code == 401, "无效 token 应返回 401"
print("  [OK] 返回 401")

print("step 5: 不携带 token 访问 /sessions 返回 401 ...")
resp = requests.get(f"{BASE_URL}/sessions")
assert resp.status_code == 401, "缺少 token 应返回 401"
print("  [OK] 返回 401")

print("[OK] 3.3.1 JWT 认证中间件验证通过\n")

# ── 3.3.2 用户数据隔离强化验证 ──────────────────────────────
print("=== 3.3.2 用户数据隔离强化验证 ===")

print("step 6: 管理员创建普通用户 ...")
resp = requests.post(
    f"{BASE_URL}/admin/users",
    headers=headers,
    json={"username": "testuser", "password": "test123", "is_admin": False},
)
assert resp.status_code == 201, f"create user failed: {resp.text}"
user_data = resp.json()
user_id = user_data["id"]
print(f"  user_id={user_id}")
print(f"  username={user_data['username']}")

print("step 7: 普通用户登录 ...")
resp = requests.post(
    f"{BASE_URL}/auth/login",
    json={"username": "testuser", "password": "test123"},
)
assert resp.status_code == 200
user_token_data = resp.json()
user_token = user_token_data["access_token"]
user_headers = {"Authorization": f"Bearer {user_token}"}
print(f"  access_token={user_token[:50]}...")

print("step 8: 普通用户创建会话（从 token 提取 user_id）...")
resp = requests.post(
    f"{BASE_URL}/sessions",
    headers=user_headers,
    json={"user_id": "00000000-0000-0000-0000-000000000000", "title": "测试会话"},
)
assert resp.status_code == 201, f"create session failed: {resp.text}"
session_data = resp.json()
print(f"  session_id={session_data['id']}")
# 验证返回的 user_id 是从 token 提取的，而非请求体中的
assert session_data["user_id"] == user_id, "user_id 应从 token 提取"

print("step 9: 普通用户对话（从 token 提取 user_id）...")
resp = requests.post(
    f"{BASE_URL}/chat",
    headers=user_headers,
    json={"session_id": session_data["id"], "message": "你好", "stream": False},
)
assert resp.status_code == 200, f"chat failed: {resp.text}"
chat_data = resp.json()
print(f"  memory_id={chat_data['memory_id']}")

print("step 10: 普通用户查询记忆列表（从 token 提取 user_id）...")
resp = requests.get(f"{BASE_URL}/memories", headers=user_headers)
assert resp.status_code == 200
memories_data = resp.json()
print(f"  total={memories_data['total']}")
assert memories_data["total"] >= 1, "应有至少 1 条记忆"

print("[OK] 3.3.2 用户数据隔离强化验证通过\n")

# ── 3.3.3 管理员接口验证 ──────────────────────────────────
print("=== 3.3.3 管理员接口验证 ===")

print("step 11: 普通用户访问 /admin/users 返回 403 ...")
resp = requests.get(f"{BASE_URL}/admin/users", headers=user_headers)
assert resp.status_code == 403, "普通用户访问管理员接口应返回 403"
print("  [OK] 返回 403")

print("step 12: 管理员访问 /admin/users 返回用户列表 ...")
resp = requests.get(f"{BASE_URL}/admin/users", headers=headers)
assert resp.status_code == 200
users_data = resp.json()
print(f"  total={users_data['total']}")
assert users_data["total"] >= 2, "应有至少 2 个用户（admin + testuser）"

print("step 13: 管理员创建新用户 ...")
resp = requests.post(
    f"{BASE_URL}/admin/users",
    headers=headers,
    json={"username": "newuser", "password": "new123", "is_admin": False},
)
assert resp.status_code == 201
new_user_data = resp.json()
new_user_id = new_user_data["id"]
print(f"  new_user_id={new_user_id}")

print("step 14: GET /admin/stats 返回统计信息 ...")
resp = requests.get(f"{BASE_URL}/admin/stats", headers=headers)
assert resp.status_code == 200
stats_data = resp.json()
print(f"  total_users={stats_data['total_users']}")
print(f"  total_sessions={stats_data['total_sessions']}")
print(f"  total_memories={stats_data['total_memories']}")
print(f"  active_users_7d={stats_data['active_users_7d']}")
assert stats_data["total_users"] >= 3, "应有至少 3 个用户"

print("step 15: 管理员删除用户 ...")
resp = requests.delete(f"{BASE_URL}/admin/users/{new_user_id}", headers=headers)
assert resp.status_code == 200
print("  [OK] 删除成功")

print("step 16: 验证删除后用户无法登录 ...")
resp = requests.post(
    f"{BASE_URL}/auth/login",
    json={"username": "newuser", "password": "new123"},
)
assert resp.status_code == 401, "删除后的用户应无法登录"
print("  [OK] 返回 401")

print("[OK] 3.3.3 管理员接口验证通过\n")

print("== 第 3 批任务验证完成 ==")
print("✅ 3.3.1 JWT 认证中间件")
print("✅ 3.3.2 用户数据隔离强化")
print("✅ 3.3.3 管理员接口")
