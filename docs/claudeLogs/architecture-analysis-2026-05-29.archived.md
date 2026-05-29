---
archived: true
archived_date: 2026-05-29
reason: 已拆分为多个独立文档，详见 docs/claudeLogs/ 目录
---

# ⚠️ 本文档已归档

本文档已于 2026-05-29 拆分为以下独立文档：

- [architecture-overview.md](architecture-overview.md) - 项目概览、技术栈、目录结构、快速开始
- [backend-modules.md](backend-modules.md) - 后端模块详解（auth/session/memory/retrieval/chat/admin）
- [data-models-and-flow.md](data-models-and-flow.md) - 数据模型（PostgreSQL/Milvus/Redis）+ 核心数据流（RAG 链路）
- [frontend-architecture.md](frontend-architecture.md) - 前端架构（React 组件、状态管理、SSE）
- [deployment-guide.md](deployment-guide.md) - 部署运维（Docker Compose、环境变量、健康检查）
- [troubleshooting.md](troubleshooting.md) - 问题排查（已知问题、优化方向、常见错误）

请查阅上述文档获取最新信息。

---

# AI Agent 高相关记忆系统 - 完整架构分析报告（已归档）

> 生成时间：2026-05-29  
> 分析范围：项目整体架构、技术栈、数据流、安全设计  
> 当前阶段：第 3.5 阶段已完成（前端界面开发）

---

## 📊 项目概览

### 基本信息
- **项目名称**：AI Agent Memory System（AI Agent 高相关记忆系统）
- **版本**：v0.1.0
- **开发阶段**：第 3.5 阶段已完成（前端界面），第四阶段待启动（可观测性与优化）
- **代码规模**：
  - 后端：79 个 Python 文件，约 1,348 行核心代码
  - 前端：25+ 个 TypeScript/TSX 文件
  - 数据库迁移：4 个 SQL 文件
- **技术栈**：Python 3.11 + FastAPI + React 18 + TypeScript + Docker Compose

### 核心目标
解决 AI 对话系统的**长会话上下文窗口受限**与**无关历史干扰回答质量**问题，通过：
1. **自动存储**：会话记录双写（PostgreSQL + Milvus）
2. **智能检索**：多阶段向量检索（粗召回 → 精排 → 过滤）
3. **精准注入**：高相关记忆注入 Prompt，提升回答质量

---

## 🏗️ 系统架构

### 1. 整体架构（三层设计）

```
┌─────────────────────────────────────────────────────────────┐
│                    用户交互层                                  │
│  ┌──────────────┐  ┌──────────────┐  ┌──────────────┐      │
│  │  Web UI      │  │  Mobile App  │  │  API Client  │      │
│  │ (React SPA)  │  │  (规划中)     │  │  (第三方)     │      │
│  └──────────────┘  └──────────────┘  └──────────────┘      │
└─────────────────────────────────────────────────────────────┘
                            ↓ HTTP/SSE
┌─────────────────────────────────────────────────────────────┐
│                    Agent 核心层                               │
│  ┌──────────────┐  ┌──────────────┐  ┌──────────────┐      │
│  │ 会话管理器    │→│ 记忆检索器    │→│ LLM 推理引擎  │      │
│  │ (Session)    │  │ (Retrieval)  │  │ (Chat)       │      │
│  └──────────────┘  └──────────────┘  └──────────────┘      │
│         ↓                  ↓                  ↓              │
│  ┌──────────────────────────────────────────────────┐      │
│  │           记忆写回（Memory Writeback）            │      │
│  └──────────────────────────────────────────────────┘      │
└─────────────────────────────────────────────────────────────┘
                            ↓
┌─────────────────────────────────────────────────────────────┐
│                    知识库层                                   │
│  ┌──────────────┐  ┌──────────────┐  ┌──────────────┐      │
│  │ PostgreSQL   │  │   Milvus     │  │    Redis     │      │
│  │ (结构化数据)  │  │  (向量数据)   │  │ (短期缓存)    │      │
│  └──────────────┘  └──────────────┘  └──────────────┘      │
└─────────────────────────────────────────────────────────────┘
```

### 2. 容器化部署架构（Docker Compose）

**7 个容器服务**：
- `admin-web`：前端 Nginx 容器（端口 3000）
- `app`：FastAPI 后端容器（端口 8000）
- `postgres`：PostgreSQL 16（端口 5432）
- `redis`：Redis 7（端口 6379）
- `milvus`：Milvus 2.4 向量数据库（端口 19530）
- `etcd`：Milvus 元数据存储
- `minio`：Milvus 对象存储（端口 9000/9001）

**容器依赖关系**：
```
etcd + minio → milvus → app → admin-web
postgres + redis ────────┘
```

**资源限制**：
- app: 2G / 1G (limit/reserve)
- milvus: 4G / 2G
- postgres: 512M / 256M
- redis: 512M / 128M (maxmemory 256MB, LRU 淘汰)
- admin-web: 256M / 128M

**网络**：`agent-memory-network` (bridge)

**数据卷**：
- `postgres_data`：PostgreSQL 数据持久化
- `redis_data`：Redis AOF 持久化
- `milvus_data`：Milvus 向量数据
- `etcd_data`：etcd 元数据
- `minio_data`：MinIO 对象存储

---

## 🗂️ 后端架构详解

### 1. 目录结构（纵切业务域 / DDD-lite）

采用 **Vertical Slice / DDD-lite** 风格：一个业务域 = `app/modules/` 下的一个自包含子目录。

```
app/
├── main.py                    # FastAPI 入口，路由注册
├── shared/                    # 共享基础设施层
│   ├── config.py              # 环境变量配置（python-dotenv）
│   ├── db.py                  # SQLAlchemy Core 引擎
│   ├── database.py            # Redis 客户端
│   ├── milvus.py              # Milvus 集合管理
│   ├── http_client.py         # httpx 单例连接池
│   ├── embeddings.py          # 远程嵌入 API（LRU + Redis 双层缓存）
│   ├── reranker.py            # 远程重排 API
│   ├── llm.py                 # OpenAI 兼容 LLM 调用（同步 + 流式）
│   ├── prompts.py             # Prompt 模板（SYSTEM_PROMPT + 记忆注入）
│   ├── migrations.py          # 启动期幂等迁移
│   ├── exceptions.py          # 自定义异常（AppError / RemoteServiceError）
│   ├── middleware.py          # 请求日志中间件
│   └── logging_config.py      # 日志配置（console / json）
│
├── modules/                   # 业务域（纵切）
│   ├── auth/                  # 认证域
│   │   ├── router.py          # POST /auth/login
│   │   ├── schemas.py         # LoginRequest / TokenResponse
│   │   ├── security.py        # JWT encode/decode + bcrypt 密码哈希
│   │   └── dependencies.py    # get_current_user / get_current_admin
│   │
│   ├── session/               # 会话域
│   │   ├── router.py          # CRUD /sessions
│   │   ├── models.py          # SQLAlchemy Table 定义
│   │   ├── schemas.py         # Pydantic 模型
│   │   ├── repository.py      # 数据访问层（PG 操作）
│   │   └── service.py         # 业务逻辑层
│   │
│   ├── memory/                # 记忆域
│   │   ├── router.py          # CRUD /memories + 导出（JSON/CSV）
│   │   ├── models.py          # memories 表定义
│   │   ├── schemas.py         # MemoryCreate / MemoryResponse
│   │   ├── repository.py      # PG/Milvus 双写 + 向量检索
│   │   ├── service.py         # 重要性评分 + 归档 + 提炼
│   │   └── cache.py           # Redis 短期记忆缓存（最近 N 轮）
│   │
│   ├── retrieval/             # 检索域（无 HTTP 路由，纯业务能力）
│   │   ├── pipeline.py        # 多阶段检索流水线（粗召回→精排→过滤）
│   │   ├── filters.py         # 时间衰减 + 去重 + 冲突解决
│   │   ├── schemas.py         # RetrieveQuery / RetrievedMemory
│   │   └── service.py         # 对外唯一入口 retrieve_memories()
│   │
│   ├── chat/                  # 对话域
│   │   ├── router.py          # POST /chat（流式 SSE + 非流式 JSON）
│   │   ├── schemas.py         # ChatRequest / ChatResponse
│   │   ├── chain.py           # RAG 四步纯函数管道
│   │   └── service.py         # chat_sync / chat_stream
│   │
│   └── admin/                 # 管理员域
│       ├── router.py          # 用户管理 / 统计 / 归档 / 提炼
│       └── schemas.py         # UserResponse / ArchiveResponse
│
└── tasks/                     # 定时任务（已改为手动触发接口）
```

### 2. 核心数据流（RAG 链路）

#### 2.1 写路径（记忆存储）

```python
# 用户发送消息 "你好"
POST /chat
  ↓
chat/router.py → chat/service.chat_stream()
  ↓
chain.retrieve_step()  # 检索相关历史（必要时创建新会话）
  ↓
chain.build_step()     # 构建 Prompt（系统提示 + 相关记忆 + 当前问题）
  ↓
chain.generate_step_stream()  # LLM 流式生成
  ↓ (逐 token 推送 SSE)
event: delta  data: {"text":"你"}
event: delta  data: {"text":"好"}
  ↓
chain.writeback_step()  # 回写记忆
  ↓
memory/service.save_memory()
  ├─ 计算重要性评分（基础 0.5 + 关键词触发 + 实体数量 + 情感强度）
  ├─ 生成嵌入向量（embeddings.embed(user_query + ai_response)）
  └─ memory/repository.create()
      ├─→ PostgreSQL: INSERT INTO memories (...)
      └─→ Milvus: collection.insert([{memory_id, user_id, session_id, embedding}])
  ↓
event: meta   data: {"session_id":"...", "memory_id":"...", "turn_id":1, "retrieved_memory_ids":[]}
event: done   data: {}
```

#### 2.2 读路径（记忆检索）

```python
# 检索查询 "如何部署"
retrieval/service.retrieve_memories(
    query="如何部署", 
    user_id=UUID("..."), 
    session_id=UUID("...")
)
  ↓
1. Redis 短期缓存查询（最近 10 轮）
   key = f"recent:{user_id}:{session_id}"
   ├─ 命中 → 强制高相关（relevance_score=1.0）
   └─ 未命中 → 继续多阶段检索
  ↓
2. 粗召回（Milvus 向量相似度）
   embeddings.embed("如何部署") → [1024 维向量]
   milvus.search(
       collection="agent_memories",
       data=[vector],
       filter=f"user_id == '{user_id}' && session_id == '{session_id}'",
       limit=50,
       metric_type="COSINE"
   ) → 50 条候选
  ↓
3. 精排（BGE Reranker v2-m3）
   reranker.rerank(
       query="如何部署",
       documents=[50 条候选的 user_query + ai_response]
   ) → 按交叉编码器分数重新排序
   取 top 10-20
  ↓
4. 过滤（filters.py）
   ├─ 相似度阈值：score < 0.6 丢弃
   ├─ 时间衰减：created_at > 1 年 且 score < 0.85 丢弃
   ├─ 去重：内容相似度 > 0.9 只保留最新（embeddings 余弦相似度）
   ├─ 冲突解决：同问题新旧答案只保留最新
   ├─ 归档过滤：is_archived=true 自动过滤
   └─ 排除已注入：当前会话已出现过的记忆不重复注入
  ↓
5. 排序截断
   按 relevance_score × importance_score 降序
   取 top 3-8 条
  ↓
返回 List[RetrievedMemory]
```

### 3. 数据模型

#### 3.1 PostgreSQL 表结构

```sql
-- users 表（用户）
CREATE TABLE users (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    username VARCHAR(50) UNIQUE NOT NULL,
    password_hash VARCHAR(255),      -- 第三阶段新增（bcrypt）
    is_admin BOOLEAN DEFAULT FALSE,  -- 第三阶段新增
    created_at TIMESTAMP NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMP NOT NULL DEFAULT NOW()
);

-- sessions 表（会话）
CREATE TABLE sessions (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    title VARCHAR(100),
    created_at TIMESTAMP NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMP NOT NULL DEFAULT NOW()
);

-- memories 表（记忆单元）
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
    is_archived BOOLEAN DEFAULT FALSE,  -- 第三阶段新增（归档标记）
    is_pinned BOOLEAN DEFAULT FALSE,    -- 第四阶段新增（置顶标记）
    created_at TIMESTAMP NOT NULL DEFAULT NOW()
);

-- 索引
CREATE INDEX idx_memories_user_session ON memories (user_id, session_id, turn_id);
CREATE INDEX idx_memories_importance ON memories (importance_score DESC);
CREATE INDEX idx_sessions_user_updated ON sessions (user_id, updated_at DESC);
```

#### 3.2 Milvus 集合结构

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

**双写一致性保证**：
- PostgreSQL 先写（获取 memory_id）
- Milvus 后写（使用同一 memory_id）
- 失败时仅日志告警，不回滚 PG（最终一致性）

#### 3.3 Redis 缓存结构

```python
# 短期记忆缓存（最近 N 轮）
key = f"recent:{user_id}:{session_id}"
value = JSON([
    {"memory_id": "...", "user_query": "...", "ai_response": "...", "turn_id": 1},
    {"memory_id": "...", "user_query": "...", "ai_response": "...", "turn_id": 2},
    # ... 最多 10 轮（REDIS_RECENT_TURNS_LIMIT）
])
TTL = 3600 秒

# 嵌入向量缓存（LRU + Redis 双层）
key = f"embed:{model}:{sha256(text)}"
value = JSON([0.123, -0.456, ...])  # 1024 维向量
TTL = 7 天
```

**缓存命中率统计**：
```python
{
    "lru_hit": 150,      # 内存 LRU 命中
    "redis_hit": 30,     # Redis 命中
    "miss": 20,          # 未命中（需远程调用）
    "hit_rate_pct": 90.0 # 总命中率
}
```

### 4. API 接口清单

| 路由 | 方法 | 功能 | 认证 | 状态 |
|---|---|---|---|---|
| `/health` | GET | 健康检查 | ❌ | ✅ |
| `/auth/login` | POST | 用户登录（返回 JWT token） | ❌ | ✅ |
| `/sessions` | GET | 会话列表（分页） | ✅ | ✅ |
| `/sessions` | POST | 创建会话 | ✅ | ✅ |
| `/sessions/{id}` | GET | 会话详情 | ✅ | ✅ |
| `/chat` | POST | 对话（流式 SSE / 非流式 JSON） | ✅ | ✅ |
| `/memories` | GET | 记忆列表（分页/过滤/搜索） | ✅ | ✅ |
| `/memories/{id}` | GET | 记忆详情 | ✅ | ✅ |
| `/memories/{id}` | PUT | 更新记忆（importance_score / is_pinned） | ✅ | ✅ |
| `/memories/{id}` | DELETE | 删除记忆 | ✅ | ✅ |
| `/memories/export` | GET | 导出记忆（JSON/CSV） | ✅ | ✅ |
| `/admin/users` | GET | 用户列表 | 🔐 Admin | ✅ |
| `/admin/users` | POST | 创建用户 | 🔐 Admin | ✅ |
| `/admin/users/{id}` | DELETE | 删除用户 | 🔐 Admin | ✅ |
| `/admin/stats` | GET | 系统统计（用户数/会话数/记忆数） | 🔐 Admin | ✅ |
| `/admin/memories` | GET | 全局记忆查询（跨用户） | 🔐 Admin | ✅ |
| `/admin/archive` | POST | 归档低重要性记忆（手动触发） | 🔐 Admin | ✅ |
| `/admin/refine` | POST | 提炼合并记忆（手动触发） | 🔐 Admin | ✅ |

**认证机制**：
- JWT Token（HS256，30 天有效期）
- Header: `Authorization: Bearer <token>`
- 用户隔离：`user_id` 从 token 提取，不接受请求参数传递

**默认账号**：
- 管理员：username=`admin`, password=`admin123`
- 普通用户：password=`password123`

### 5. 远程服务依赖

```
┌─────────────────────────────────────────────────────────────┐
│              远程 API 服务（New API Gateway）                 │
│          http://111.229.22.125:3001/v1                       │
│                                                              │
│  ┌────────────────┐  ┌────────────────┐  ┌──────────────┐  │
│  │  Embedding API │  │  Reranker API  │  │   LLM API    │  │
│  │ /v1/embeddings │  │  /v1/rerank    │  │/v1/chat/...  │  │
│  └────────────────┘  └────────────────┘  └──────────────┘  │
│                                                              │
│  模型：                                                       │
│  - text-embedding-v4 (1024 维)                              │
│  - deepseek-v4-pro (LLM)                                    │
│                                                              │
│  协议：OpenAI 兼容                                            │
│  认证：Bearer Token                                          │
│  超时：30s (embedding/reranker), 60s (llm)                 │
└─────────────────────────────────────────────────────────────┘
```

**关键配置**：
```bash
EMBEDDING_API_BASE_URL=http://111.229.22.125:3001/v1
EMBEDDING_MODEL=text-embedding-v4
EMBEDDING_DIM=1024

LLM_API_BASE_URL=http://111.229.22.125:3001/v1
LLM_MODEL=deepseek-v4-pro
LLM_STREAM_ENABLED=true
```

**注意事项**：
- ⚠️ base URL 必须包含 `/v1` 路径（否则会请求到 Web UI 而非 API）
- ⚠️ `LLM_API_KEY` 留空时自动 fallback 到 `EMBEDDING_API_KEY`

---

## 🎨 前端架构详解

### 1. 技术栈

```
React 18.3.1
├── TypeScript 5.4
├── Vite 5.1 (构建工具)
├── React Router 6.22 (路由)
├── Zustand 4.5 (状态管理)
├── Ant Design 5.15 (UI 组件库)
├── Axios 1.6 (HTTP 客户端)
└── @microsoft/fetch-event-source 2.0 (SSE 客户端)
```

### 2. 目录结构

```
admin-web/src/
├── main.tsx                   # React 入口
├── App.tsx                    # 路由配置
├── api/                       # API 封装层
│   ├── client.ts              # Axios 实例 + 拦截器（自动注入 token）
│   ├── auth.ts                # 登录接口
│   ├── sessions.ts            # 会话接口
│   ├── chat.ts                # 对话接口（含 SSE 配置）
│   └── memories.ts            # 记忆接口
│
├── stores/                    # Zustand 状态管理
│   ├── authStore.ts           # 认证状态（token / user / login / logout）
│   └── sessionStore.ts        # 会话状态（当前会话 / 列表 / 创建）
│
├── hooks/                     # 自定义 Hooks
│   └── useSSE.ts              # SSE 连接管理（fetchEventSource 封装）
│
├── components/                # 通用组件
│   ├── Layout/                # 布局组件（Header + Sidebar + Content）
│   ├── ProtectedRoute.tsx     # 路由守卫（未登录重定向）
│   ├── StreamMessage.tsx      # 流式消息渲染
│   └── ErrorBoundary/         # 错误边界
│
├── pages/                     # 页面组件
│   ├── Login/                 # 登录页
│   ├── Sessions/              # 会话列表页
│   └── Chat/                  # 对话页
│       ├── index.tsx
│       ├── components/
│       │   ├── ChatHeader.tsx      # 会话标题
│       │   ├── MessageList.tsx     # 消息列表
│       │   └── MessageInput.tsx    # 输入框
│       └── hooks/
│           └── useChatSession.ts   # 对话业务逻辑
│
├── types/                     # TypeScript 类型定义
│   └── api.ts                 # 后端 API 类型（与 Pydantic 对齐）
│
└── utils/                     # 工具函数
    ├── storage.ts             # localStorage 封装（token 存取）
    └── constants.ts           # 常量配置（API_BASE_URL）
```

### 3. 状态管理（Zustand）

```typescript
// authStore.ts
interface AuthState {
  token: string | null;
  user: { user_id: string; username: string; is_admin: boolean } | null;
  login: (token: string, user: User) => void;
  logout: () => void;
}

// sessionStore.ts
interface SessionState {
  sessions: Session[];
  currentSessionId: string | null;
  fetchSessions: () => Promise<void>;
  createSession: () => Promise<string>;
  setCurrentSession: (id: string) => void;
}
```

**持久化**：
- `authStore.token` → `localStorage.getItem('token')`
- 页面刷新时自动恢复登录状态

### 4. SSE 流式对话实现

```typescript
// 1. 前端发起 SSE 连接
const config = getChatStreamConfig(sessionId, "你好");
// config = {
//   url: "/chat",
//   body: { session_id: "...", message: "你好", stream: true }
// }

// 2. useSSE Hook 处理连接
fetchEventSource(url, {
  method: 'POST',
  headers: {
    'Content-Type': 'application/json',
    'Authorization': `Bearer ${token}`
  },
  body: JSON.stringify(body),
  onmessage: (event) => {
    // event.event = "delta" | "meta" | "done" | "error"
    // event.data = JSON 字符串
  }
});

// 3. 业务层解析 SSE 帧
const handleSSEMessage = (event: EventSourceMessage) => {
  const eventType = event.event || 'message';
  const data = JSON.parse(event.data);
  
  if (eventType === 'delta') {
    setCurrentAIMessage(prev => prev + data.text);  // 逐字追加
  } else if (eventType === 'meta') {
    // 存储 memory_id / turn_id / retrieved_memory_ids
    metaInfoRef.current = { memory_id: data.memory_id, turn_id: data.turn_id };
  } else if (eventType === 'done') {
    // 将完整消息存入历史列表
    setMessages(prev => [...prev, {
      id: metaInfoRef.current.memory_id,
      role: 'assistant',
      content: currentAIMessage,
      timestamp: new Date().toISOString()
    }]);
  } else if (eventType === 'error') {
    message.error(data.message);
  }
};
```

**SSE 帧格式（后端）**：
```
event: delta
data: {"text":"你"}

event: delta
data: {"text":"好"}

event: meta
data: {"session_id":"...","memory_id":"...","turn_id":1,"retrieved_memory_ids":[]}

event: done
data: {}
```

### 5. 路由配置

```typescript
<Routes>
  <Route path="/login" element={<Login />} />
  <Route element={<ProtectedRoute />}>
    <Route path="/" element={<Navigate to="/sessions" />} />
    <Route path="/sessions" element={<Sessions />} />
    <Route path="/chat/:sessionId" element={<Chat />} />
  </Route>
</Routes>
```

**路由守卫逻辑**：
- 未登录 → 重定向到 `/login`
- 已登录 → 允许访问受保护路由
- Token 存储在 `localStorage`

### 6. 构建与部署

```dockerfile
# Dockerfile（多阶段构建）
FROM node:18-alpine AS builder
WORKDIR /app
COPY package*.json ./
RUN npm ci
COPY . .
RUN npm run build

FROM nginx:alpine
COPY --from=builder /app/dist /usr/share/nginx/html
COPY nginx/default.conf /etc/nginx/conf.d/default.conf
EXPOSE 80
```

**Nginx 配置**：
```nginx
server {
    listen 80;
    root /usr/share/nginx/html;
    
    # SPA fallback
    location / {
        try_files $uri $uri/ /index.html;
    }
    
    # API 反向代理
    location /api/ {
        proxy_pass http://app:8000/;
        proxy_http_version 1.1;
        proxy_set_header Connection "";
    }
}
```

---

## 🔐 安全架构

### 1. 认证与授权

```
┌─────────────────────────────────────────────────────────────┐
│                   JWT 认证流程                                │
│                                                              │
│  1. 用户登录                                                  │
│     POST /auth/login                                         │
│     { username: "admin", password: "admin123" }             │
│       ↓                                                      │
│     验证密码（bcrypt.checkpw）                                │
│       ↓                                                      │
│     生成 JWT Token                                           │
│     {                                                        │
│       "user_id": "...",                                      │
│       "username": "admin",                                   │
│       "is_admin": true,                                      │
│       "exp": 1234567890  # 30 天后过期                       │
│     }                                                        │
│       ↓                                                      │
│     返回 { access_token: "eyJ...", token_type: "bearer" }   │
│                                                              │
│  2. 后续请求                                                  │
│     Header: Authorization: Bearer eyJ...                     │
│       ↓                                                      │
│     Depends(get_current_user) 解析 Token                     │
│       ↓                                                      │
│     提取 user_id / username / is_admin                       │
│       ↓                                                      │
│     注入到路由函数参数 current_user: dict                     │
│                                                              │
│  3. 管理员接口                                                │
│     Depends(get_current_admin)                              │
│       ↓                                                      │
│     检查 is_admin == True                                    │
│       ↓                                                      │
│     否则返回 403 Forbidden                                   │
└─────────────────────────────────────────────────────────────┘
```

### 2. 数据隔离

**多租户隔离策略**：
- 所有 `service` 层接口必须接收 `user_id` 参数
- `user_id` 从 JWT token 提取，**不接受请求体传递**
- 数据库查询强制过滤 `WHERE user_id = ?`
- Milvus 检索强制过滤 `expr = "user_id == '...'"`

**示例**：
```python
# ❌ 错误：从请求体读取 user_id（可被伪造）
@router.post("/memories")
def create_memory(req: MemoryCreate):
    save_memory(req)  # req.user_id 可被客户端伪造

# ✅ 正确：从 JWT token 提取 user_id
@router.post("/memories")
def create_memory(
    req: MemoryCreate,
    current_user: dict = Depends(get_current_user)
):
    user_id = current_user["user_id"]
    save_memory(req, user_id=user_id)  # 强制使用 token 中的 user_id
```

### 3. 安全配置

```python
# JWT 密钥（生产环境必须修改）
JWT_SECRET_KEY = "your-secret-key-change-in-production-min-32-chars"
JWT_ALGORITHM = "HS256"
JWT_EXPIRE_DAYS = 30

# 密码哈希（bcrypt，成本因子 12）
password_hash = bcrypt.hashpw(password.encode('utf-8'), bcrypt.gensalt())

# CORS（生产环境应限制 origins）
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # ⚠️ 生产环境改为具体域名
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)
```

### 4. 安全检查清单

- [x] JWT Token 有效期限制（30 天）
- [x] 密码 bcrypt 哈希存储
- [x] 用户数据强制隔离（user_id 从 token 提取）
- [x] 管理员权限检查（is_admin）
- [ ] HTTPS 强制跳转（生产环境，任务 5.2）
- [ ] Rate Limiting（生产环境，任务 5.2）
- [ ] SQL 注入防护（使用参数化查询，已实现）
- [ ] XSS 防护（前端输入转义，已实现）
- [x] CSRF 防护（JWT 无需 CSRF token）

---

## 📈 性能优化策略

### 1. 嵌入向量缓存（双层架构）

```python
# 第一层：内存 LRU（1024 条，~4MB）
_lru: OrderedDict[str, list[float]] = OrderedDict()

# 第二层：Redis（7 天 TTL）
key = f"embed:{model}:{sha256(text)}"

# 查询流程
def _cache_lookup(text: str) -> list[float] | None:
    key = _cache_key(text)
    vec = _lru_get(key)          # 先查内存
    if vec is not None:
        return vec
    vec = _redis_get(key)        # 再查 Redis
    if vec is not None:
        _lru_put(key, vec)       # 回填内存
        return vec
    return None                  # 未命中，需远程调用
```

**命中率统计**：
- LRU 命中：热点查询（同一会话内重复）
- Redis 命中：跨会话共享（不同用户问相同问题）
- 未命中：首次查询

### 2. 短期记忆缓存（Redis）

```python
# 最近 N 轮对话缓存
key = f"recent:{user_id}:{session_id}"
value = JSON([最近 10 轮])
TTL = 3600 秒

# 检索时优先级
1. Redis 短期缓存（relevance_score=1.0，强制高相关）
2. Milvus 向量检索（需要嵌入 + 搜索）
```

**收益**：
- 避免重复嵌入计算
- 减少 Milvus 查询压力
- 提升检索速度（内存 vs 网络 + 向量搜索）

### 3. 批量操作优化

```python
# 嵌入批量去重
def embed_batch(texts: list[str]) -> list[list[float]]:
    # 1. 先查缓存
    # 2. 批内去重（相同文本只调用一次）
    # 3. 按 EMBEDDING_BATCH_SIZE 分片调用
    # 4. 结果按入参顺序回填 + 写回缓存
```

### 4. 数据库索引

```sql
-- 高频查询索引
CREATE INDEX idx_memories_user_session ON memories (user_id, session_id, turn_id);
CREATE INDEX idx_memories_importance ON memories (importance_score DESC);
CREATE INDEX idx_sessions_user_updated ON sessions (user_id, updated_at DESC);
```

### 5. 连接池管理

```python
# httpx 单例连接池（避免重复创建）
_client: httpx.Client | None = None

def get_client() -> httpx.Client:
    global _client
    if _client is None:
        _client = httpx.Client(
            timeout=30.0,
            limits=httpx.Limits(max_connections=100, max_keepalive_connections=20)
        )
    return _client
```

### 6. 第四阶段优化规划

- [ ] 向量索引升级（IVF_FLAT → HNSW，提升检索速度）
- [ ] 向量量化（Float32 → Int8，减少存储 75%）
- [ ] 查询结果缓存（Redis 缓存检索结果）
- [ ] 动态上下文窗口（根据 token 预算动态调整注入记忆数量）
- [ ] 批量写入优化（Milvus 批量 insert）

---

## 🚀 部署架构

### 1. 开发环境

```bash
# 启动所有服务
docker-compose up -d

# 服务地址
- 前端：http://localhost:3000
- 后端：http://localhost:8000
- Milvus 控制台：http://localhost:9091
- PostgreSQL：localhost:5432
- Redis：localhost:6379
```

### 2. 生产环境（规划中，任务 5.2）

```
┌─────────────────────────────────────────────────────────────┐
│                   Nginx 反向代理                              │
│                   (HTTPS + Rate Limiting)                    │
└─────────────────────────────────────────────────────────────┘
                            ↓
┌─────────────────────────────────────────────────────────────┐
│                   Docker Swarm / K8s                         │
│  ┌──────────────┐  ┌──────────────┐  ┌──────────────┐      │
│  │  admin-web   │  │     app      │  │     app      │      │
│  │   (x1)       │  │   (x3)       │  │   (x3)       │      │
│  └──────────────┘  └──────────────┘  └──────────────┘      │
└─────────────────────────────────────────────────────────────┘
                            ↓
┌─────────────────────────────────────────────────────────────┐
│                   数据层（高可用）                             │
│  ┌──────────────┐  ┌──────────────┐  ┌──────────────┐      │
│  │ PostgreSQL   │  │   Milvus     │  │    Redis     │      │
│  │  (主从复制)   │  │  (集群模式)   │  │  (哨兵模式)   │      │
│  └──────────────┘  └──────────────┘  └──────────────┘      │
└─────────────────────────────────────────────────────────────┘
```

### 3. 监控与日志（任务 4.3）

```
┌─────────────────────────────────────────────────────────────┐
│                   Prometheus + Grafana                       │
│  - API 请求延迟 / QPS                                         │
│  - 嵌入缓存命中率                                              │
│  - Milvus 检索耗时                                            │
│  - 数据库连接池状态                                            │
└─────────────────────────────────────────────────────────────┘
                            ↓
┌─────────────────────────────────────────────────────────────┐
│                   ELK / Loki                                 │
│  - 应用日志（INFO / ERROR）                                   │
│  - 请求日志（access log）                                     │
│  - 异常堆栈追踪                                               │
└─────────────────────────────────────────────────────────────┘
```

---

## 🔄 开发流程

### 1. 分支策略

```
main (生产)
  ↑
  └─ develop (开发)
       ↑
       ├─ feature/xxx (功能分支)
       ├─ bugfix/xxx (修复分支)
       └─ hotfix/xxx (紧急修复)
```

### 2. 提交规范

```
feat: 新功能
fix: 修复 bug
docs: 文档更新
style: 代码格式调整
refactor: 重构
test: 测试相关
chore: 构建/工具链相关
```

### 3. 测试策略（任务 4.2）

```
tests/
├── unit/                      # 单元测试
│   └── modules/
│       ├── memory/            # 记忆域测试
│       ├── retrieval/         # 检索域测试
│       └── chat/              # 对话域测试
│
└── integration/               # 集成测试
    ├── test_rag_pipeline.py   # RAG 链路端到端
    └── test_auth_flow.py      # 认证流程
```

**测试覆盖率目标**：
- 单元测试：> 80%
- 集成测试：核心流程 100%

---

## 📝 已知问题与解决方案

### 1. 前后端对齐问题（已修复）

| 问题 | 根因 | 修复方案 | 状态 |
|---|---|---|---|
| **422 错误** | 前端用 query string 传参，后端期望 JSON body；字段名不一致（`user_query` vs `message`） | 修改前端 4 个文件，对齐后端 schema + SSE 帧格式 | ✅ |
| **嵌入 API 错误** | `.env` 中 `EMBEDDING_API_BASE_URL` 缺少 `/v1` 路径 | 修改为 `http://111.229.22.125:3001/v1` | ✅ |
| **SSE 帧解析错误** | 前端按 `data.type` 解析，后端用 `event: delta/meta/done` | 修改前端解析逻辑，使用 `event.event` 字段 | ✅ |

详见：[docs/claudeLogs/frontend-backend-alignment-fixes.md](frontend-backend-alignment-fixes.md)

### 2. 设计文档已知瑕疵

设计文档示例代码中存在以下不可照搬的问题：

1. **错误的时间戳获取**：使用 `torch.cuda.Event().elapsed_time()`（CUDA 计时 API），应改为 `datetime.utcnow().isoformat()`
2. **缺少 user_id / session_id 字段**：示例未写入 Milvus 过滤字段，实际必须包含
3. **返回值错误**：`Document` 对象无 `id` 字段，需从 `add_documents` 返回值获取
4. **未写 PostgreSQL**：示例只演示 Milvus，实际需双写
5. **重排序未应用阈值**：示例只截断 `top_k`，未按 `score > 0.6` 过滤

**处理原则**：遇到与文档不一致的现实约束，以工程合理性为准。

---

## 🎯 后续优化方向

### 1. 功能增强（第四阶段及以后）

- [ ] 知识图谱（长期记忆结构化）
- [ ] 多模态记忆（图片 / 音频 / 视频）
- [ ] 联邦学习（多用户知识共享）
- [ ] 记忆推荐（主动提醒相关历史）
- [ ] 记忆可视化（时间线 / 关系图）

### 2. 性能优化（任务 4.1）

- [ ] 向量索引升级（HNSW / GPU 加速）
- [ ] 向量量化（Int8，减少存储 75%）
- [ ] 分布式部署（Milvus 集群 / PG 主从）
- [ ] CDN 加速（前端静态资源）
- [ ] 查询缓存（Redis 缓存检索结果）

### 3. 可观测性（任务 4.3）

- [ ] Prometheus 指标采集
- [ ] Grafana 监控面板
- [ ] 分布式追踪（Jaeger / Zipkin）
- [ ] 日志聚合（ELK / Loki）
- [ ] 告警规则（Alertmanager）

### 4. 测试完善（任务 4.2）

- [ ] 单元测试（目标覆盖率 > 80%）
- [ ] 集成测试（核心流程 100%）
- [ ] 性能测试（Locust 压测）
- [ ] 准确率测试（检索质量评估）

---

## 📚 参考文档

- [AI Agent高相关记忆系统设计方案.md](../AI%20Agent高相关记忆系统设计方案.md)
- [AI Agent高相关记忆系统可直接执行开发任务清单.md](../AI%20Agent高相关记忆系统可直接执行开发任务清单.md)
- [DOCKER_COMPOSE_OPTIMIZATION.md](../DOCKER_COMPOSE_OPTIMIZATION.md)
- [deployment.md](../deployment.md)
- [monitoring.md](../monitoring.md)
- [production-checklist.md](../production-checklist.md)

---

## 🔗 相关链接

- **项目仓库**：（待填写）
- **在线演示**：（待部署）
- **API 文档**：http://localhost:8000/docs（FastAPI 自动生成）
- **Milvus 控制台**：http://localhost:9091

---

**文档维护**：本文档应随项目演进持续更新，建议每完成一个阶段后同步修订。