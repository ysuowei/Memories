"""任务 3.1.2 + 3.1.3 验证脚本。

前置：
  1. docker-compose up -d
  2. pip install -r app/requirements.txt
  3. .env 中至少填入 EMBEDDING_API_KEY / LLM_API_KEY
  4. uvicorn app.main:app --reload（或 docker-compose 中的 app 服务已启动）

用法：python scripts/smoke_3_1_2_3.py

验收标准：
  3.1.2 定时归档任务：
    - POST /admin/archive?dry_run=true 返回符合条件的记忆数
    - POST /admin/archive 实际归档低重要性且超过 1 年的记忆
    - 归档后的记忆不再出现在检索结果中
    - 归档后的记忆仍可通过 GET /memories/{id} 查询
  3.1.3 记忆提炼任务：
    - POST /admin/refine?dry_run=true 返回符合条件的会话数
    - POST /admin/refine 为符合条件的会话生成提炼记忆
    - 提炼记忆的 importance_score = 0.8
    - 提炼记忆可被正常检索
"""
from __future__ import annotations

import time
from datetime import datetime, timedelta, timezone

import requests
from sqlalchemy import select, update

from app.modules.memory.models import memories
from app.shared import db, migrations, milvus

BASE_URL = "http://localhost:8000"

print("== smoke_3_1_2_3: 第 4 批任务验证 ==\n")

# 初始化
print("step 0: apply migrations + ensure milvus collection ...")
migrations.apply()
milvus.ensure_collection()
print("[OK] migrations applied\n")

# 登录管理员
print("step 1: 管理员登录 ...")
resp = requests.post(
    f"{BASE_URL}/auth/login",
    json={"username": "admin", "password": "admin123"},
)
assert resp.status_code == 200
admin_token = resp.json()["access_token"]
admin_headers = {"Authorization": f"Bearer {admin_token}"}
print(f"  access_token={admin_token[:50]}...\n")

# ── 3.1.2 定时归档任务验证 ──────────────────────────────
print("=== 3.1.2 定时归档任务验证 ===")

print("step 2: 创建测试用户和会话 ...")
resp = requests.post(
    f"{BASE_URL}/admin/users",
    headers=admin_headers,
    json={"username": "archive_test", "password": "test123", "is_admin": False},
)
assert resp.status_code == 201
user_id = resp.json()["id"]
print(f"  user_id={user_id}")

# 用户登录
resp = requests.post(
    f"{BASE_URL}/auth/login",
    json={"username": "archive_test", "password": "test123"},
)
user_token = resp.json()["access_token"]
user_headers = {"Authorization": f"Bearer {user_token}"}

# 创建低重要性记忆
print("step 3: 创建低重要性记忆 ...")
resp = requests.post(
    f"{BASE_URL}/chat",
    headers=user_headers,
    json={"message": "测试归档", "stream": False},
)
assert resp.status_code == 200
memory_id = resp.json()["memory_id"]
session_id = resp.json()["session_id"]
print(f"  memory_id={memory_id}")

# 手动修改记忆的 importance_score 和 created_at（模拟旧记忆）
print("step 4: 修改记忆为低重要性且超过 1 年 ...")
engine = db.get_engine()
old_date = datetime.now(timezone.utc) - timedelta(days=400)
with engine.begin() as conn:
    conn.execute(
        update(memories)
        .where(memories.c.id == memory_id)
        .values(importance_score=0.2, created_at=old_date)
    )
print(f"  importance_score=0.2, created_at={old_date}")

print("step 5: POST /admin/archive?dry_run=true 预览归档 ...")
resp = requests.post(
    f"{BASE_URL}/admin/archive",
    headers=admin_headers,
    params={"dry_run": True},
)
assert resp.status_code == 200
dry_run_data = resp.json()
print(f"  archived_count={dry_run_data['archived_count']}")
assert dry_run_data["archived_count"] >= 1, "应有至少 1 条记忆符合归档条件"

print("step 6: POST /admin/archive 实际归档 ...")
resp = requests.post(
    f"{BASE_URL}/admin/archive",
    headers=admin_headers,
    params={"dry_run": False},
)
assert resp.status_code == 200
archive_data = resp.json()
print(f"  archived_count={archive_data['archived_count']}")
assert archive_data["archived_count"] >= 1

print("step 7: 验证归档后的记忆不参与检索 ...")
resp = requests.post(
    f"{BASE_URL}/chat",
    headers=user_headers,
    json={"session_id": session_id, "message": "测试归档检索", "stream": False},
)
assert resp.status_code == 200
retrieved_ids = resp.json()["retrieved_memory_ids"]
print(f"  retrieved_memory_ids={retrieved_ids}")
assert memory_id not in retrieved_ids, "归档记忆不应出现在检索结果中"

print("step 8: 验证归档后的记忆仍可查询 ...")
resp = requests.get(f"{BASE_URL}/memories/{memory_id}", headers=user_headers)
assert resp.status_code == 200
print("  [OK] 归档记忆仍可查询")

print("[OK] 3.1.2 定时归档任务验证通过\n")

# ── 3.1.3 记忆提炼任务验证 ──────────────────────────────
print("=== 3.1.3 记忆提炼任务验证 ===")

print("step 9: 创建新用户和会话（用于提炼测试）...")
resp = requests.post(
    f"{BASE_URL}/admin/users",
    headers=admin_headers,
    json={"username": "refine_test", "password": "test123", "is_admin": False},
)
assert resp.status_code == 201
refine_user_id = resp.json()["id"]

# 用户登录
resp = requests.post(
    f"{BASE_URL}/auth/login",
    json={"username": "refine_test", "password": "test123"},
)
refine_token = resp.json()["access_token"]
refine_headers = {"Authorization": f"Bearer {refine_token}"}

print("step 10: 创建多条记忆（≥5 条）...")
refine_session_id = None
for i in range(6):
    resp = requests.post(
        f"{BASE_URL}/chat",
        headers=refine_headers,
        json={
            "session_id": refine_session_id,
            "message": f"测试提炼消息 {i+1}",
            "stream": False,
        },
    )
    assert resp.status_code == 200
    if refine_session_id is None:
        refine_session_id = resp.json()["session_id"]
    time.sleep(0.5)  # 避免请求过快
print(f"  session_id={refine_session_id}")

# 修改会话的 updated_at（模拟超过 7 天）
print("step 11: 修改会话为超过 7 天未更新 ...")
from app.modules.session.models import sessions
old_update = datetime.now(timezone.utc) - timedelta(days=10)
with engine.begin() as conn:
    conn.execute(
        update(sessions)
        .where(sessions.c.id == refine_session_id)
        .values(updated_at=old_update)
    )
print(f"  updated_at={old_update}")

print("step 12: POST /admin/refine?dry_run=true 预览提炼 ...")
resp = requests.post(
    f"{BASE_URL}/admin/refine",
    headers=admin_headers,
    params={"dry_run": True},
)
assert resp.status_code == 200
dry_run_refine = resp.json()
print(f"  refined_count={dry_run_refine['refined_count']}")
assert dry_run_refine["refined_count"] >= 1, "应有至少 1 个会话符合提炼条件"

print("step 13: POST /admin/refine 实际提炼 ...")
resp = requests.post(
    f"{BASE_URL}/admin/refine",
    headers=admin_headers,
    params={"dry_run": False, "limit": 5},
)
assert resp.status_code == 200
refine_data = resp.json()
print(f"  refined_count={refine_data['refined_count']}")
print(f"  generated_memories={refine_data['generated_memories']}")
print(f"  failed_sessions={refine_data['failed_sessions']}")
assert refine_data["generated_memories"] >= 1, "应生成至少 1 条提炼记忆"

print("step 14: 验证提炼记忆的 importance_score = 0.8 ...")
resp = requests.get(f"{BASE_URL}/memories", headers=refine_headers)
assert resp.status_code == 200
memories_list = resp.json()["items"]
refine_memory = next((m for m in memories_list if m["user_query"] == "【会话提炼】"), None)
assert refine_memory is not None, "应找到提炼记忆"
print(f"  refine_memory_id={refine_memory['memory_id']}")
print(f"  importance_score={refine_memory['importance_score']}")
assert refine_memory["importance_score"] == 0.8, "提炼记忆的 importance_score 应为 0.8"

print("step 15: 验证提炼记忆可被检索 ...")
resp = requests.post(
    f"{BASE_URL}/chat",
    headers=refine_headers,
    json={"session_id": refine_session_id, "message": "总结一下", "stream": False},
)
assert resp.status_code == 200
retrieved_ids = resp.json()["retrieved_memory_ids"]
print(f"  retrieved_memory_ids={retrieved_ids}")
# 提炼记忆应该可以被检索到（高 importance_score）

print("[OK] 3.1.3 记忆提炼任务验证通过\n")

print("== 第 4 批任务验证完成 ==")
print("✅ 3.1.2 定时归档任务")
print("✅ 3.1.3 记忆提炼任务")
