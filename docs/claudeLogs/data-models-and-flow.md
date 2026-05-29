# 数据模型与数据流 - AI Agent 高相关记忆系统

> 本文档详细说明 PostgreSQL、Milvus、Redis 的数据结构以及核心数据流

---

## 📊 数据模型

### PostgreSQL 表结构

#### users 表（用户）

```sql
CREATE TABLE users (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    username VARCHAR(50) UNIQUE NOT NULL,
    password_hash VARCHAR(255),      -- bcrypt 哈希
    is_admin BOOLEAN DEFAULT FALSE,
    created_at TIMESTAMP NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMP NOT NULL DEFAULT NOW()
);
```

**字段说明**：
- `id`：用户唯一标识（UUID）
- `username`：用户名（唯一）
- `password_hash`：bcrypt 哈希后的密码（成本因子 12）
- `is_admin`：管理员标记
- `created_at` / `updated_at`：时间戳

---

#### sessions 表（会话）

```sql
CREATE TABLE sessions (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    title VARCHAR(100),
    created_at TIMESTAMP NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMP NOT NULL DEFAULT NOW()
);

CREATE INDEX idx_sessions_user_updated ON sessions (user_id, updated_at DESC);
```

**字段说明**：
- `id`：会话唯一标识（UUID）
- `user_id`：所属用户（外键，级联删除）
- `title`：会话标题（首次对话后由 LLM 生成）
- `created_at` / `updated_at`：时间戳

**索引**：
- `idx_sessions_user_updated`：按用户 + 更新时间倒序（用于会话列表查询）

---

#### memories 表（记忆单元）

```sql
CREATE TABLE memories (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    session_id UUID NOT NULL REFERENCES sessions(id) ON DELETE CASCADE,
    turn_id INTEGER NOT NULL,
    user_query TEXT NOT NULL,
    ai_response TEXT NOT NULL,
    summary TEXT,
    entities TEXT[] DEFAULT '{}',
    topics TEXT[] DEFAULT '{}',
    importance_score REAL DEFAULT 0.5,
    is_archived BOOLEAN DEFAULT FALSE,
    is_pinned BOOLEAN DEFAULT FALSE,
    created_at TIMESTAMP NOT NULL DEFAULT NOW()
);

CREATE INDEX idx_memories_user_session ON memories (user_id, session_id, turn_id);
CREATE INDEX idx_memories_importance ON memories (importance_score DESC);
```

**字段说明**：
- `id`：记忆唯一标识（UUID）
- `user_id` / `session_id`：所属用户和会话（外键，级联删除）
- `turn_id`：会话内轮次编号（从 1 开始递增）
- `user_query`：用户问题
- `ai_response`：AI 回答
- `summary`：记忆摘要（可选，用于长文本压缩）
- `entities`：实体列表（如：人名、地名、组织）
- `topics`：主题标签（如：技术、生活、工作）
- `importance_score`：重要性评分（0.0 ~ 1.0）
- `is_archived`：归档标记（归档后不参与检索）
- `is_pinned`：置顶标记（置顶记忆强制注入）
- `created_at`：创建时间

**索引**：
- `idx_memories_user_session`：按用户 + 会话 + 轮次（用于会话历史查询）
- `idx_memories_importance`：按重要性倒序（用于高价值记忆筛选）

---

### Milvus 集合结构

#### agent_memories 集合（向量数据）

```python
collection_name = "agent_memories"

schema = {
    "fields": [
        {"name": "memory_id", "type": "VARCHAR", "max_length": 36, "is_primary": True},
        {"name": "user_id", "type": "VARCHAR", "max_length": 36},
        {"name": "session_id", "type": "VARCHAR", "max_length": 36},
        {"name": "embedding", "type": "FLOAT_VECTOR", "dim": 1024},
    ]
}

index = {
    "index_type": "IVF_FLAT",
    "metric_type": "COSINE",
    "params": {"nlist": 128}
}
```

**字段说明**：
- `memory_id`：记忆 ID（与 PostgreSQL 的 `memories.id` 一致）
- `user_id` / `session_id`：用于过滤查询（多租户隔离）
- `embedding`：1024 维向量（text-embedding-v4 模型）

**索引配置**：
- `IVF_FLAT`：倒排文件索引（适合中等规模数据）
- `COSINE`：余弦相似度（范围 -1 ~ 1，越接近 1 越相似）
- `nlist=128`：聚类中心数量

**第四阶段优化方向**：
- 升级为 `HNSW` 索引（更快的检索速度）
- 向量量化（Float32 → Int8，减少存储 75%）

---

### Redis 缓存结构

#### 短期记忆缓存

```python
# 键格式
key = f"recent:{user_id}:{session_id}"

# 值格式（JSON 数组）
value = [
    {
        "memory_id": "123e4567-e89b-12d3-a456-426614174000",
        "user_query": "如何部署项目？",
        "ai_response": "使用 docker-compose up -d 启动所有服务...",
        "turn_id": 1,
        "importance_score": 0.7,
        "created_at": "2026-05-29T10:00:00Z"
    },
    # ... 最多 10 轮（REDIS_RECENT_TURNS_LIMIT）
]

# TTL
TTL = 3600 秒（1 小时）
```

**用途**：
- 缓存最近 N 轮对话（默认 10 轮）
- 检索时优先返回（relevance_score=1.0，强制高相关）
- 避免重复嵌入计算和 Milvus 查询

---

#### 嵌入向量缓存

```python
# 键格式
key = f"embed:{model}:{sha256(text)}"
# 示例：embed:text-embedding-v4:a3f5b2c1...

# 值格式（JSON 数组）
value = [0.123, -0.456, 0.789, ...]  # 1024 维向量

# TTL
TTL = 604800 秒（7 天）
```

**用途**：
- 缓存嵌入向量（避免重复调用远程 API）
- 双层缓存架构：内存 LRU（1024 条）+ Redis（持久化）
- 命中率统计：`lru_hit` / `redis_hit` / `miss`

**缓存命中率统计示例**：
```json
{
    "lru_hit": 150,      // 内存 LRU 命中
    "redis_hit": 30,     // Redis 命中
    "miss": 20,          // 未命中（需远程调用）
    "hit_rate_pct": 90.0 // 总命中率
}
```

---

## 🔄 核心数据流

### RAG 链路（写路径）

```
用户发送消息 "如何部署项目？"
  ↓
POST /chat
  ↓
chat/router.py → chat/service.chat_stream()
  ↓
┌─────────────────────────────────────────────────────────────┐
│ 步骤 1：检索相关历史                                          │
│ chain.retrieve_step()                                       │
│   ↓                                                         │
│ retrieval/service.retrieve_memories()                       │
│   ├─ Redis 短期缓存查询（最近 10 轮）                         │
│   ├─ Milvus 粗召回（向量相似度，top 50）                      │
│   ├─ BGE Reranker 精排（交叉编码器，top 10-20）              │
│   ├─ 过滤（时间衰减 + 去重 + 冲突解决 + 归档过滤）             │
│   └─ 排序截断（relevance × importance，top 3-8）            │
└─────────────────────────────────────────────────────────────┘
  ↓
┌─────────────────────────────────────────────────────────────┐
│ 步骤 2：构建 Prompt                                          │
│ chain.build_step()                                          │
│   ↓                                                         │
│ messages = [                                                │
│   {"role": "system", "content": SYSTEM_PROMPT},            │
│   {"role": "system", "content": "相关历史记忆：\n..."},      │
│   {"role": "user", "content": "如何部署项目？"}             │
│ ]                                                           │
└─────────────────────────────────────────────────────────────┘
  ↓
┌─────────────────────────────────────────────────────────────┐
│ 步骤 3：LLM 流式生成                                          │
│ chain.generate_step_stream()                                │
│   ↓                                                         │
│ llm.chat_stream(messages)                                   │
│   ↓ (逐 token 推送 SSE)                                     │
│ event: delta  data: {"text":"使"}                           │
│ event: delta  data: {"text":"用"}                           │
│ event: delta  data: {"text":" docker-compose"}             │
│ ...                                                         │
└─────────────────────────────────────────────────────────────┘
  ↓
┌─────────────────────────────────────────────────────────────┐
│ 步骤 4：回写记忆                                              │
│ chain.writeback_step()                                      │
│   ↓                                                         │
│ memory/service.save_memory()                                │
│   ├─ 计算重要性评分（基础 0.5 + 关键词 + 实体 + 情感）        │
│   ├─ 生成嵌入向量（embeddings.embed(query + response)）     │
│   └─ memory/repository.create()                            │
│       ├─→ PostgreSQL: INSERT INTO memories (...)           │
│       └─→ Milvus: collection.insert([{memory_id, ...}])   │
└─────────────────────────────────────────────────────────────┘
  ↓
event: meta   data: {"session_id":"...", "memory_id":"...", "turn_id":1}
event: done   data: {}
```

---

### 多阶段检索（读路径）

```
检索查询 "如何部署"
  ↓
retrieval/service.retrieve_memories(query, user_id, session_id)
  ↓
┌─────────────────────────────────────────────────────────────┐
│ 阶段 1：Redis 短期缓存（最近 10 轮）                          │
│   ↓                                                         │
│ key = f"recent:{user_id}:{session_id}"                     │
│ recent = redis.get(key)                                     │
│   ├─ 命中 → 强制高相关（relevance_score=1.0）                │
│   └─ 未命中 → 继续多阶段检索                                  │
└─────────────────────────────────────────────────────────────┘
  ↓
┌─────────────────────────────────────────────────────────────┐
│ 阶段 2：Milvus 粗召回（向量相似度）                           │
│   ↓                                                         │
│ query_embedding = embeddings.embed("如何部署")              │
│   ↓                                                         │
│ milvus.search(                                              │
│     collection="agent_memories",                            │
│     data=[query_embedding],                                 │
│     filter=f"user_id == '{user_id}' && session_id == '{session_id}'", │
│     limit=50,                                               │
│     metric_type="COSINE"                                    │
│ )                                                           │
│   ↓                                                         │
│ 返回 50 条候选（按余弦相似度排序）                             │
└─────────────────────────────────────────────────────────────┘
  ↓
┌─────────────────────────────────────────────────────────────┐
│ 阶段 3：BGE Reranker 精排（交叉编码器）                       │
│   ↓                                                         │
│ documents = [f"{c['user_query']} {c['ai_response']}" for c in candidates] │
│   ↓                                                         │
│ reranker.rerank(                                            │
│     query="如何部署",                                        │
│     documents=documents                                     │
│ )                                                           │
│   ↓                                                         │
│ 按交叉编码器分数重新排序，取 top 10-20                        │
└─────────────────────────────────────────────────────────────┘
  ↓
┌─────────────────────────────────────────────────────────────┐
│ 阶段 4：过滤                                                  │
│   ↓                                                         │
│ ├─ 相似度阈值：score < 0.6 丢弃                              │
│ ├─ 时间衰减：created_at > 1 年 且 score < 0.85 丢弃         │
│ ├─ 去重：内容相似度 > 0.9 只保留最新                          │
│ ├─ 冲突解决：同问题新旧答案只保留最新                          │
│ ├─ 归档过滤：is_archived=true 自动过滤                       │
│ └─ 排除已注入：当前会话已出现过的记忆不重复注入                │
└─────────────────────────────────────────────────────────────┘
  ↓
┌─────────────────────────────────────────────────────────────┐
│ 阶段 5：排序截断                                              │
│   ↓                                                         │
│ sorted_memories = sorted(                                   │
│     filtered,                                               │
│     key=lambda m: m.relevance_score * m.importance_score,  │
│     reverse=True                                            │
│ )                                                           │
│   ↓                                                         │
│ 返回 top 3-8 条                                             │
└─────────────────────────────────────────────────────────────┘
  ↓
返回 List[RetrievedMemory]
```

---

## 🔗 双写一致性保证

### PostgreSQL + Milvus 双写策略

```python
# memory/repository.py
async def create(user_id: UUID, session_id: UUID, data: dict) -> dict:
    # 1. 先写 PostgreSQL（获取 memory_id）
    async with db.begin() as conn:
        result = await conn.execute(
            memories_table.insert().values(
                user_id=user_id,
                session_id=session_id,
                turn_id=data["turn_id"],
                user_query=data["user_query"],
                ai_response=data["ai_response"],
                importance_score=data["importance_score"]
            )
        )
        memory_id = result.inserted_primary_key[0]
    
    # 2. 生成嵌入向量
    text = f"{data['user_query']} {data['ai_response']}"
    embedding = await embeddings.embed(text)
    
    # 3. 后写 Milvus（使用同一 memory_id）
    try:
        await milvus_client.insert(
            collection_name="agent_memories",
            data=[{
                "memory_id": str(memory_id),
                "user_id": str(user_id),
                "session_id": str(session_id),
                "embedding": embedding
            }]
        )
    except Exception as e:
        logger.error(f"Milvus insert failed for memory {memory_id}: {e}")
        # 不回滚 PG，最终一致性
        # 后续可通过定时任务修复不一致数据
    
    return {"id": memory_id, **data}
```

**一致性保证**：
- **强一致性**：PostgreSQL 写入成功后才返回（ACID 保证）
- **最终一致性**：Milvus 写入失败不回滚 PG，仅记录日志
- **修复机制**：定时任务扫描 PG 中存在但 Milvus 中缺失的记忆，补写向量

---

## 📈 性能优化

### 嵌入向量缓存（双层架构）

```python
# shared/embeddings.py

# 第一层：内存 LRU（1024 条，~4MB）
_lru: OrderedDict[str, list[float]] = OrderedDict()
_lru_maxsize = 1024

# 第二层：Redis（7 天 TTL）
_redis_ttl = 604800

# 查询流程
async def embed(text: str) -> list[float]:
    key = _cache_key(text)
    
    # 1. 先查内存 LRU
    vec = _lru_get(key)
    if vec is not None:
        _stats["lru_hit"] += 1
        return vec
    
    # 2. 再查 Redis
    vec = await _redis_get(key)
    if vec is not None:
        _stats["redis_hit"] += 1
        _lru_put(key, vec)  # 回填内存
        return vec
    
    # 3. 未命中，调用远程 API
    _stats["miss"] += 1
    vec = await _remote_embed(text)
    
    # 4. 写回缓存
    _lru_put(key, vec)
    await _redis_put(key, vec, ttl=_redis_ttl)
    
    return vec
```

**收益**：
- LRU 命中：热点查询（同一会话内重复），延迟 < 1ms
- Redis 命中：跨会话共享（不同用户问相同问题），延迟 < 10ms
- 未命中：首次查询，延迟 ~200ms（远程 API）

---

### 批量操作优化

```python
# shared/embeddings.py
async def embed_batch(texts: list[str]) -> list[list[float]]:
    # 1. 先查缓存（LRU + Redis）
    results = [None] * len(texts)
    uncached_indices = []
    uncached_texts = []
    
    for i, text in enumerate(texts):
        vec = await _cache_lookup(text)
        if vec is not None:
            results[i] = vec
        else:
            uncached_indices.append(i)
            uncached_texts.append(text)
    
    if not uncached_texts:
        return results
    
    # 2. 批内去重（相同文本只调用一次）
    unique_texts = list(set(uncached_texts))
    
    # 3. 按 EMBEDDING_BATCH_SIZE 分片调用
    batch_size = config.EMBEDDING_BATCH_SIZE  # 默认 32
    unique_vecs = []
    for i in range(0, len(unique_texts), batch_size):
        batch = unique_texts[i:i+batch_size]
        vecs = await _remote_embed_batch(batch)
        unique_vecs.extend(vecs)
    
    # 4. 结果按入参顺序回填 + 写回缓存
    text_to_vec = dict(zip(unique_texts, unique_vecs))
    for i, text in zip(uncached_indices, uncached_texts):
        vec = text_to_vec[text]
        results[i] = vec
        await _cache_put(text, vec)
    
    return results
```

---

## 🔍 数据库索引策略

### PostgreSQL 索引

```sql
-- 高频查询索引
CREATE INDEX idx_memories_user_session ON memories (user_id, session_id, turn_id);
CREATE INDEX idx_memories_importance ON memories (importance_score DESC);
CREATE INDEX idx_sessions_user_updated ON sessions (user_id, updated_at DESC);
```

**索引用途**：
- `idx_memories_user_session`：会话历史查询（`WHERE user_id = ? AND session_id = ? ORDER BY turn_id`）
- `idx_memories_importance`：高价值记忆筛选（`WHERE importance_score > 0.8 ORDER BY importance_score DESC`）
- `idx_sessions_user_updated`：会话列表查询（`WHERE user_id = ? ORDER BY updated_at DESC`）

---

### Milvus 索引

```python
# 当前配置（第三阶段）
index = {
    "index_type": "IVF_FLAT",
    "metric_type": "COSINE",
    "params": {"nlist": 128}
}

# 第四阶段优化方向
index = {
    "index_type": "HNSW",
    "metric_type": "COSINE",
    "params": {"M": 16, "efConstruction": 200}
}
```

**性能对比**：
- `IVF_FLAT`：适合中等规模（< 100 万条），检索延迟 ~50ms
- `HNSW`：适合大规模（> 100 万条），检索延迟 ~10ms

---

## 📚 相关文档

- [后端模块详解](backend-modules.md) - 各模块如何操作这些数据
- [前端架构](frontend-architecture.md) - 前端如何展示这些数据
- [部署运维指南](deployment-guide.md) - 数据库初始化与备份
