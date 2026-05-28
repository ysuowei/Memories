"""任务 3.2.1 + 3.2.2 + 3.2.3 验证脚本。

前置：
  1. docker-compose up -d
  2. pip install -r app/requirements.txt
  3. .env 中至少填入 EMBEDDING_API_KEY
  4. uvicorn app.main:app --reload（或 docker-compose 中的 app 服务已启动）

用法：python scripts/smoke_3_2.py

验收标准：
  3.2.1 记忆 CRUD API：
    - GET /memories 返回当前用户的记忆列表（分页）
    - GET /memories/{id} 返回记忆详情，非本人记忆返回 404
    - PUT /memories/{id} 更新 importance_score
    - DELETE /memories/{id} 删除记忆
    - 所有接口缺少 X-User-ID 返回 401
  3.2.2 记忆搜索与过滤：
    - GET /memories?keyword=Python 返回包含"Python"的记忆
    - GET /memories?session_id={id} 只返回该会话的记忆
    - GET /memories?min_importance=0.7 只返回高重要性记忆
  3.2.3 记忆导出：
    - GET /memories/export?format=json 返回 JSON 文件
    - GET /memories/export?format=csv 返回 CSV 文件
"""
from __future__ import annotations

import uuid

import requests
from sqlalchemy import insert, select

from app.modules.session.models import users
from app.shared import db, migrations, milvus

BASE_URL = "http://localhost:8000"

print("== smoke_3_2: 第 2 批任务验证 ==\n")

# 初始化
print("step 0: apply migrations + ensure milvus collection ...")
migrations.apply()
milvus.ensure_collection()

# 创建测试用户
user_id = uuid.uuid4()
username = f"smoke_3_2_{user_id.hex[:8]}"
engine = db.get_engine()
with engine.begin() as conn:
    conn.execute(insert(users).values(id=user_id, username=username))
    row = conn.execute(select(users).where(users.c.id == user_id)).one()
print(f"[OK] user created: id={row.id} username={row.username}\n")

headers = {"X-User-ID": str(user_id)}

# ── 3.2.1 记忆 CRUD API 验证 ──────────────────────────────
print("=== 3.2.1 记忆 CRUD API 验证 ===")

print("step 1: 创建测试记忆（通过 /chat）...")
resp = requests.post(
    f"{BASE_URL}/chat",
    json={
        "user_id": str(user_id),
        "session_id": None,
        "message": "我叫张三，今年 25 岁，喜欢 Python 编程",
        "stream": False,
    },
)
assert resp.status_code == 200, f"chat failed: {resp.text}"
chat_data = resp.json()
session_id = chat_data["session_id"]
memory_id = chat_data["memory_id"]
print(f"  session_id={session_id}")
print(f"  memory_id={memory_id}")

print("step 2: GET /memories 列表查询 ...")
resp = requests.get(f"{BASE_URL}/memories", headers=headers)
assert resp.status_code == 200, f"list failed: {resp.text}"
list_data = resp.json()
print(f"  total={list_data['total']}")
print(f"  items_count={len(list_data['items'])}")
assert list_data["total"] >= 1, "列表应包含至少 1 条记忆"

print("step 3: GET /memories/{id} 详情查询 ...")
resp = requests.get(f"{BASE_URL}/memories/{memory_id}", headers=headers)
assert resp.status_code == 200, f"get failed: {resp.text}"
detail_data = resp.json()
print(f"  memory_id={detail_data['memory_id']}")
print(f"  user_query={detail_data['user_query'][:50]}")
assert detail_data["memory_id"] == memory_id

print("step 4: GET /memories/{id} 非本人记忆返回 404 ...")
other_user_id = uuid.uuid4()
other_headers = {"X-User-ID": str(other_user_id)}
resp = requests.get(f"{BASE_URL}/memories/{memory_id}", headers=other_headers)
assert resp.status_code == 404, "非本人记忆应返回 404"
print("  [OK] 返回 404")

print("step 5: PUT /memories/{id} 更新 importance_score ...")
resp = requests.put(
    f"{BASE_URL}/memories/{memory_id}",
    headers=headers,
    json={"importance_score": 0.9},
)
assert resp.status_code == 200, f"update failed: {resp.text}"
updated_data = resp.json()
print(f"  new importance_score={updated_data['importance_score']}")
assert updated_data["importance_score"] == 0.9

print("step 6: 缺少 X-User-ID 返回 401 ...")
resp = requests.get(f"{BASE_URL}/memories")
assert resp.status_code == 401, "缺少 X-User-ID 应返回 401"
print("  [OK] 返回 401")

print("[OK] 3.2.1 记忆 CRUD API 验证通过\n")

# ── 3.2.2 记忆搜索与过滤验证 ──────────────────────────────
print("=== 3.2.2 记忆搜索与过滤验证 ===")

print("step 7: 创建更多测试记忆 ...")
for i in range(3):
    requests.post(
        f"{BASE_URL}/chat",
        json={
            "user_id": str(user_id),
            "session_id": session_id,
            "message": f"测试记忆 {i+1}",
            "stream": False,
        },
    )
print("  [OK] 创建 3 条额外记忆")

print("step 8: GET /memories?keyword=Python 关键词搜索 ...")
resp = requests.get(f"{BASE_URL}/memories", headers=headers, params={"keyword": "Python"})
assert resp.status_code == 200
keyword_data = resp.json()
print(f"  匹配记忆数: {keyword_data['total']}")
assert keyword_data["total"] >= 1, "应匹配到包含 Python 的记忆"

print("step 9: GET /memories?session_id={id} 按会话过滤 ...")
resp = requests.get(f"{BASE_URL}/memories", headers=headers, params={"session_id": session_id})
assert resp.status_code == 200
session_data = resp.json()
print(f"  该会话记忆数: {session_data['total']}")
assert session_data["total"] >= 4, "该会话应有至少 4 条记忆"

print("step 10: GET /memories?min_importance=0.7 按重要性过滤 ...")
resp = requests.get(f"{BASE_URL}/memories", headers=headers, params={"min_importance": 0.7})
assert resp.status_code == 200
importance_data = resp.json()
print(f"  高重要性记忆数: {importance_data['total']}")
assert importance_data["total"] >= 1, "应有至少 1 条高重要性记忆（刚更新的）"

print("[OK] 3.2.2 记忆搜索与过滤验证通过\n")

# ── 3.2.3 记忆导出验证 ──────────────────────────────────
print("=== 3.2.3 记忆导出验证 ===")

print("step 11: GET /memories/export?format=json 导出 JSON ...")
resp = requests.get(f"{BASE_URL}/memories/export", headers=headers, params={"format": "json"})
assert resp.status_code == 200
assert "application/json" in resp.headers.get("Content-Type", "")
assert "attachment" in resp.headers.get("Content-Disposition", "")
json_content = resp.json()
print(f"  导出记忆数: {len(json_content)}")
assert len(json_content) >= 4, "导出应包含至少 4 条记忆"

print("step 12: GET /memories/export?format=csv 导出 CSV ...")
resp = requests.get(f"{BASE_URL}/memories/export", headers=headers, params={"format": "csv"})
assert resp.status_code == 200
assert "text/csv" in resp.headers.get("Content-Type", "")
assert "attachment" in resp.headers.get("Content-Disposition", "")
csv_content = resp.text
csv_lines = csv_content.strip().split("\n")
print(f"  CSV 行数（含表头）: {len(csv_lines)}")
assert len(csv_lines) >= 5, "CSV 应包含表头 + 至少 4 条记忆"

print("[OK] 3.2.3 记忆导出验证通过\n")

# ── 删除测试（放在最后，避免影响其他测试）──────────────
print("step 13: DELETE /memories/{id} 删除记忆 ...")
resp = requests.delete(f"{BASE_URL}/memories/{memory_id}", headers=headers)
assert resp.status_code == 200
print("  [OK] 删除成功")

print("step 14: 验证删除后无法查询 ...")
resp = requests.get(f"{BASE_URL}/memories/{memory_id}", headers=headers)
assert resp.status_code == 404, "删除后应返回 404"
print("  [OK] 返回 404")

print("\n== 第 2 批任务验证完成 ==")
print("✅ 3.2.1 记忆 CRUD API")
print("✅ 3.2.2 记忆搜索与过滤")
print("✅ 3.2.3 记忆导出")
