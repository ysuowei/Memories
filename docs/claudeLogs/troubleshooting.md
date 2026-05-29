# 问题排查与优化 - AI Agent 高相关记忆系统

> 本文档汇总已知问题、常见错误、优化方向和调试技巧

---

## ✅ 已知问题（已修复）

### 1. 前后端对齐问题

| 问题 | 根因 | 修复方案 | 状态 |
|---|---|---|---|
| **422 Unprocessable Entity** | 前端用 query string 传参，后端期望 JSON body；字段名不一致（`user_query` vs `message`） | 修改前端 4 个文件，对齐后端 schema + SSE 帧格式 | ✅ 已修复 |
| **嵌入 API 错误** | `.env` 中 `EMBEDDING_API_BASE_URL` 缺少 `/v1` 路径，请求到 Web UI 而非 API | 修改为 `http://111.229.22.125:3001/v1` | ✅ 已修复 |
| **SSE 帧解析错误** | 前端按 `data.type` 解析，后端用 `event: delta/meta/done` | 修改前端解析逻辑，使用 `event.event` 字段 | ✅ 已修复 |

**详细修复记录**：[docs/claudeLogs/frontend-backend-alignment-fixes.md](frontend-backend-alignment-fixes.md)

---

### 2. 设计文档已知瑕疵

设计文档示例代码中存在以下不可照搬的问题：

1. **错误的时间戳获取**：使用 `torch.cuda.Event().elapsed_time()`（CUDA 计时 API），应改为 `datetime.utcnow().isoformat()`
2. **缺少 user_id / session_id 字段**：示例未写入 Milvus 过滤字段，实际必须包含
3. **返回值错误**：`Document` 对象无 `id` 字段，需从 `add_documents` 返回值获取
4. **未写 PostgreSQL**：示例只演示 Milvus，实际需双写
5. **重排序未应用阈值**：示例只截断 `top_k`，未按 `score > 0.6` 过滤

**处理原则**：遇到与文档不一致的现实约束，以工程合理性为准。

---

## ❌ 常见错误

### 1. 认证相关

#### 401 Unauthorized

**症状**：
```json
{
  "detail": "Invalid token"
}
```

**可能原因**：
- Token 过期（30 天有效期）
- Token 格式错误
- JWT 密钥不匹配（后端修改了 `JWT_SECRET_KEY`）

**解决方案**：
```bash
# 1. 重新登录获取新 token
curl -X POST http://localhost:8000/auth/login \
  -H "Content-Type: application/json" \
  -d '{"username": "admin", "password": "admin123"}'

# 2. 检查 token 是否正确存储
# 前端：localStorage.getItem('token')
# 后端：检查 Authorization header

# 3. 验证 JWT 密钥一致性
docker exec agents-app env | grep JWT_SECRET_KEY
```

---

#### 403 Forbidden

**症状**：
```json
{
  "detail": "Admin access required"
}
```

**可能原因**：
- 普通用户访问管理员接口（`/admin/*`）
- Token 中 `is_admin=false`

**解决方案**：
```bash
# 使用管理员账号登录
curl -X POST http://localhost:8000/auth/login \
  -H "Content-Type: application/json" \
  -d '{"username": "admin", "password": "admin123"}'
```

---

### 2. 请求参数错误

#### 422 Unprocessable Entity

**症状**：
```json
{
  "detail": [
    {
      "loc": ["body", "message"],
      "msg": "field required",
      "type": "value_error.missing"
    }
  ]
}
```

**可能原因**：
- 请求体缺少必填字段
- 字段类型错误（如：字符串传了数字）
- 字段名拼写错误

**解决方案**：
```bash
# 查看 API 文档确认字段要求
open http://localhost:8000/docs

# 检查请求体格式
curl -X POST http://localhost:8000/chat \
  -H "Content-Type: application/json" \
  -H "Authorization: Bearer <token>" \
  -d '{
    "session_id": "123e4567-e89b-12d3-a456-426614174000",
    "message": "你好",
    "stream": true
  }'
```

---

### 3. 后端服务错误

#### 500 Internal Server Error

**症状**：
```json
{
  "detail": "Internal server error"
}
```

**可能原因**：
- 数据库连接失败（PostgreSQL / Redis / Milvus）
- 远程 API 调用失败（嵌入 / 重排 / LLM）
- 代码逻辑错误（空指针 / 类型错误）

**解决方案**：
```bash
# 1. 查看后端日志
docker logs agents-app --tail 100

# 2. 检查数据库连接
docker exec agents-postgres pg_isready -U postgres
docker exec agents-redis redis-cli ping
curl http://localhost:19530/healthz

# 3. 检查远程 API 配置
docker exec agents-app env | grep API_BASE_URL
docker exec agents-app env | grep API_KEY

# 4. 手动测试远程 API
curl -X POST http://111.229.22.125:3001/v1/embeddings \
  -H "Content-Type: application/json" \
  -H "Authorization: Bearer <API_KEY>" \
  -d '{"input": "测试文本", "model": "text-embedding-v4"}'
```

---

### 4. SSE 连接问题

#### SSE 连接中断

**症状**：
- 前端显示"连接中断，请重试"
- 消息生成到一半停止

**可能原因**：
- 网络超时（默认 60 秒）
- LLM API 超时
- 后端异常退出

**解决方案**：
```bash
# 1. 检查后端日志
docker logs agents-app --tail 100 | grep ERROR

# 2. 增加超时时间
# 修改 .env
LLM_TIMEOUT_SECONDS=120

# 3. 重启后端
docker-compose restart app

# 4. 前端重试机制
# useChatSession.ts 中已实现 handleRetry()
```

---

#### SSE 帧解析错误

**症状**：
- 前端控制台报错："解析 SSE 消息失败"
- 消息无法正常显示

**可能原因**：
- 后端 SSE 帧格式错误
- 前端解析逻辑错误

**解决方案**：
```bash
# 1. 检查后端 SSE 帧格式
# 正确格式：
event: delta
data: {"text":"你"}

event: meta
data: {"session_id":"...","memory_id":"..."}

event: done
data: {}

# 2. 检查前端解析逻辑
# useChatSession.ts 中的 handleSSEMessage()
const eventType = event.event || 'message';
const data = JSON.parse(event.data);
```

---

## 🔍 调试技巧

### 1. 查看日志

```bash
# 后端日志（实时）
docker logs agents-app --tail 50 -f

# 前端日志（实时）
docker logs agents-admin-web --tail 50 -f

# 过滤错误日志
docker logs agents-app | grep ERROR

# 过滤特定关键词
docker logs agents-app | grep "Milvus"
```

---

### 2. 验证脚本

```bash
# 服务可达性验证
bash scripts/verify_services.sh

# JWT 认证 + 数据隔离验证
python scripts/smoke_3_3.py
```

---

### 3. API 文档

```bash
# 打开 FastAPI 自动生成的 API 文档
open http://localhost:8000/docs

# 在文档中可以：
# - 查看所有接口定义
# - 查看请求/响应 schema
# - 直接测试接口（Try it out）
```

---

### 4. 数据库查询

```bash
# PostgreSQL
docker exec -it agents-postgres psql -U postgres agent_memory

# 查看用户列表
SELECT id, username, is_admin FROM users;

# 查看会话列表
SELECT id, user_id, title, created_at FROM sessions ORDER BY created_at DESC LIMIT 10;

# 查看记忆列表
SELECT id, user_query, ai_response, importance_score, created_at 
FROM memories 
ORDER BY created_at DESC 
LIMIT 10;

# 统计数据
SELECT 
  (SELECT COUNT(*) FROM users) AS user_count,
  (SELECT COUNT(*) FROM sessions) AS session_count,
  (SELECT COUNT(*) FROM memories) AS memory_count;
```

```bash
# Redis
docker exec -it agents-redis redis-cli

# 查看所有键
KEYS *

# 查看短期记忆缓存
GET recent:user_id:session_id

# 查看嵌入缓存
KEYS embed:*

# 查看内存使用
INFO memory

# 查看键数量
DBSIZE
```

---

### 5. Milvus 查询

```bash
# 使用 Python 客户端
docker exec -it agents-app python

>>> from pymilvus import connections, Collection
>>> connections.connect(host="milvus", port="19530")
>>> collection = Collection("agent_memories")
>>> collection.num_entities
1234  # 向量数量

>>> # 查询示例
>>> collection.query(
...     expr="user_id == '123e4567-e89b-12d3-a456-426614174000'",
...     output_fields=["memory_id", "session_id"],
...     limit=10
... )
```

---

## 📈 性能优化方向

### 第四阶段优化（任务 4.1）

#### 1. 向量索引升级

```python
# 当前配置（IVF_FLAT）
index = {
    "index_type": "IVF_FLAT",
    "metric_type": "COSINE",
    "params": {"nlist": 128}
}

# 优化后（HNSW）
index = {
    "index_type": "HNSW",
    "metric_type": "COSINE",
    "params": {"M": 16, "efConstruction": 200}
}
```

**收益**：
- 检索速度提升 5-10 倍（50ms → 5-10ms）
- 适合大规模数据（> 100 万条）

---

#### 2. 向量量化

```python
# Float32 → Int8 量化
# 存储减少 75%（1024 * 4 bytes → 1024 * 1 byte）
# 检索速度提升 2-3 倍
```

**收益**：
- 存储成本降低 75%
- 内存占用降低 75%
- 检索速度提升 2-3 倍

---

#### 3. 查询结果缓存

```python
# Redis 缓存检索结果
key = f"retrieval:{user_id}:{session_id}:{sha256(query)}"
value = JSON([检索结果])
TTL = 300 秒（5 分钟）
```

**收益**：
- 相同查询直接返回缓存（延迟 < 10ms）
- 减少 Milvus 查询压力

---

#### 4. 动态上下文窗口

```python
# 根据 token 预算动态调整注入记忆数量
def dynamic_context_window(query: str, memories: list, max_tokens: int = 4096):
    current_tokens = count_tokens(query)
    selected_memories = []
    
    for m in memories:
        memory_tokens = count_tokens(m.user_query + m.ai_response)
        if current_tokens + memory_tokens > max_tokens:
            break
        selected_memories.append(m)
        current_tokens += memory_tokens
    
    return selected_memories
```

**收益**：
- 避免超出 LLM 上下文窗口
- 最大化注入记忆数量

---

#### 5. 批量写入优化

```python
# Milvus 批量 insert（减少网络往返）
batch_size = 100
for i in range(0, len(memories), batch_size):
    batch = memories[i:i+batch_size]
    collection.insert(batch)
```

**收益**：
- 写入速度提升 10-20 倍
- 减少网络开销

---

### 第四阶段测试（任务 4.2）

#### 单元测试

```bash
# 目标覆盖率 > 80%
pytest tests/unit/ --cov=app --cov-report=html

# 关键模块测试
tests/unit/
├── modules/
│   ├── memory/            # 记忆域测试
│   ├── retrieval/         # 检索域测试
│   └── chat/              # 对话域测试
```

---

#### 集成测试

```bash
# 核心流程 100% 覆盖
pytest tests/integration/

# 关键测试用例
tests/integration/
├── test_rag_pipeline.py   # RAG 链路端到端
├── test_auth_flow.py      # 认证流程
└── test_data_isolation.py # 数据隔离
```

---

#### 性能测试

```bash
# Locust 压测
locust -f tests/performance/locustfile.py --host=http://localhost:8000

# 关键指标
- QPS（每秒请求数）
- P50 / P95 / P99 延迟
- 错误率
```

---

#### 准确率测试

```bash
# 检索质量评估
python tests/accuracy/test_retrieval_quality.py

# 关键指标
- Recall@K（召回率）
- Precision@K（精确率）
- MRR（平均倒数排名）
```

---

### 第四阶段监控（任务 4.3）

#### Prometheus 指标采集

```python
# app/shared/metrics.py
from prometheus_client import Counter, Histogram

# 请求计数
request_count = Counter('api_requests_total', 'Total API requests', ['method', 'endpoint', 'status'])

# 请求延迟
request_latency = Histogram('api_request_duration_seconds', 'API request latency', ['method', 'endpoint'])

# 嵌入缓存命中率
embedding_cache_hit_rate = Gauge('embedding_cache_hit_rate', 'Embedding cache hit rate')

# Milvus 检索耗时
milvus_search_duration = Histogram('milvus_search_duration_seconds', 'Milvus search duration')
```

---

#### Grafana 监控面板

```
┌─────────────────────────────────────────────────────────────┐
│                   Grafana 监控面板                            │
│                                                              │
│  ┌────────────────┐  ┌────────────────┐  ┌──────────────┐  │
│  │  API QPS       │  │  API 延迟      │  │  错误率       │  │
│  │  (requests/s)  │  │  (P50/P95/P99) │  │  (%)         │  │
│  └────────────────┘  └────────────────┘  └──────────────┘  │
│                                                              │
│  ┌────────────────┐  ┌────────────────┐  ┌──────────────┐  │
│  │  嵌入缓存命中率 │  │  Milvus 检索   │  │  数据库连接池 │  │
│  │  (%)           │  │  耗时 (ms)     │  │  状态         │  │
│  └────────────────┘  └────────────────┘  └──────────────┘  │
└─────────────────────────────────────────────────────────────┘
```

---

## 🎯 后续优化方向

### 功能增强（第四阶段及以后）

- [ ] 知识图谱（长期记忆结构化）
- [ ] 多模态记忆（图片 / 音频 / 视频）
- [ ] 联邦学习（多用户知识共享）
- [ ] 记忆推荐（主动提醒相关历史）
- [ ] 记忆可视化（时间线 / 关系图）

---

### 性能优化（任务 4.1）

- [ ] 向量索引升级（HNSW / GPU 加速）
- [ ] 向量量化（Int8，减少存储 75%）
- [ ] 分布式部署（Milvus 集群 / PG 主从）
- [ ] CDN 加速（前端静态资源）
- [ ] 查询缓存（Redis 缓存检索结果）

---

### 可观测性（任务 4.3）

- [ ] Prometheus 指标采集
- [ ] Grafana 监控面板
- [ ] 分布式追踪（Jaeger / Zipkin）
- [ ] 日志聚合（ELK / Loki）
- [ ] 告警规则（Alertmanager）

---

### 测试完善（任务 4.2）

- [ ] 单元测试（目标覆盖率 > 80%）
- [ ] 集成测试（核心流程 100%）
- [ ] 性能测试（Locust 压测）
- [ ] 准确率测试（检索质量评估）

---

## 📚 相关文档

- [架构概览](architecture-overview.md) - 系统整体架构
- [后端模块详解](backend-modules.md) - 后端服务详细说明
- [数据模型与数据流](data-models-and-flow.md) - 数据结构与流程
- [部署运维指南](deployment-guide.md) - 部署与运维命令
