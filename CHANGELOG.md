# 变更日志 (CHANGELOG)

本文件记录 AI Agent 高相关记忆系统的所有重要变更。

格式基于 [Keep a Changelog](https://keepachangelog.com/zh-CN/1.0.0/)。

---

## [Unreleased]

### 新增

#### 后端 — OpenAI / Anthropic 兼容中转接口

- **`migrations/0008_add_relay_settings.sql`** — 新增 `relay_settings` 表（key/value 结构）和 `relay_api_keys` 表
  - `relay_settings` 存储 `auth_enabled` / `rag_enabled` / `ip_whitelist` 三项配置
  - `relay_api_keys` 存储 API Key（SHA-256 哈希存储，前缀 `sk-relay-`）+ `last_used_at` 自动更新
- **`app/modules/relay/` 模块**
  - `router.py` — `/v1/chat/completions`（OpenAI 格式）、`/v1/messages`（Anthropic 格式）、`/v1/models`；管理员接口 `/admin/relay-settings` CRUD + API Key 生成/列表/删除/启停
  - `schemas.py` — `OpenAIChatRequest/Response/Chunk`、`AnthropicMessageRequest/Response/StreamEvent` Pydantic 模型
  - `service.py` — 核心路由逻辑：按 `model` 字段匹配 `model_config`（精确 → 模糊 → active fallback）→ 调用 `shared/llm.py` → 格式转换回客户端期望的协议；支持同步和 SSE 流式两条路径
  - `auth.py` — 中转专用认证：IP 白名单检查 + Bearer API Key 验证（SHA-256 比对）；`auth_enabled=false` 时直接放行
  - `settings.py` — `relay_settings` 表 CRUD + Redis 缓存（TTL 60s，写后立即失效）
- **`app/main.py`** — 注册 `/v1` 前缀路由（中转接口）
- **`app/shared/milvus.py`** — `collection.load()` 改为 `_async=True`，修复 lifespan 启动阻塞问题

#### 前端 — 中转设置管理页

- **`admin-web/src/pages/RelaySettings/index.tsx`** — 管理员专属页面
  - 认证开关（`auth_enabled`）、RAG 开关（`rag_enabled`）
  - API Keys 表格：生成新 Key（一次性明文展示）、启用/禁用、删除
  - IP 白名单 Tag 编辑器
  - 接入信息面板：Base URL、支持的端点格式、示例 curl 命令
- **`admin-web/src/api/relay.ts`** — 封装 6 个管理端点
- **`admin-web/src/components/Layout/index.tsx`** — 管理员侧边栏新增「中转设置」菜单项
- **`admin-web/src/App.tsx`** — 注册 `/relay-settings` 路由

### 变更

- `app/shared/milvus.py` — `ensure_collection()` 的 `collection.load()` 改为异步触发，不再阻塞 lifespan

### 升级须知

- 无需额外配置，默认 `auth_enabled=false` / `rag_enabled=false`，启动即可通过 `/v1/chat/completions` 中转调用
- 第三方客户端（OpenAI SDK、Anthropic SDK、Cursor、Continue 等）将 `base_url` 指向 `http://<host>:8000/v1` 即可接入

---

#### 后端 — 模型配置入库

- **`migrations/0006_add_model_configs.sql`**：新增 `model_configs` 表
  - 字段：`provider_type` ∈ {`llm`, `embedding`, `reranker`}、`name`、`base_url`、`api_key_encrypted`、`model_name`、`is_active`、`enabled`、`remark`
  - 部分唯一索引保证同 `provider_type` 仅一条 `is_active=true`
- **`app/modules/model_config/` 模块**
  - `crypto.py` — Fernet 对称加密 api_key；密钥优先 `MODEL_CONFIG_FERNET_KEY`，未设置时由 `JWT_SECRET_KEY` 派生
  - `repository.py` — 表 CRUD（按类型分组、激活切换、按名查询）
  - `service.py` — `get_active_provider(provider_type)` 含 Redis 缓存（TTL 60s，写后失效）；`list_configs / create / update / activate / delete / test_connection`
  - `router.py` — `/admin/model-configs` 全套 REST + `POST /test-connection`，要求管理员权限；响应中 api_key 始终脱敏（`sk-x...xxxx`）
  - `seed.py` — 启动时若表为空，按 `.env` 的 `*_API_BASE_URL / *_API_KEY / *_MODEL` 自动种入 `default` 配置并设为 active
- **`app/main.py`** — 注册 `/admin/model-configs` 路由 + lifespan 调用 `seed_from_env()`

#### 前端 — 模型配置管理页

- **`pages/ModelConfigs/index.tsx`**
  - 三 Tab（LLM / 嵌入 / 重排），每类支持新建多条、激活切换、启用/禁用、编辑、删除、测试连接
  - 创建/更新表单：Base URL / API Key / 模型名称 / 备注 / 启用 / 是否立即激活
  - 编辑时 api_key 留空保持原值，避免明文回显
- **`api/modelConfigs.ts`** — 完整封装 6 个端点
- **`stores/authStore`、`Layout`** — `is_admin=true` 才显示「模型配置」菜单
- **`App.tsx`** — `/model-configs` 路由

#### 后端 — 对话接口多配置中转路由

- **`app/modules/chat/schemas.py`** — `ChatRequest` 新增 `model_config_id: UUID | None` 字段
  - 优先级：`model_config_id` > `model`（字符串） > active 默认
- **`app/modules/model_config/service.py`** — 新增两个路由方法 + per-id 缓存
  - `get_provider_by_id(config_id)` — 精确查找，带 Redis 缓存（`model_cfg_id:{id}`，TTL 60s）
  - `get_provider_by_model_name(provider_type, model_name)` — 按 model_name 模糊匹配 enabled 配置，active 优先
- **`app/modules/model_config/repository.py`** — 新增 `get_enabled_by_model_name(provider_type, model_name)`
- **`app/modules/chat/service.py`** — `_resolve_model()` 替换为 `_resolve_provider_config(model_config_id, model)`，返回完整 `ActiveProvider` 或 None
- **`app/modules/chat/chain.py`** — `generate_step_sync/stream` 新增 `provider` 参数透传至 LLM 层
- **`app/shared/llm.py`** — `chat_complete / chat_complete_stream` 新增可选 `provider` 参数
  - 传入时直接使用其连接信息，不再调 `get_active_provider`
  - 按 `provider.api_type` 分发：`openai` → `/chat/completions`；`anthropic` → `/messages`
- **`app/modules/chat/router.py`** `GET /chat/models` — 响应扩展：
  - 新增 `configs` 数组（`config_id` / `model_name` / `name` / `api_type`）
  - 新增 `default_config_id`（active 配置的 UUID）
  - 保留 `models` / `default` 向后兼容字段

#### 前端 — 模型配置选择器

- **`admin-web/src/api/chat.ts`** — 新增 `ModelConfigItem` 接口 + `ModelListResponse` 扩展
- **`admin-web/src/stores/modelStore.ts`** — 重写为 config-based 选择
  - 状态：`configs` / `selectedConfigId` / `defaultConfigId`
  - 方法：`loadModels()` / `setConfigId(id)`
- **`admin-web/src/pages/Chat/components/MessageInput.tsx`** — 下拉改为渲染 configs（显示 `name (model_name)`），选择时设 `config_id`
- **`admin-web/src/pages/Chat/hooks/useChatSession.ts`** — 发送消息 body 携带 `model_config_id`

### 变更

- `app/shared/embeddings.py` / `reranker.py` / `llm.py`
  - 不再硬读 `config.*_API_BASE_URL / *_API_KEY / *_MODEL`，改为运行时调用 `model_config.service.get_active_provider(...)`
  - 嵌入缓存 key 携带「当前激活模型名」，激活模型变更时缓存自动隔离
- `app/modules/chat/router.py` `GET /chat/models` — 数据源由 `LLM_ALLOWED_MODELS`(env CSV) 改为 DB 中 `provider_type=llm AND enabled=true` 的全部记录；默认值取激活配置
- `app/modules/chat/service.py` `_resolve_model` → `_resolve_provider_config` — 白名单校验改为精确/模糊路由
- `app/shared/config.py` — 移除 `LLM_ALLOWED_MODELS` 常量；`*_API_BASE_URL / *_API_KEY / *_MODEL` 仅供首次启动种子使用
- `.env` / `.env.example` — 增加 `MODEL_CONFIG_FERNET_KEY`；标注 `*_API_*` / `*_MODEL` 为「首启种子，运行时读 DB」

### 升级须知

- 升级后首次启动会自动按 `.env` 当前值种入三类 `default` 配置；之后修改请走 `/admin/model-configs` 管理界面，`.env` 修改不再生效
- 生产环境强烈建议设置 `MODEL_CONFIG_FERNET_KEY`（生成方式：`python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"`），否则派生密钥会随 `JWT_SECRET_KEY` 变更而失效

#### 后端 — 记忆管理能力

- **实体/主题提取** (`app/modules/memory/extraction.py`)
  - LLM 驱动的实体和主题自动提取，保存记忆时自动填充
  - 失败时 fallback 返回空列表，不阻塞主流程
- **语义搜索端点** `POST /memories/search`
  - 基于向量相似度的记忆检索，支持 top_k 和 session_id 过滤
- **批量操作**
  - `POST /memories/batch-delete` — 批量删除（PG + Milvus + Redis 三端一致）
  - `POST /memories/batch-archive` — 批量归档
- **记忆合并** `POST /memories/merge`
  - LLM 合并多条记忆为一条，自动提取实体/主题，可选归档原始记忆
- **实体回填** `POST /memories/backfill-entities`
  - 对已有记忆批量补充 entities/topics 字段
- **自动清理配置**
  - `GET /PUT /memories/cleanup-config` — 用户级清理策略（重要性阈值、过期天数、自动归档开关）
- **知识图谱数据** `GET /memories/graph`
  - 基于实体/主题共现关系构建图结构，返回 nodes + edges
- **数据库迁移** `migrations/0005_add_cleanup_config.sql`
  - 新增 `user_memory_config` 表

#### 前端 — 记忆管理页面

- **记忆列表页** (`pages/Memories/index.tsx`)
  - 表格展示：用户提问、AI 回复、实体标签、重要性评分、时间
  - 关键词搜索 / 语义搜索切换
  - 日期范围筛选
  - 行选择 + 批量删除 / 批量归档 / 合并操作
  - 导出 JSON
  - 标记重要（pin/unpin）
- **记忆详情** (`pages/Memories/MemoryDetail.tsx`)
  - Drawer 展示完整内容，可编辑重要性评分和标记状态
- **清理配置面板** (`pages/Memories/CleanupConfig.tsx`)
  - 自动归档开关、重要性阈值滑块、过期天数设置
- **记忆合并弹窗** (`pages/Memories/MergeModal.tsx`)
  - 展示待合并记忆列表，可选归档原始记忆
- **知识图谱可视化** (`pages/Memories/KnowledgeGraph.tsx`)
  - 纯 SVG 实现的力导向图，零外部依赖
  - 节点颜色区分：蓝色=实体，绿色=主题
  - 节点大小按出现频次缩放
  - 支持最低重要性和节点上限筛选
  - 节点右键菜单拆分两项：**查看相关记忆**（打开右侧抽屉）与 **以"xxx"为关键字搜索**（填入图谱搜索框高亮节点）
  - 抽屉内点击单条记忆 → 关闭抽屉、切回记忆列表 Tab、自动打开该记忆的详情
- **Tab 切换** — 记忆列表 / 知识图谱双视图
- **路由注册** — `/memories` 路由 + 侧边栏菜单启用
- **状态管理** (`stores/memoryStore.ts`) — Zustand store 管理全部记忆操作状态

### 变更

- `admin-web/src/types/api.ts` — 扩展 Memory 接口，新增 MemoryFilters、SemanticSearch*、BatchOperation*、CleanupConfig、KnowledgeGraphResponse 等类型
- `admin-web/src/api/memories.ts` — 完整封装 12 个记忆管理 API 端点
- `app/modules/memory/router.py` — 新增 8 个端点，修复路由路径优先级
- `app/modules/memory/repository.py` — 新增 batch_archive、batch_delete、get_entities_topics_for_graph、cleanup config CRUD
- `app/modules/memory/schemas.py` — 新增全部请求/响应 Pydantic 模型

---

## [0.3.0] - 2026-05-31

### 新增

- 会话管理增强：历史对话支持、SSE 连接优化
- 前端架构文档和问题排查指南

---

## [0.2.0] - 2026-05-30

### 新增

- Admin Web UI：登录、会话列表、对话窗口（SSE 流式）
- 综合测试套件（单元测试 + 集成测试）
- Docker 部署文档和状态检查脚本
- 用户认证字段迁移、记忆归档字段

---

## [0.1.0] - 2026-05-29

### 新增

- 项目初始化：FastAPI 后端 + React 前端 + Docker Compose
- 多阶段检索管线（Embedding → Milvus 粗召回 → Reranker 精排）
- RAG 对话链路（retrieve → build → generate → writeback）
- JWT 认证、会话 CRUD、记忆 CRUD
- PostgreSQL + Milvus + Redis 三层存储
