# 后端模块详解 - AI Agent 高相关记忆系统

> 本文档详细说明后端所有业务域的实现细节

---

## 📁 模块架构

采用 **Vertical Slice / DDD-lite** 风格：每个业务域在 `app/modules/` 下自包含。

```
app/modules/
├── auth/                  # 认证域
├── session/               # 会话域
├── memory/                # 记忆域
├── retrieval/             # 检索域（无 HTTP 路由）
├── chat/                  # 对话域
├── relay/                 # 中转接口域（OpenAI/Anthropic 兼容）
├── model_config/          # 模型配置域（多 provider 管理）
└── admin/                 # 管理员域
```

---

## 🔐 认证域（auth/）

### 模块职责

- 用户登录认证
- JWT Token 生成与验证
- 密码哈希存储（bcrypt）
- 权限控制（普通用户 / 管理员）

### 文件结构

```
auth/
├── router.py          # POST /auth/login
├── schemas.py         # LoginRequest / TokenResponse
├── security.py        # JWT encode/decode + bcrypt 密码哈希
└── dependencies.py    # get_current_user / get_current_admin
```

### 核心实现

#### JWT Token 生成

```python
# auth/security.py
def create_access_token(data: dict) -> str:
    to_encode = data.copy()
    expire = datetime.utcnow() + timedelta(days=JWT_EXPIRE_DAYS)
    to_encode.update({"exp": expire})
    encoded_jwt = jwt.encode(to_encode, JWT_SECRET_KEY, algorithm=JWT_ALGORITHM)
    return encoded_jwt
```

#### 依赖注入（用户身份提取）

```python
# auth/dependencies.py
async def get_current_user(token: str = Depends(oauth2_scheme)) -> dict:
    try:
        payload = jwt.decode(token, JWT_SECRET_KEY, algorithms=[JWT_ALGORITHM])
        return {
            "user_id": payload.get("user_id"),
            "username": payload.get("username"),
            "is_admin": payload.get("is_admin", False)
        }
    except JWTError:
        raise HTTPException(status_code=401, detail="Invalid token")

async def get_current_admin(current_user: dict = Depends(get_current_user)) -> dict:
    if not current_user.get("is_admin"):
        raise HTTPException(status_code=403, detail="Admin access required")
    return current_user
```

### API 接口

| 路由 | 方法 | 功能 | 认证 |
|---|---|---|---|
| `/auth/login` | POST | 用户登录（返回 JWT token） | ❌ |

**请求示例**：
```json
POST /auth/login
{
  "username": "admin",
  "password": "admin123"
}
```

**响应示例**：
```json
{
  "access_token": "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9...",
  "token_type": "bearer",
  "user": {
    "user_id": "123e4567-e89b-12d3-a456-426614174000",
    "username": "admin",
    "is_admin": true
  }
}
```

### 安全设计

- **密码哈希**：bcrypt（成本因子 12）
- **Token 有效期**：30 天（可配置）
- **用户隔离**：`user_id` 从 token 提取，不接受请求参数传递

---

## 📝 会话域（session/）

### 模块职责

- 会话生命周期管理（创建 / 查询 / 删除）
- 会话标题生成
- 用户数据隔离

### 文件结构

```
session/
├── router.py          # CRUD /sessions
├── models.py          # SQLAlchemy Table 定义
├── schemas.py         # Pydantic 模型
├── repository.py      # 数据访问层（PG 操作）
└── service.py         # 业务逻辑层
```

### 数据模型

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

### API 接口

| 路由 | 方法 | 功能 | 认证 |
|---|---|---|---|
| `/sessions` | GET | 会话列表（分页） | ✅ |
| `/sessions` | POST | 创建会话 | ✅ |
| `/sessions/{id}` | GET | 会话详情 | ✅ |
| `/sessions/{id}` | DELETE | 删除会话 | ✅ |

**查询参数**：
- `page`：页码（默认 1）
- `page_size`：每页数量（默认 20）

**响应示例**：
```json
{
  "items": [
    {
      "id": "123e4567-e89b-12d3-a456-426614174000",
      "user_id": "...",
      "title": "如何部署项目",
      "created_at": "2026-05-29T10:00:00Z",
      "updated_at": "2026-05-29T10:30:00Z"
    }
  ],
  "total": 10,
  "page": 1,
  "page_size": 20
}
```

### 业务逻辑

- **会话创建**：自动生成 UUID，初始 title 为空（首次对话后由 LLM 生成）
- **删除级联**：删除会话时自动删除关联的所有记忆（PostgreSQL + Milvus）
- **数据隔离**：所有查询强制过滤 `WHERE user_id = ?`

---

## 🧠 记忆域（memory/）

### 模块职责

- 记忆存储（PostgreSQL + Milvus 双写）
- 记忆 CRUD 操作
- 重要性评分计算
- 记忆归档与提炼
- 记忆导出（JSON / CSV）

### 文件结构

```
memory/
├── router.py          # CRUD /memories + 导出
├── models.py          # memories 表定义
├── schemas.py         # MemoryCreate / MemoryResponse
├── repository.py      # PG/Milvus 双写 + 向量检索
├── service.py         # 重要性评分 + 归档 + 提炼
└── cache.py           # Redis 短期记忆缓存
```

### 数据模型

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

### 双写机制

```python
# memory/repository.py
async def create(user_id: UUID, session_id: UUID, data: dict) -> dict:
    # 1. 先写 PostgreSQL（获取 memory_id）
    memory = await pg_insert(user_id, session_id, data)
    memory_id = memory["id"]
    
    # 2. 生成嵌入向量
    text = f"{data['user_query']} {data['ai_response']}"
    embedding = await embeddings.embed(text)
    
    # 3. 后写 Milvus（使用同一 memory_id）
    try:
        await milvus_insert({
            "memory_id": str(memory_id),
            "user_id": str(user_id),
            "session_id": str(session_id),
            "embedding": embedding
        })
    except Exception as e:
        logger.error(f"Milvus insert failed: {e}")
        # 不回滚 PG，最终一致性
    
    return memory
```

### 重要性评分

```python
# memory/service.py
def calculate_importance(user_query: str, ai_response: str) -> float:
    score = 0.5  # 基础分
    
    # 关键词触发（+0.1）
    keywords = ["重要", "关键", "核心", "必须", "注意"]
    if any(kw in user_query or kw in ai_response for kw in keywords):
        score += 0.1
    
    # 实体数量（+0.05 per entity，最多 +0.2）
    entities = extract_entities(user_query + ai_response)
    score += min(len(entities) * 0.05, 0.2)
    
    # 情感强度（+0.1）
    if has_strong_emotion(user_query):
        score += 0.1
    
    return min(score, 1.0)
```

### API 接口

| 路由 | 方法 | 功能 | 认证 |
|---|---|---|---|
| `/memories` | GET | 记忆列表（分页/过滤/搜索） | ✅ |
| `/memories/{id}` | GET | 记忆详情 | ✅ |
| `/memories/{id}` | PUT | 更新记忆（importance_score / is_pinned） | ✅ |
| `/memories/{id}` | DELETE | 删除记忆 | ✅ |
| `/memories/export` | GET | 导出记忆（JSON/CSV） | ✅ |

**查询参数**：
- `session_id`：按会话过滤
- `is_archived`：按归档状态过滤
- `min_importance`：最低重要性分数
- `search`：全文搜索（user_query + ai_response）
- `page` / `page_size`：分页

---

## 🔍 检索域（retrieval/）

### 模块职责

多阶段记忆检索（粗召回 → 精排 → 过滤 → 排序截断）

**注意**：此域无 HTTP 路由，仅对外暴露 `service.py` 的 `retrieve_memories()` 函数。

### 文件结构

```
retrieval/
├── pipeline.py        # 多阶段检索流水线
├── filters.py         # 时间衰减 + 去重 + 冲突解决
├── schemas.py         # RetrieveQuery / RetrievedMemory
└── service.py         # 对外唯一入口 retrieve_memories()
```

### 检索流程（5 个阶段）

```python
# retrieval/service.py
async def retrieve_memories(
    query: str,
    user_id: UUID,
    session_id: UUID,
    top_k: int = 5
) -> list[RetrievedMemory]:
    
    # 阶段 1：Redis 短期缓存（最近 10 轮）
    recent = await cache.get_recent_memories(user_id, session_id)
    if recent:
        return [RetrievedMemory(**m, relevance_score=1.0) for m in recent[:top_k]]
    
    # 阶段 2：Milvus 粗召回（向量相似度，top 50）
    query_embedding = await embeddings.embed(query)
    candidates = await milvus.search(
        collection="agent_memories",
        data=[query_embedding],
        filter=f"user_id == '{user_id}' && session_id == '{session_id}'",
        limit=50,
        metric_type="COSINE"
    )
    
    # 阶段 3：BGE Reranker 精排（交叉编码器，top 10-20）
    documents = [f"{c['user_query']} {c['ai_response']}" for c in candidates]
    reranked = await reranker.rerank(query, documents)
    candidates = [candidates[i] for i in reranked[:20]]
    
    # 阶段 4：过滤
    filtered = filters.apply_all(candidates, query)
    # - 相似度阈值：score < 0.6 丢弃
    # - 时间衰减：created_at > 1 年 且 score < 0.85 丢弃
    # - 去重：内容相似度 > 0.9 只保留最新
    # - 冲突解决：同问题新旧答案只保留最新
    # - 归档过滤：is_archived=true 自动过滤
    
    # 阶段 5：排序截断（relevance × importance，top k）
    sorted_memories = sorted(
        filtered,
        key=lambda m: m.relevance_score * m.importance_score,
        reverse=True
    )
    return sorted_memories[:top_k]
```

### 过滤策略详解

#### 时间衰减

```python
# retrieval/filters.py
def time_decay_filter(memories: list, threshold: float = 0.85) -> list:
    now = datetime.utcnow()
    decay_days = config.RETRIEVAL_TIME_DECAY_DAYS  # 默认 365
    
    filtered = []
    for m in memories:
        age_days = (now - m.created_at).days
        if age_days > decay_days and m.relevance_score < threshold:
            continue  # 丢弃旧且低相关的记忆
        filtered.append(m)
    return filtered
```

#### 去重

```python
def dedup_filter(memories: list, threshold: float = 0.9) -> list:
    seen = []
    for m in memories:
        is_duplicate = False
        for s in seen:
            similarity = cosine_similarity(m.embedding, s.embedding)
            if similarity > threshold:
                is_duplicate = True
                break
        if not is_duplicate:
            seen.append(m)
    return seen
```

#### 冲突解决

```python
def conflict_resolution(memories: list, threshold: float = 0.85) -> list:
    # 同一问题的新旧答案，只保留最新
    grouped = {}
    for m in memories:
        key = m.user_query
        if key not in grouped:
            grouped[key] = []
        grouped[key].append(m)
    
    resolved = []
    for group in grouped.values():
        if len(group) == 1:
            resolved.append(group[0])
        else:
            # 检查答案相似度
            if cosine_similarity(group[0].embedding, group[1].embedding) > threshold:
                resolved.append(max(group, key=lambda x: x.created_at))  # 保留最新
            else:
                resolved.extend(group)  # 答案不同，都保留
    return resolved
```

---

## 💬 对话域（chat/）

### 模块职责

- 对话处理（流式 SSE / 非流式 JSON）
- RAG 链路编排（检索 → 构建 Prompt → LLM 生成 → 回写记忆）
- **模型路由中转**：根据请求中的 `model_config_id` 精确路由到对应 provider 配置（支持 OpenAI 兼容 / Anthropic 原生协议）
- Prompt 模板管理

### 文件结构

```
chat/
├── router.py          # POST /chat + GET /chat/models
├── schemas.py         # ChatRequest / ChatResponse
├── chain.py           # RAG 四步纯函数管道（generate_step 支持 provider 透传）
└── service.py         # chat_sync / chat_stream + _resolve_provider_config
```

### RAG 链路（四步管道）

```python
# chat/chain.py

# 步骤 1：检索相关记忆
async def retrieve_step(query: str, user_id: UUID, session_id: UUID) -> list:
    return await retrieval.retrieve_memories(query, user_id, session_id, top_k=5)

# 步骤 2：构建 Prompt
def build_step(query: str, memories: list) -> list[dict]:
    messages = [{"role": "system", "content": SYSTEM_PROMPT}]
    
    # 注入相关记忆
    if memories:
        memory_text = "\n\n".join([
            f"[历史记忆 {i+1}]\n用户: {m.user_query}\nAI: {m.ai_response}"
            for i, m in enumerate(memories)
        ])
        messages.append({"role": "system", "content": f"相关历史记忆：\n{memory_text}"})
    
    # 当前问题
    messages.append({"role": "user", "content": query})
    return messages

# 步骤 3：LLM 生成（流式）
async def generate_step_stream(messages: list) -> AsyncIterator[str]:
    async for chunk in llm.chat_stream(messages):
        yield chunk

# 步骤 4：回写记忆
async def writeback_step(
    user_id: UUID,
    session_id: UUID,
    turn_id: int,
    user_query: str,
    ai_response: str
) -> dict:
    importance = calculate_importance(user_query, ai_response)
    return await memory.save_memory(
        user_id=user_id,
        session_id=session_id,
        turn_id=turn_id,
        user_query=user_query,
        ai_response=ai_response,
        importance_score=importance
    )
```

### SSE 流式响应

```python
# chat/service.py
async def chat_stream(
    session_id: UUID,
    message: str,
    user_id: UUID
) -> AsyncIterator[str]:
    # 步骤 1-2：检索 + 构建 Prompt
    memories = await chain.retrieve_step(message, user_id, session_id)
    messages = chain.build_step(message, memories)
    
    # 步骤 3：流式生成
    ai_response = ""
    async for chunk in chain.generate_step_stream(messages):
        ai_response += chunk
        yield f"event: delta\ndata: {json.dumps({'text': chunk})}\n\n"
    
    # 步骤 4：回写记忆
    turn_id = await get_next_turn_id(session_id)
    memory = await chain.writeback_step(
        user_id, session_id, turn_id, message, ai_response
    )
    
    # 发送元数据
    yield f"event: meta\ndata: {json.dumps({
        'session_id': str(session_id),
        'memory_id': str(memory['id']),
        'turn_id': turn_id,
        'retrieved_memory_ids': [str(m.id) for m in memories]
    })}\n\n"
    
    # 发送完成信号
    yield f"event: done\ndata: {{}}\n\n"
```

### 模型路由中转

对话接口支持多协议（OpenAI 兼容 / Anthropic 原生）中转，通过 `model_config_id` 精确路由到目标 provider。

**解析优先级**（`service._resolve_provider_config`）：

```
model_config_id (UUID)   → get_provider_by_id() 精确命中，含 Redis 缓存
    ↓ 未传
model (string)           → get_provider_by_model_name("llm", model) 模糊匹配
    ↓ 未传 / 无匹配
None                     → 走 active 默认配置（完全向后兼容）
```

**协议分发**（`shared/llm.py`）：

```python
# 根据 provider.api_type 自动选择协议
if provider.api_type == "anthropic":
    # POST {base_url}/messages（Anthropic Messages API）
    # system 单独传，支持 content_block_delta 流式
else:
    # POST {base_url}/chat/completions（OpenAI 兼容）
    # 标准 SSE data: {...} 流式
```

**向后兼容**：

| 客户端 | 行为 |
|--------|------|
| 新前端发 `model_config_id` | 精确路由到对应配置 |
| 旧前端只发 `model`（字符串） | 按 model_name 匹配 enabled 配置，优先 active |
| 什么都不传 | 走 active 默认（完全不变） |

### API 接口

| 路由 | 方法 | 功能 | 认证 |
|---|---|---|---|
| `/chat` | POST | 对话（流式 SSE / 非流式 JSON） | ✅ |
| `/chat/models` | GET | 可用模型配置列表 | ✅ |

**对话请求示例**：
```json
POST /chat
{
  "session_id": "123e4567-e89b-12d3-a456-426614174000",
  "message": "如何部署项目？",
  "stream": true,
  "model_config_id": "a1b2c3d4-e5f6-7890-abcd-ef1234567890"
}
```

**模型列表响应示例**：
```json
GET /chat/models
{
  "configs": [
    {
      "config_id": "a1b2c3d4-...",
      "model_name": "deepseek-ai/DeepSeek-V3",
      "name": "DeepSeek V3",
      "api_type": "openai"
    },
    {
      "config_id": "b2c3d4e5-...",
      "model_name": "claude-sonnet-4-20250514",
      "name": "Claude Sonnet",
      "api_type": "anthropic"
    }
  ],
  "default_config_id": "a1b2c3d4-...",
  "models": ["deepseek-ai/DeepSeek-V3", "claude-sonnet-4-20250514"],
  "default": "deepseek-ai/DeepSeek-V3"
}
```

**SSE 响应示例**：
```
event: delta
data: {"text":"部"}

event: delta
data: {"text":"署"}

event: meta
data: {"session_id":"...","memory_id":"...","turn_id":1,"retrieved_memory_ids":[]}

event: done
data: {}
```

---

## 👨‍💼 管理员域（admin/）

### 模块职责

- 用户管理（创建 / 删除 / 列表）
- 系统统计（用户数 / 会话数 / 记忆数）
- 全局记忆查询（跨用户）
- 归档与提炼（手动触发）

### 文件结构

```
admin/
├── router.py          # 管理员接口
└── schemas.py         # UserResponse / ArchiveResponse
```

### API 接口

| 路由 | 方法 | 功能 | 认证 |
|---|---|---|---|
| `/admin/users` | GET | 用户列表 | 🔐 Admin |
| `/admin/users` | POST | 创建用户 | 🔐 Admin |
| `/admin/users/{id}` | DELETE | 删除用户 | 🔐 Admin |
| `/admin/stats` | GET | 系统统计 | 🔐 Admin |
| `/admin/memories` | GET | 全局记忆查询 | 🔐 Admin |
| `/admin/archive` | POST | 归档低重要性记忆 | 🔐 Admin |
| `/admin/refine` | POST | 提炼合并记忆 | 🔐 Admin |

### 权限控制

```python
# admin/router.py
@router.get("/users")
async def list_users(current_user: dict = Depends(get_current_admin)):
    # get_current_admin 已检查 is_admin == True
    return await user_service.list_all()
```

---

## 🔄 中转接口域（relay/）

### 模块职责

- **OpenAI 兼容接口**：`POST /v1/chat/completions` + `GET /v1/models`
- **Anthropic 兼容接口**：`POST /v1/messages`
- **中转认证**：API Key 验证 + IP 白名单 + 可开关认证
- **可选 RAG**：`rag_enabled` 开关控制是否注入记忆上下文
- **记忆回写**：中转产生的对话也会保存到用户的记忆库

### 文件结构

```
relay/
├── router.py          # /v1/* + /admin/relay-settings/*
├── schemas.py         # OpenAIChatRequest/Response + AnthropicMessageRequest/Response
├── service.py         # 核心逻辑：认证 → 可选 RAG → 路由 → 格式转换
├── auth.py            # API Key 验证 + IP 白名单
└── settings.py        # relay_settings 表 CRUD + Redis 缓存
```

### 记忆注入实现（_inject_rag_context）

```python
# relay/service.py
def _inject_rag_context(
    chat_messages: list[ChatMessage],
    user_id: UUID,
    session_id: UUID | None,
    query: str
) -> list[ChatMessage]:
    """注入 RAG 记忆上下文，复用 retrieval pipeline。"""
    
    # 1. 无 session_id 时自动创建
    if session_id is None:
        new_session = create_session(SessionCreate(user_id=user_id, title=None))
        session_id = new_session.id
    
    # 2. 复用 retrieval service 检索记忆
    retrieved = retrieve_memories(RetrieveQuery(
        user_id=user_id,
        session_id=session_id,
        query=query,
    ))
    
    # 3. 无记忆直接返回
    if not retrieved:
        return chat_messages
    
    # 4. 格式化记忆文本
    docs_text = prompts.format_docs(retrieved)
    
    # 5. 注入到 system message
    augmented: list[ChatMessage] = []
    injected = False
    for msg in chat_messages:
        if msg.role == "system" and not injected:
            # 追加到现有 system message
            augmented.append(ChatMessage(
                role="system",
                content=f"{msg.content}\n{docs_text}",
            ))
            injected = True
        else:
            augmented.append(msg)
    
    # 6. 无 system message 则新建
    if not injected:
        augmented.insert(0, ChatMessage(
            role="system",
            content=f"{prompts.SYSTEM_PROMPT}\n{docs_text}",
        ))
    
    return augmented
```

### 中转请求扩展字段

**OpenAI 格式**：
```python
class OpenAIChatRequest(BaseModel):
    model: str
    messages: list[OpenAIChatMessage]
    stream: bool = False
    temperature: float | None = None
    max_tokens: int | None = None
    # 扩展字段：指定会话以使用 RAG
    session_id: str | None = None
```

**Anthropic 格式**：
```python
class AnthropicMessageRequest(BaseModel):
    model: str
    messages: list
    system: str | None = None
    stream: bool = False
    max_tokens: int = 4096
    temperature: float | None = None
    # 扩展字段：指定会话以使用 RAG
    session_id: str | None = None
```

### 中转完整流程（OpenAI 非流式）

```python
# relay/service.py
def chat_completions(req: OpenAIChatRequest, user_id: UUID | None) -> OpenAIChatResponse:
    # 1. 按 model 字段匹配 provider（精确 → 模糊 → active）
    provider = _resolve_provider(req.model)
    
    # 2. 转换为内部 ChatMessage
    chat_messages = _openai_messages_to_chat(req.messages)
    
    # 3. 检查 rag_enabled 开关
    cfg = relay_settings.get_settings()
    session_id = req.session_id
    
    if cfg.get("rag_enabled") and user_id:
        # 4. 提取最后一条用户消息作为查询
        last_user = next(
            (m.content for m in reversed(chat_messages) if m.role == "user"),
            ""
        )
        # 5. 注入 RAG 记忆
        chat_messages = _inject_rag_context(
            chat_messages,
            user_id,
            UUID(session_id) if session_id else None,
            last_user
        )
    
    # 6. 调用 LLM（复用 shared/llm）
    result = llm.chat_complete(
        chat_messages,
        provider=provider,
        max_tokens=req.max_tokens,
        temperature=req.temperature,
    )
    
    # 7. 回写记忆（如果 rag_enabled）
    if cfg.get("rag_enabled") and user_id and session_id:
        last_user = next(
            (m.content for m in reversed(req.messages) if m.role == "user"),
            ""
        )
        _writeback_memory(user_id, session_id, last_user, result)
    
    # 8. 转换为 OpenAI 格式返回
    return OpenAIChatResponse(
        id=_gen_id(),
        created=_now_ts(),
        model=req.model,
        choices=[OpenAIChoice(
            message=OpenAIChoiceMessage(content=result)
        )],
        usage=OpenAIUsage(),
    )
```

### rag_enabled 开关的 8 处使用

| 位置 | 功能 |
|------|------|
| `chat_completions()` | OpenAI 非流式，注入检查 |
| `chat_completions()` | OpenAI 非流式，回写检查 |
| `chat_completions_stream()` | OpenAI 流式，注入检查 |
| `chat_completions_stream()` | OpenAI 流式，回写检查 |
| `messages()` | Anthropic 非流式，注入检查 |
| `messages()` | Anthropic 非流式，回写检查 |
| `messages_stream()` | Anthropic 流式，注入检查 |
| `messages_stream()` | Anthropic 流式，回写检查 |

### API 接口（对外）

| 路由 | 方法 | 功能 | 认证 |
|------|------|------|------|
| `/v1/chat/completions` | POST | OpenAI 兼容对话 | 🎛️ 可开关 |
| `/v1/messages` | POST | Anthropic 兼容对话 | 🎛️ 可开关 |
| `/v1/models` | GET | 可用模型列表 | 🎛️ 可开关 |

### API 接口（管理员）

| 路由 | 方法 | 功能 | 认证 |
|------|------|------|------|
| `/admin/relay-settings` | GET | 获取中转设置 | 🔐 Admin |
| `/admin/relay-settings` | PUT | 更新中转设置 | 🔐 Admin |
| `/admin/relay-settings/api-keys` | POST | 生成 API Key | 🔐 Admin |
| `/admin/relay-settings/api-keys` | GET | 列出 API Keys | 🔐 Admin |
| `/admin/relay-settings/api-keys/{id}` | DELETE | 删除 API Key | 🔐 Admin |
| `/admin/relay-settings/api-keys/{id}/toggle` | PUT | 启用/禁用 Key | 🔐 Admin |

**中转设置数据结构**：
```sql
CREATE TABLE relay_settings (
    key TEXT PRIMARY KEY,
    value JSONB NOT NULL,
    updated_at TIMESTAMP NOT NULL DEFAULT NOW()
);

-- 初始配置
INSERT INTO relay_settings (key, value) VALUES
    ('auth_enabled', 'false'),  -- 默认关闭认证
    ('rag_enabled', 'false'),   -- 默认关闭 RAG
    ('ip_whitelist', '[]');     -- 默认无 IP 限制
```

**中转 API Keys 表**：
```sql
CREATE TABLE relay_api_keys (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    key_hash TEXT NOT NULL UNIQUE,  -- SHA-256 哈希
    key_prefix TEXT NOT NULL,       -- sk-relay-... 前 12 字符
    name TEXT,
    enabled BOOLEAN DEFAULT TRUE,
    created_at TIMESTAMP NOT NULL DEFAULT NOW(),
    last_used_at TIMESTAMP
);

-- 自动更新 last_used_at
CREATE OR REPLACE FUNCTION update_last_used_at()
RETURNS TRIGGER AS $$
BEGIN
    NEW.last_used_at = NOW();
    RETURN NEW;
END;
$$ LANGUAGE plpgsql;
```

### 认证流程（verify_relay_access）

```python
# relay/auth.py
def verify_relay_access(request: Request) -> UUID | None:
    """验证中转接口访问权限。"""
    settings = relay_settings.get_settings()
    
    # 1. IP 白名单检查（如果配置了）
    whitelist = settings.get("ip_whitelist", [])
    if whitelist:
        client_ip = request.client.host if request.client else ""
        if client_ip not in whitelist:
            raise HTTPException(status_code=403, detail="IP not in whitelist")
    
    # 2. 认证关闭 → 直接放行
    if not settings.get("auth_enabled", False):
        return None
    
    # 3. 提取 Bearer token
    auth_header = request.headers.get("Authorization", "")
    if not auth_header.startswith("Bearer "):
        raise HTTPException(status_code=401, detail="Missing API key")
    api_key = auth_header[7:]
    
    # 4. 验证 API Key（SHA-256 比对）
    user_id = _verify_api_key(api_key)
    if user_id is None:
        raise HTTPException(status_code=401, detail="Invalid API key")
    
    return user_id
```

---

## ⚙️ 模型配置域（model_config/）

### 模块职责

- **多 Provider 管理**：LLM / 嵌入 / 重排三类配置
- **API Key 加密**：Fernet 对称加密存储
- **激活切换**：每类同时只有一个 active 配置
- **Redis 缓存**：`get_active_provider()` 60秒缓存
- **测试连接**：验证配置是否可用

### 文件结构

```
model_config/
├── router.py          # /admin/model-configs/*
├── schemas.py         # ModelConfigCreate/Update/Response
├── repository.py      # PG CRUD + 激活切换
├── service.py         # get_active_provider() + get_provider_by_id/model_name
├── seed.py            # 启动时按 .env 自动种入默认配置
└── crypto.py          # Fernet 加密/解密
```

### 数据模型

```sql
CREATE TABLE model_configs (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    provider_type TEXT NOT NULL,  -- 'llm' / 'embedding' / 'reranker'
    name TEXT NOT NULL,
    base_url TEXT NOT NULL,
    api_key_encrypted TEXT NOT NULL,
    model_name TEXT NOT NULL,
    api_type TEXT DEFAULT 'openai',  -- 'openai' / 'anthropic'
    is_active BOOLEAN DEFAULT FALSE,
    enabled BOOLEAN DEFAULT TRUE,
    remark TEXT,
    created_at TIMESTAMP NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMP NOT NULL DEFAULT NOW(),
    
    -- 唯一约束：每类同时只有一个 active
    UNIQUE (provider_type, is_active) DEFERRABLE INITIALLY DEFERRED,
    -- 索引
    INDEX idx_model_configs_type (provider_type),
    INDEX idx_model_configs_active (provider_type, is_active) WHERE is_active = TRUE
);
```

### Fernet 加密机制

```python
# model_config/crypto.py
from cryptography.fernet import Fernet

def _get_fernet_key() -> bytes:
    """优先用 MODEL_CONFIG_FERNET_KEY，否则从 JWT_SECRET_KEY 派生。"""
    if config.MODEL_CONFIG_FERNET_KEY:
        return config.MODEL_CONFIG_FERNET_KEY.encode()
    
    # 从 JWT_SECRET_KEY 派生（向后兼容）
    import hashlib
    return hashlib.sha256(config.JWT_SECRET_KEY.encode()).digest()[:32]

_fernet = Fernet(_get_fernet_key())

def encrypt(plaintext: str) -> str:
    return _fernet.encrypt(plaintext.encode()).decode()

def decrypt(ciphertext: str) -> str:
    return _fernet.decrypt(ciphertext.encode()).decode()
```

### API 接口（管理员）

| 路由 | 方法 | 功能 | 认证 |
|------|------|------|------|
| `/admin/model-configs` | GET | 列出所有配置 | 🔐 Admin |
| `/admin/model-configs/{type}` | GET | 按类型列出 | 🔐 Admin |
| `/admin/model-configs` | POST | 创建配置 | 🔐 Admin |
| `/admin/model-configs/{id}` | PUT | 更新配置 | 🔐 Admin |
| `/admin/model-configs/{id}/activate` | PUT | 设为 active | 🔐 Admin |
| `/admin/model-configs/{id}/toggle` | PUT | 启用/禁用 | 🔐 Admin |
| `/admin/model-configs/{id}` | DELETE | 删除配置 | 🔐 Admin |
| `/admin/model-configs/test-connection` | POST | 测试连接 | 🔐 Admin |

---

## 🔗 模块间依赖关系

```
    chat → retrieval → memory
      ↓        ↓          ↓
   session  cache    embeddings
      ↓                   ↓
    auth              milvus + postgres
      ↑
    relay
      ↑
model_config
```

**依赖原则**：
- 所有模块依赖 `shared/` 基础设施
- `relay` 复用 `retrieval` + `memory` + `chat` 的核心逻辑
- `model_config` 被 `chat` + `relay` + `shared/llm` + `shared/embeddings` 依赖
- `retrieval` 不依赖 `chat`（单向依赖）
- `auth` 不依赖任何业务域（最底层）

**依赖原则**：
- 所有模块依赖 `shared/` 基础设施
- `retrieval` 不依赖 `chat`（单向依赖）
- `auth` 不依赖任何业务域（最底层）

---

## 📚 相关文档

- [数据模型与数据流](data-models-and-flow.md) - PostgreSQL/Milvus/Redis 详细结构
- [前端架构](frontend-architecture.md) - 前端如何调用这些 API
- [部署运维指南](deployment-guide.md) - 如何启动后端服务
