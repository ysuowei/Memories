# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

> 本文件全程使用中文，与项目设计文档及用户沟通约定保持一致。

---

## 一、项目现状（重要：先读这里再动手）

- **当前阶段**：**第 3.5 阶段已完成**（前端界面开发）；**第三阶段已完成**（高级检索与管理，含 3.1 / 3.2 / 3.3 / 3.4，共 12 个子任务）；**第四阶段尚未开始**（可观测性与优化）。
- **仓库内容**：`docs/` 设计文档 + 完整功能实现（`app/modules/{memory,session,retrieval,chat,auth,admin}` 已实现）+ Docker 四件套（Milvus / PostgreSQL / Redis + app 服务 + **前端服务**）+ 远程嵌入 / 重排 / LLM 接入（OpenAI 兼容协议）+ JWT 认证 + 记忆管理 API + 管理员接口 + **React 前端界面**。`tests/` 目录结构已就位但**单测尚未编写**（4.2.1 任务）。
- **重大变更（第三阶段）**：
  - ✅ JWT 认证已实现，所有受保护接口需要 `Authorization: Bearer <token>` Header
  - ✅ 用户数据隔离强化，`user_id` 从 JWT token 提取，不再接受请求参数传递
  - ✅ 记忆管理 API 已实现（CRUD / 搜索 / 过滤 / 导出）
  - ✅ 管理员接口已实现（用户管理 / 统计 / 归档 / 提炼）
  - ✅ Redis 短期记忆缓存已实现
  - ✅ 高级检索过滤已实现（时间衰减 / 去重 / 冲突解决）
- **重大变更（第 3.5 阶段）**：
  - ✅ React 前端界面已实现（登录 / 会话列表 / 对话窗口 + SSE 流式渲染）
  - ✅ 前端独立 Nginx 容器部署，反向代理后端 API
  - ✅ docker-compose.yml 新增 admin-web 服务，端口 3000
- **后续实例注意**：本文件 §五（目录结构）/ §七（数据模型）/ §十（常用命令）/ §十一（路线图）已与现实对齐；§六（架构）中部分组件（如知识图谱）仍属第四阶段规划。动手前仍建议用 `Glob` / `Read` 二次确认文件状态，避免基于过期记忆操作。
- **设计文档自带免责声明**："文档部分内容可能由 AI 生成"——遇到与现实不符或明显错误的地方（见第九节），以工程合理性为准，不要照搬。
- **结构与文档不一致提醒**：本仓库的代码结构采用**纵切业务域**模块化布局（详见第五节），与 `docs/` 任务清单里给出的扁平分层路径（如 `app/services/memory_service.py`）**不同**。遇到任务清单中的路径，按以下映射理解：
  - `app/services/<x>_service.py` → `app/modules/<x>/service.py`
  - `app/api/<x>.py` → `app/modules/<x>/router.py`
  - `app/models/schemas.py` → 拆到各模块的 `app/modules/<x>/schemas.py`
  - `app/core/*` → `app/shared/*`

---

## 二、项目目标

构建一个 **AI Agent 高相关记忆系统**：

> 自动存储 AI 会话记录 → 语义检索高相关历史片段 → 精准注入 Prompt，
> 解决长会话上下文窗口受限与无关历史干扰回答质量的问题。

核心闭环：**自动存储 — 智能检索 — 精准注入**。

---

## 三、文档导航（仓库当前唯一的信息源）

| 文档 | 定位 | 何时阅读 |
|---|---|---|
| `docs/AI Agent高相关记忆系统设计方案.md` | 系统级设计：架构图、模块划分、数据结构、检索/注入策略、技术选型、示例代码 | 任何架构、模块、数据模型相关任务之前 |
| `docs/AI Agent高相关记忆系统可直接执行开发任务清单.md` | 8 周 / 5 阶段的逐项任务、子任务、交付物、验收标准、风险与应对 | 拆解开发任务、确认当前应处于哪个阶段、产出验收条件之前 |

任何关于"应该怎么实现"的疑问，**优先查这两份文档**；二者冲突时以"设计方案"为准。

---

## 四、技术栈（已落地 / 规划中）

| 维度 | 选型 | 状态 |
|---|---|---|
| 语言运行时 | Python 3.11+ | ✅ |
| Web 框架 | FastAPI 0.110+ / Uvicorn | ✅ |
| Agent 框架 | LangChain v0.2 | ⚠️ 已装未用（chat/chain.py 用纯函数管道，避免 httpx 双连接池冲突）|
| 向量数据库 | Milvus 2.4（standalone，向量维度 1024，索引 IVF_FLAT，COSINE）| ✅ |
| 关系数据库 | PostgreSQL 16 | ✅ |
| 缓存 | Redis 7 | ✅ 已实现短期记忆缓存（3.1.1）|
| 嵌入模型 | `BAAI/bge-m3`（远程 API 调用） | ✅ |
| 重排序模型 | `BAAI/bge-reranker-v2-m3`（远程 API 调用） | ✅ |
| LLM | SiliconFlow / `Qwen/Qwen2.5-7B-Instruct`（OpenAI 兼容协议，远程） | ✅ |
| 认证 | JWT（python-jose + passlib） | ✅ 第三阶段已完成（3.3.1）|
| 前端框架 | React 18 + TypeScript + Vite | ✅ 第 3.5 阶段已完成 |
| 前端 UI | Ant Design 5 | ✅ 第 3.5 阶段已完成 |
| 前端状态管理 | Zustand | ✅ 第 3.5 阶段已完成 |
| 监控 | Prometheus + Grafana | ⏳ 第四阶段（4.3.3）|

**远程 API 决策（任务 2.2 / 2.3）**：嵌入 / 重排 / LLM 统一通过 OpenAI 兼容协议远程调用，所有 base_url / model / api_key / 流式开关 / 超时 / max_tokens / temperature 走 `.env`，本机不加载 transformers / torch / sentence-transformers。`LLM_API_KEY` 留空时自动 fallback 到 `EMBEDDING_API_KEY`。

---

## 五、当前目录结构（纵切业务域 / 模块化）

本项目采用 **Vertical Slice / DDD-lite** 风格：一个业务域 = `app/modules/` 下的一个自包含子目录，跨域协作通过 `app/shared/` 或显式 import 业务域 `service` 完成。

```
agents/                           # 仓库根（= 项目根）
├── CLAUDE.md
├── .gitignore
├── .env / .env.example           # ✅
├── docker-compose.yml            # ✅
├── requirements.txt              # ✅（已移除 torch / transformers / sentence-transformers）
├── docs/                         # ✅ 设计文档
├── config/                       # .gitkeep 占位
├── docker/                       # ✅ Dockerfile.app
├── migrations/                   # ✅ 0001_init.sql / 0002_add_auth_fields.sql / 0003_add_archived_field.sql
├── scripts/                      # ✅ smoke_*.py / verify_services.sh
├── admin-web/                    # ✅ 前端项目（React + TypeScript + Vite）
│   ├── Dockerfile                # ✅ 多阶段构建：npm build → nginx
│   ├── nginx.conf                # ✅ 反向代理配置 + SPA fallback
│   ├── package.json              # ✅
│   ├── tsconfig.json             # ✅
│   ├── vite.config.ts            # ✅ 开发代理配置
│   ├── index.html                # ✅
│   ├── public/                   # 静态资源
│   └── src/
│       ├── main.tsx              # ✅ React 入口
│       ├── App.tsx               # ✅ 路由配置
│       ├── api/                  # ✅ API 封装（client / auth / sessions / chat / memories）
│       ├── stores/               # ✅ Zustand 状态管理（authStore / sessionStore）
│       ├── components/           # ✅ 通用组件（Layout / ProtectedRoute / StreamMessage）
│       ├── pages/                # ✅ 页面组件（Login / Sessions / Chat）
│       ├── hooks/                # ✅ 自定义 Hooks（useSSE）
│       ├── types/                # ✅ TypeScript 类型定义
│       └── utils/                # ✅ 工具函数（storage / constants）
├── app/
│   ├── __init__.py
│   ├── main.py                   # ✅ FastAPI 入口，已注册 /health、/sessions、/chat、/memories、/auth、/admin
│   ├── shared/                   # 共享基础设施
│   │   ├── __init__.py
│   │   ├── config.py             # ✅ 应用配置（python-dotenv，集中暴露常量）
│   │   ├── db.py                 # ✅ SQLAlchemy Core 引擎
│   │   ├── database.py           # ✅ Redis 客户端
│   │   ├── migrations.py         # ✅ 启动期幂等迁移
│   │   ├── milvus.py             # ✅ 集合定义 + 连接管理
│   │   ├── http_client.py        # ✅ httpx 单例连接池
│   │   ├── exceptions.py         # ✅ RemoteServiceError / ConfigError
│   │   ├── embeddings.py         # ✅ 远程嵌入 API
│   │   ├── reranker.py           # ✅ 远程重排 API
│   │   ├── llm.py                # ✅ OpenAI 兼容 Chat Completions（同步 + 流式）
│   │   └── prompts.py            # ✅ SYSTEM_PROMPT + format_docs + build_messages
│   ├── modules/                  # 业务域纵切目录
│   │   ├── __init__.py
│   │   ├── memory/               # 记忆域：CRUD、双写、重要性评分、归档、提炼
│   │   │   ├── __init__.py
│   │   │   ├── models.py         # ✅
│   │   │   ├── schemas.py        # ✅
│   │   │   ├── repository.py     # ✅ PG/Milvus 双写 + search_vectors + get_many + archive + refine
│   │   │   ├── service.py        # ✅ save_memory + score_importance + decayed_importance + archive + refine
│   │   │   ├── cache.py          # ✅ Redis 短期记忆缓存（3.1.1）
│   │   │   └── router.py         # ✅ CRUD APIs（3.2.1 + 3.2.2 + 3.2.3）
│   │   ├── retrieval/            # 检索域：多阶段流水线（无独立 HTTP 路由）
│   │   │   ├── __init__.py
│   │   │   ├── schemas.py        # ✅
│   │   │   ├── filters.py        # ✅ 相似度阈值 + exclude_ids + 去重 + 冲突解决（3.4.2 + 3.4.3）
│   │   │   ├── pipeline.py       # ✅ 粗召回 → 精排 → 过滤 → 排序截断 + Redis 缓存 + 时间衰减（3.1.1 + 3.4.1）
│   │   │   └── service.py        # ✅ 对外唯一入口 retrieve_memories
│   │   ├── chat/                 # 对话域：RAG 编排
│   │   │   ├── __init__.py
│   │   │   ├── schemas.py        # ✅
│   │   │   ├── chain.py          # ✅ 四步纯函数管道（retrieve/build/generate/writeback）
│   │   │   ├── service.py        # ✅ chat_sync + chat_stream（SSE）
│   │   │   └── router.py         # ✅ POST /chat
│   │   ├── session/              # 会话管理
│   │   │   ├── __init__.py
│   │   │   ├── models.py         # ✅
│   │   │   ├── schemas.py        # ✅
│   │   │   ├── repository.py     # ✅ + 用户管理函数（3.3.3）
│   │   │   ├── service.py        # ✅
│   │   │   └── router.py         # ✅ /sessions
│   │   ├── auth/                 # ✅ 第三阶段（3.3.1 JWT 认证）
│   │   │   ├── __init__.py
│   │   │   ├── schemas.py        # ✅ LoginRequest / TokenResponse
│   │   │   ├── security.py       # ✅ JWT encode/decode + password hashing
│   │   │   ├── dependencies.py   # ✅ get_current_user / get_current_admin
│   │   │   └── router.py         # ✅ POST /auth/login
│   │   ├── admin/                # ✅ 第三阶段（3.3.3 管理员接口 + 3.1.2 归档 + 3.1.3 提炼）
│   │   │   ├── __init__.py
│   │   │   ├── schemas.py        # ✅ UserResponse / ArchiveResponse / RefineResponse
│   │   │   └── router.py         # ✅ 用户管理 / 统计 / 归档 / 提炼
│   │   └── export/               # ⚠️ 已合并到 memory/router.py（GET /memories/export）
│   │       └── __init__.py
│   ├── tasks/                    # ⚠️ 归档/提炼改为手动触发接口（POST /admin/archive|refine），无定时任务
│   │   └── __init__.py
│   └── utils/                    # 通用小工具
│       └── __init__.py
└── tests/                        # ⏳ 4.2.1 单测尚未编写，目录结构已就位
    ├── __init__.py
    ├── unit/
    │   ├── __init__.py
    │   └── modules/
    │       ├── __init__.py
    │       ├── memory/__init__.py
    │       ├── retrieval/__init__.py
    │       ├── chat/__init__.py
    │       ├── session/__init__.py
    │       ├── auth/__init__.py
    │       ├── admin/__init__.py
    │       └── export/__init__.py
    └── integration/
        └── __init__.py
```

### 模块约定（写代码前必读）

1. **自包含原则**：每个 `app/modules/<domain>/` 内部尽量自给自足，外部依赖只通过两个来源——
   - `app/shared/`（数据库、模型、LLM、Prompt、日志等基础设施）
   - 其他模块的 `service.py`（**禁止**反向 import 其他模块的 `router.py` / `schemas.py` / `repository.py`）
2. **路由集中注册**：所有 HTTP 路由在 `app/main.py` 用 `app.include_router(<module>.router, prefix=..., tags=[...])` 显式注册，模块内部不自我注册。
3. **检索域无路由**：`retrieval/` 是纯业务能力（多阶段流水线），只对外暴露 `service.py`；不出 HTTP 接口。
4. **数据隔离强约束**：所有 `service` 接口必须接收并透传 `user_id`（必要时再加 `session_id`），是多租户隔离的硬性边界。
5. **测试目录镜像模块**：`tests/unit/modules/<domain>/` 与 `app/modules/<domain>/` 一一对应；跨模块联动测试放 `tests/integration/`。
6. **占位文件规则**：Python 包目录用 `__init__.py`；非 Python 目录（`config/`、`docker/`）用 `.gitkeep`。两者不混用。

### 当前进度（第三阶段完成态）

- **已实现接口**：
  - 认证：`POST /auth/login`
  - 会话：`POST /sessions`、`GET /sessions`、`GET /sessions/{id}`
  - 对话：`POST /chat`（流式 + 非流式）
  - 记忆管理：`GET /memories`、`GET /memories/{id}`、`PUT /memories/{id}`、`DELETE /memories/{id}`、`GET /memories/export`
  - 管理员：`GET /admin/users`、`POST /admin/users`、`DELETE /admin/users/{id}`、`GET /admin/stats`、`GET /admin/memories`、`POST /admin/archive`、`POST /admin/refine`
- **已实现脚本**：
  - `scripts/smoke_2_1.py` — 验证 PG 双写 + Milvus 集合创建 + 会话查询
  - `scripts/smoke_2_2.py` — 验证粗召回 + 精排 + 过滤的完整检索链路
  - `scripts/smoke_2_3.py` — 验证 /chat 端到端（多轮非流式 + 一轮流式 SSE）
  - `scripts/smoke_3_1.py` — 验证 Redis 缓存 + 时间过滤 + 去重 + 冲突解决
  - `scripts/smoke_3_2.py` — 验证记忆 CRUD + 搜索过滤 + 导出
  - `scripts/smoke_3_3.py` — 验证 JWT 认证 + 数据隔离 + 管理员接口
  - `scripts/smoke_3_1_2_3.py` — 验证归档任务 + 提炼任务
  - `scripts/verify_services.sh` — 验证 docker-compose 服务可达
- **已实现迁移**：
  - `migrations/0001_init.sql`（users / sessions / memories + 索引）
  - `migrations/0002_add_auth_fields.sql`（users 表新增 password_hash / is_admin）
  - `migrations/0003_add_archived_field.sql`（memories 表新增 is_archived）
- **待填充**：单测目录已建好但尚无用例（4.2.1 任务）

---

## 六、规划架构（理解全局所需）

三层架构：

1. **用户交互层**：Web/APP、API 接口、管理后台
2. **Agent 核心层**：`会话管理器 → 记忆检索器 → LLM 推理引擎`，三者之间存在反馈回路（推理结果会回写为新记忆）
3. **知识库层**：向量数据库（Milvus）+ 关系数据库（PostgreSQL）+ 知识图谱（长期记忆，第四阶段引入）

跨多文件理解的关键点：

- **写路径**：一次对话完成后，会同时写 PostgreSQL（结构化字段）与 Milvus（向量）。两者通过同一个 `memory_id` 关联。
- **读路径**：用户提问 → 触发检索 → 多阶段过滤 → 拼接 Prompt 模板 → 调 LLM → 回写记忆。
- **数据隔离**：所有检索必须按 `user_id`（必要时再按 `session_id`）过滤，这是多租户的硬性约束，所有 service 层接口都要预留这两个参数。

---

## 七、核心数据模型与算法约定

### 7.1 记忆单元结构（Milvus + PostgreSQL 双写）

```jsonc
{
  "memory_id": "uuid",
  "user_id": "uuid",
  "session_id": "uuid",
  "turn_id": 0,
  "timestamp": "...",
  "user_query": "...",
  "ai_response": "...",
  "summary": "由 LLM 生成的轮次摘要",
  "entities": ["人名", "产品名", "..."],
  "topics": ["对话主题标签"],
  "importance_score": 0.5,  // 0~1
  "is_archived": false,      // 第三阶段新增（3.1.2）
  "embedding": [/* 1024 维 */]
}
```

**第三阶段新增字段**：
- `is_archived`：归档标记，默认 false。归档后的记忆不参与检索（在 `repository.get_many()` 中自动过滤）。

### 7.2 重要性评分（写入时计算）

- 基础分 0.5
- 用户明确说"记住/重要" +1.0（或 +0.2 关键词触发）
- 包含 ≥3 个关键实体 +0.3
- 强烈情感表达 +0.2
- 人工标记重要 +0.5
- 时间衰减：超 30 天，每天 -0.01

### 7.3 多阶段检索流水线（核心算法，禁止简化）

| 阶段 | 方法 | 召回量 |
|---|---|---|
| 粗召回 | Milvus 向量余弦相似度 | 50–100 |
| 精排 | `bge-reranker-v2-m3` 交叉编码器 | 10–20 |
| 过滤 | 规则 + LLM 判断 | 3–8 |

过滤硬规则（第三阶段已实现）：

- 余弦相似度 `< 0.6` 直接丢弃
- 记忆 > 1 年：除非相似度 `> 0.85`，否则丢弃（**时间衰减，3.4.1**）
- 内容相似度 `> 0.9` 的多条记忆，只保留最新一条（**去重，3.4.2**）
- 同一问题的新旧矛盾回答，只保留最新正确版本（**冲突解决，3.4.3**）
- 当前会话已出现过的记忆不重复注入
- **归档记忆自动过滤**：`is_archived=true` 的记忆在 `repository.get_many()` 中被过滤（**3.1.2**）

**Redis 短期记忆缓存（3.1.1）**：检索前先查 Redis，命中则合并到检索结果，强制高相关（relevance_score=1.0）。

### 7.4 Prompt 注入约定

模板顺序固定为：`系统提示 → 相关历史记忆（按 "相关性×重要性" 降序）→ 当前问题`。
注入前要做 token 计数，超过 LLM 窗口时优先丢摘要后的完整内容，保留摘要。

---

## 八、分层记忆策略

| 层级 | 存储 | 保留期 | 内容 |
|---|---|---|---|
| 短期 | Redis | 1 小时 | 当前会话最近 10 轮 |
| 中期 | Milvus | 3 个月 | 全部结构化记忆单元 |
| 长期 | Milvus + 知识图谱 | 永久 | 提炼后的核心知识 |
| 归档 | 冷存储 | 永久 | 超 1 年的低重要性（<0.3）记忆，默认不参与检索 |

每日凌晨触发：归档低重要性记忆 + 同主题记忆 LLM 合并提炼。

---

## 九、文档已知瑕疵（写代码前必读）

设计文档示例代码中存在以下不可照搬的问题，实施时请修正：

1. **错误的时间戳获取**：
   ```python
   "timestamp": torch.cuda.Event(enable_timing=True).elapsed_time()
   ```
   这是 CUDA 事件计时 API，不是时间戳。应使用 `datetime.utcnow().isoformat()` 或 `time.time()`。

2. **示例代码缺少 user_id / session_id 字段写入 Milvus**：实际实现必须包含这些过滤字段，否则多用户隔离无法落地。

3. **`save_conversation` 返回 `doc.id`**：`Document` 对象本身没有 id 字段，需要在 `add_documents` 返回值中获取真实主键。

4. **示例没有写 PostgreSQL**：设计章节明确要求双写，示例只演示了 Milvus，实施时必须补全。

5. **重排序未应用相似度阈值**：示例只截断 `top_k`，未按 `score > 0.6` 过滤，需要按设计文档补上。

遇到与文档不一致的现实约束，**以工程合理性为准**，不要为了"符合文档"而引入 bug。

> 上述瑕疵在 §五 / §七 / 各模块实现中已规避（详见 [app/modules/memory/repository.py](app/modules/memory/repository.py) / [app/modules/retrieval/filters.py](app/modules/retrieval/filters.py) 等）；新增实现请继续遵循本节的修正规则。

---

## 十、常用命令

> 第一、二、三阶段已落地，下列命令均可直接执行。`pytest` 因测试用例（4.2.1 任务）尚未编写，暂仅命令可用、用例未填。

### 必填配置（首次启动前）

在 [.env](.env) 中至少填入 `EMBEDDING_API_KEY`（默认提供方为 SiliconFlow）；`LLM_API_KEY` 留空时自动 fallback 到 `EMBEDDING_API_KEY`，无需重复配置；`RERANKER_API_KEY` 若与嵌入同源亦可同值填写。

**重要**：生产环境必须修改 `JWT_SECRET_KEY` 为强随机密钥（至少 32 字符）。

```bash
# 安装依赖（已移除本地模型相关依赖，安装速度较快）
pip install -r app/requirements.txt

# 启动所有服务（Milvus / PostgreSQL / Redis + 后端 + 前端）
docker-compose up -d --build

# 或分别启动（开发模式）
# 1. 启动基础服务 + 后端
docker-compose up -d postgres redis etcd minio milvus app

# 2. 启动前端开发服务器（需要后端运行在 localhost:8000）
cd admin-web
npm install
npm run dev
# 访问 http://localhost:5173

# 健康检查
curl http://localhost:8000/health        # 后端
curl http://localhost:3000               # 前端（生产模式）

# 登录获取 token（默认管理员账号）
curl -X POST http://localhost:8000/auth/login \
  -H "Content-Type: application/json" \
  -d '{"username": "admin", "password": "admin123"}'

# 阶段性 smoke 验证（已落地脚本）
python scripts/smoke_2_1.py         # 2.1 存储层：PG/Milvus 双写 + 会话查询
python scripts/smoke_2_2.py         # 2.2 检索层：粗召回 + 精排 + 过滤
python scripts/smoke_2_3.py         # 2.3 端到端：/chat 多轮非流式 + 一轮流式 SSE
python scripts/smoke_3_1.py         # 3.1 缓存 + 时间过滤 + 去重 + 冲突解决
python scripts/smoke_3_2.py         # 3.2 记忆 CRUD + 搜索过滤 + 导出
python scripts/smoke_3_3.py         # 3.3 JWT 认证 + 数据隔离 + 管理员接口
python scripts/smoke_3_1_2_3.py     # 3.1.2 + 3.1.3 归档 + 提炼任务

# 服务可达性快速验证
bash scripts/verify_services.sh

# 运行测试（命令可用，用例待 4.2.1 编写）
pytest                                          # 全部
pytest tests/integration/                       # 仅集成测试
pytest tests/path/to_test.py::test_name         # 单个用例

# 性能测试（第四阶段引入；当前 tests/perf/ 尚未创建）
locust -f tests/perf/locustfile.py

# 前端相关命令
cd admin-web
npm run build                # 生产构建
npm run preview              # 预览构建产物
npm run lint                 # 代码检查
```

服务默认地址（来自任务清单 1.1.3）：

- **前端 UI**：`http://localhost:3000`（生产模式）或 `http://localhost:5173`（开发模式）
- **后端 API**：`http://localhost:8000`
- Milvus 控制台：`http://localhost:9091`
- PostgreSQL：`localhost:5432`（库名 `agent_memory`）
- Redis：`localhost:6379/0`

### 默认账号（第三阶段新增）

- 管理员：username=`admin`, password=`admin123`
- 现有用户：password=`password123`

---

## 十一、实施路线图（用于定位"现在应该做什么"）

| 阶段 | 周次 | 目标 | 核心交付 | 状态 |
|---|---|---|---|---|
| 一 | 第 1 周 | 环境搭建 | 目录结构、`requirements.txt`、`docker-compose.yml`、FastAPI 骨架、`/health` | ✅ 已完成 |
| 二 | 第 2–3 周 | 核心功能 | 记忆双写、多阶段检索、RAG 链、`/chat` 接口 | ✅ 已完成 |
| 三 | 第 4–5 周 | 进阶功能 | 分层记忆、归档、提炼、记忆管理 API、JWT 认证、数据隔离 | ✅ 已完成 |
| 3.5 | 插入阶段 | 前端界面 | React + TypeScript + Vite 前端、SSE 流式对话、Nginx 容器部署 | ✅ 已完成 |
| 四 | 第 6–7 周 | 性能优化与测试 | 向量量化、缓存、批量、动态上下文、单测/集成/性能/准确率测试 | ⏳ 未开始 |
| 五 | 第 8 周 | 部署与上线 | `docker-compose.prod.yml`、Nginx、HTTPS、备份、监控告警、文档 | ⏳ 未开始 |

**当前位置**：第 3.5 阶段已完成（前端界面开发），第三阶段已全部完成（12 / 12 子任务，含 3.1 / 3.2 / 3.3 / 3.4），第四阶段尚未启动。后续 Claude 实例若被要求"开始下一步开发"，第一件事应该是与用户确认是否从任务 4.1.1（向量索引优化）开始，并核对以下关键决策是否仍然有效：

- **D1（LLM 提供方）**：当前为 SiliconFlow + `Qwen/Qwen2.5-7B-Instruct`（OpenAI 兼容协议）
- **D2（嵌入 / 重排）**：远程 API（SiliconFlow 默认），本机不加载本地模型
- **D3（密钥共用）**：`LLM_API_KEY` 留空时 fallback 到 `EMBEDDING_API_KEY`
- **D4（流式开关）**：默认 `LLM_STREAM_ENABLED=true`，`/chat` 返回 SSE
- **D5（认证方式）**：JWT 认证，30 天有效期，默认管理员 admin/admin123
- **D6（前端技术栈）**：React 18 + TypeScript + Vite + Ant Design 5 + Zustand，独立 Nginx 容器部署

---

## 十二、与用户的工作约定

- **语言**：全程使用中文进行沟通、代码注释、提交信息、文档撰写。
- **Git 提交策略（用户偏好）**：**默认不自动 `git add` / `git commit`**。完成任何代码或配置改动后，仅汇报"已改动哪些文件、未提交"，由用户在合适时机显式指示"提交"或自行处理。例外：仅当用户在当前任务中明确说"顺便提交"/"完成后提交"等指令时才执行提交。**不**自动暂存到 index、**不**自动推送远程。
- **禁止事项**：未经允许不提交 / 推送代码、不启动服务、不编造不存在的库或 API。
- **类型规范**：若引入 TypeScript 子项目，严格类型定义，避免 `any`。

---

## 十三、前后端对齐检查清单

> 本节基于第 3.5 阶段（前端开发）完成后的实际修复经验总结，记录了 5 个前后端不一致问题及其修复模式。

### 13.1 已知对齐问题与修复模式

#### 问题 1：容器网络 vs 宿主机网络的环境变量

**症状**：后端容器启动后报 `connection to server at "localhost", port 5432 failed`

**根因**：`.env` 中的连接 URL 使用 `localhost`，在容器内指向自身而非其他服务容器。

**修复模式**：
- `.env` 保持 `localhost`（供宿主机脚本使用）
- `docker-compose.yml` 的 `app.environment` 中显式覆盖为服务名：
  ```yaml
  environment:
    POSTGRES_URL: postgresql://postgres:postgres@postgres:5432/agent_memory
    REDIS_URL: redis://redis:6379/0
    MILVUS_URI: http://milvus:19530
  ```

**检查点**：任何新增的外部服务连接配置都需要在 compose 中覆盖。

---

#### 问题 2：Pydantic Schema 必填字段 vs 路由层覆盖

**症状**：前端创建会话时发送空对象 `{}`，后端返回 422 `user_id field required`

**根因**：`SessionCreate` schema 定义 `user_id: UUID` 为必填，但路由层会从 JWT token 覆盖该值，客户端无需传递。

**修复模式**：
- 将路由层会覆盖的字段改为可选：
  ```python
  class SessionCreate(BaseModel):
      user_id: UUID | None = None  # 路由层会从 JWT 覆盖
      title: str | None = None
  ```

**检查点**：所有使用 `Depends(get_current_user)` 的 POST/PUT 接口，检查请求体 schema 是否包含 `user_id` 必填字段。

---

#### 问题 3：前后端字段名不一致

**症状**：前端访问 `session.session_id` 得到 `undefined`，路由跳转到 `/chat/undefined`

**根因**：
- 后端 `SessionResponse` 返回 `{"id": "...", ...}`
- 前端 `Session` 类型期望 `{"session_id": "...", ...}`

**修复模式**：
- 使用 Pydantic 的 `Field` 配置别名映射：
  ```python
  class SessionResponse(BaseModel):
      model_config = ConfigDict(from_attributes=True, populate_by_name=True)
      
      session_id: UUID = Field(alias="id", serialization_alias="session_id")
      # alias="id" → 从数据库 Row 读取时用 id 列名
      # serialization_alias="session_id" → 序列化为 JSON 时用 session_id 字段名
  ```

**检查点**：
1. 所有返回资源 ID 的 schema，统一使用 `<resource>_id` 命名（如 `session_id` / `memory_id` / `user_id`）
2. 前端类型定义与后端 schema 的字段名必须一致
3. 新增接口时，先用 curl 验证返回 JSON 格式，再对接前端

---

#### 问题 4：bcrypt 版本兼容性

**症状**：后端启动时报 `ValueError: password cannot be longer than 72 bytes`

**根因**：bcrypt 5.0.0 与 passlib 1.7.4 的初始化检测不兼容。

**修复模式**：
- 在 `requirements.txt` 中显式固定 bcrypt 版本：
  ```
  bcrypt==4.0.1
  ```

**检查点**：密码相关依赖升级时，需要测试登录接口是否正常。

---

#### 问题 5：数据库 Schema vs ORM 模型不同步

**症状**：登录接口报 `KeyError: 'password_hash'`

**根因**：
- 迁移 SQL 已在数据库中添加 `password_hash` / `is_admin` / `updated_at` 列
- SQLAlchemy 的 `Table` 定义未同步更新

**修复模式**：
- 迁移 SQL 新增列后，必须同步更新 `app/modules/<domain>/models.py` 中的 `Table` 定义
- 使用 `from_attributes=True` 的 Pydantic schema 会从 Row 对象读取字段，缺失字段会导致 KeyError

**检查点**：
1. 每次修改迁移 SQL 后，检查对应的 `models.py` 是否同步
2. 启动后测试相关接口，确认字段映射正确

---

### 13.2 前后端联调检查清单

在前后端集成时，按以下顺序检查：

1. **环境变量对齐**
   - [ ] `.env` 中的 `localhost` 已在 `docker-compose.yml` 中覆盖为服务名
   - [ ] 前端 API base URL 配置正确（开发模式 proxy / 生产模式 nginx）

2. **认证流程**
   - [ ] 登录接口返回完整 token 信息（`access_token` / `user_id` / `username` / `is_admin`）
   - [ ] 前端正确存储 token 到 localStorage
   - [ ] 受保护接口的请求 Header 包含 `Authorization: Bearer <token>`

3. **Schema 对齐**
   - [ ] 后端 Pydantic schema 的字段名与前端 TypeScript 类型一致
   - [ ] 路由层会覆盖的字段（如 `user_id`）在 schema 中标记为可选
   - [ ] 使用 curl 测试接口，验证返回 JSON 格式

4. **数据库同步**
   - [ ] 迁移 SQL 与 SQLAlchemy `Table` 定义同步
   - [ ] 新增字段在 Pydantic schema 中有对应定义

5. **依赖版本**
   - [ ] `bcrypt==4.0.1` 已固定
   - [ ] 其他关键依赖版本已在 `requirements.txt` 中锁定

---

### 13.3 常见错误排查

| 错误信息 | 可能原因 | 排查步骤 |
|---|---|---|
| `connection to server at "localhost" failed` | 容器内连接配置错误 | 检查 `docker-compose.yml` 的 `environment` 是否覆盖为服务名 |
| `422 Unprocessable Entity` | 请求体缺少必填字段 | 检查 Pydantic schema 定义，确认路由层覆盖的字段是否标记为可选 |
| `KeyError: 'field_name'` | ORM 模型与数据库 schema 不同步 | 检查 `models.py` 的 `Table` 定义是否包含该字段 |
| `ValueError: password cannot be longer than 72 bytes` | bcrypt 版本不兼容 | 固定 `bcrypt==4.0.1` |
| 前端路由跳转到 `/xxx/undefined` | 后端返回字段名与前端期望不一致 | 用 curl 验证后端返回 JSON，检查字段名映射 |


## 十四 后续优化方向（可选）
### 功能增强：
知识图谱（长期记忆结构化）
多模态记忆（图片 / 音频 / 视频）
联邦学习（多用户知识共享）
记忆推荐（主动提醒相关历史）
### 性能优化：
向量索引升级（HNSW / GPU 加速）
分布式部署（Milvus 集群 / PG 主从）
CDN 加速（前端静态资源）
查询缓存（Redis 缓存检索结果）