# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

> 全程必须使用中文沟通、注释、提交信息。

## 项目概述

AI Agent 高相关记忆系统：自动存储会话 → 语义检索历史 → 精准注入 Prompt。
技术栈：Python 3.11 + FastAPI / React 18 + TypeScript + Vite / Milvus 2.4 / PostgreSQL 16 / Redis 7。

## 常用命令

```bash
# 启动全部服务（7 个容器）
docker-compose up -d

# 重建单个服务（修改代码后）
docker-compose build admin-web --no-cache && docker-compose up -d admin-web   # 前端
docker-compose build app --no-cache && docker-compose up -d app               # 后端

# 后端日志 / 前端日志
docker logs agents-app --tail 50
docker logs agent-admin-web --tail 50

# 健康检查
curl http://localhost:8000/health

# 登录获取 JWT token
curl -X POST http://localhost:8000/auth/login \
  -H "Content-Type: application/json" \
  -d '{"username": "admin", "password": "admin123"}'

# 前端本地开发（需 Node 18+）
cd admin-web && npm run dev      # Vite dev server
cd admin-web && npm run build    # tsc + vite build
cd admin-web && npm run lint     # eslint

# 后端本地运行（需 Python 3.11+）
pip install -r app/requirements.txt
uvicorn app.main:app --host 0.0.0.0 --port 8000

# 测试
pytest tests/unit/                              # 全部单元测试
pytest tests/integration/                       # 集成测试（需服务运行）
pytest tests/unit/modules/memory/test_service.py  # 单文件
pytest -k "test_security" -v                    # 按关键字
locust -f tests/perf/locustfile.py --host=http://localhost:8000  # 性能压测

# Smoke 验证
python scripts/smoke_3_3.py         # JWT + 数据隔离
python scripts/smoke_3_1_2_3.py     # 第三阶段全量
bash scripts/verify_services.sh     # 服务可达性
bash scripts/check_status.sh        # 容器状态

# 备份恢复
bash scripts/backup.sh
bash scripts/restore.sh <date>
```

## 架构

### 后端：纵切业务域

```
app/
├── main.py                 # FastAPI 入口，路由集中注册，lifespan 初始化
├── shared/                 # 共享基础设施
│   ├── config.py           # 所有环境变量集中读取（不要在业务代码用 os.getenv）
│   ├── embeddings.py       # 远程嵌入 API（双层缓存：Redis + 内存）；运行时读 model_config 激活配置
│   ├── llm.py              # LLM 调用（同步 chat_complete / 流式 chat_complete_stream）；运行时读 model_config
│   ├── reranker.py         # BGE Reranker 远程调用；运行时读 model_config
│   ├── prompts.py          # Prompt 模板与 build_messages()
│   ├── database.py         # PG/Redis 连接管理
│   ├── milvus.py           # Milvus 连接与集合管理
│   └── migrations.py       # SQL 迁移执行器
├── modules/
│   ├── auth/               # JWT 认证（login / dependencies.get_current_user）
│   ├── session/            # 会话 CRUD
│   ├── memory/             # 记忆 CRUD + 双写（PG + Milvus）+ Redis 缓存 + 实体提取 + 语义搜索 + 批量操作 + 合并 + 知识图谱
│   ├── retrieval/          # 多阶段检索（无 HTTP 路由，纯内部服务）
│   ├── chat/               # 对话入口（RAG chain: retrieve → build → generate → writeback）
│   ├── admin/              # 管理员接口（用户 / 统计 / 全局记忆 / 归档 / 提炼）
│   ├── model_config/       # 模型连接配置（LLM / 嵌入 / 重排）入库 + Fernet 加密 + 多配置激活
│   ├── relay/              # OpenAI / Anthropic 兼容中转接口（/v1/chat/completions, /v1/messages）+ 认证 + 设置管理
│   └── export/             # 导出功能（Markdown / JSON，含图谱）
```

### 前端

```
admin-web/src/
├── api/                    # Axios 封装（client.ts 统一拦截器 + JWT）
├── stores/                 # Zustand（authStore / sessionStore / memoryStore）
├── hooks/useSSE.ts         # SSE 流式对话核心 hook（@microsoft/fetch-event-source）
├── pages/Chat/             # 对话页（useChatSession hook 管理状态）
├── pages/Login/            # 登录页
├── pages/Sessions/         # 会话列表
└── pages/Memories/         # 记忆管理（列表 / 搜索 / 批量操作 / 合并 / 导入 Markdown / 导出 / 知识图谱）
└── pages/ModelConfigs/     # 管理员模型配置（LLM / 嵌入 / 重排 多配置切换）
└── pages/RelaySettings/    # 管理员中转设置（认证开关 / API Keys / IP 白名单）
```

### 核心数据流（RAG 链路）

1. 用户发消息 → `chat/chain.py` 四步管道
2. `retrieve_step`: Redis 短期缓存 + Milvus 粗召回 + Reranker 精排 + 过滤排序
3. `build_step`: 注入检索结果到 Prompt
4. `generate_step`: LLM 生成（支持 SSE 流式）
5. `writeback_step`: PG + Milvus + Redis 三写

### 检索域内部调用关系

`chat/service.py` → `retrieval/service.py`（唯一入口）→ `retrieval/pipeline.py` → `retrieval/filters.py`

其他模块禁止直接 import pipeline 或 filters。

## 关键约定

- **数据隔离**：所有 service 接口必须接收并透传 `user_id`（从 JWT 提取，不接受请求参数）
- **环境变量**：统一在 `app/shared/config.py` 读取，业务代码不直接用 `os.getenv`
- **路由注册**：所有 HTTP 路由在 `app/main.py` 显式 `include_router`
- **检索域无路由**：`retrieval/` 只对外暴露 `service.py`，是纯内部能力
- **迁移文件**：`migrations/` 目录，按序号命名（0001_init.sql, 0002_...），lifespan 启动时自动执行
- **memory 路由路径优先级**：固定路径端点（`/search`, `/batch-delete`, `/graph` 等）必须在 `/{memory_id}` 动态路径之前注册
- **模型配置入库**：LLM / 嵌入 / 重排的 base_url / api_key / model_name 走 DB（表 `model_configs`），api_key 用 Fernet 加密；上层调用 `model_config.service.get_active_provider(provider_type)` 获取激活配置（带 60s Redis 缓存）。`.env` 中的 `*_API_BASE_URL / *_API_KEY / *_MODEL` 仅作首启种子，运行期不再读取
- **中转接口**：`/v1/chat/completions`（OpenAI 格式）和 `/v1/messages`（Anthropic 格式）挂载在 `app/modules/relay/`；认证/RAG 开关通过 `/admin/relay-settings` 管理，设置存 `relay_settings` 表（Redis 60s 缓存）；API Key 以 SHA-256 哈希存 `relay_api_keys` 表
- **Git 提交**：默认不自动提交，仅当用户明确要求时才 commit

## 服务端口

| 服务 | 端口 | 容器名 |
|------|------|--------|
| 前端 (Nginx) | 3000 | agent-admin-web |
| 后端 (FastAPI) | 8000 | agents-app |
| PostgreSQL | 5432 | agents-postgres-1 |
| Redis | 6379 | agents-redis-1 |
| Milvus | 19530 | agents-milvus-standalone |

## 环境配置

首次启动前 `cp .env.example .env`，必填项：`EMBEDDING_API_KEY`。
`LLM_API_KEY` 留空时种子阶段 fallback 到 `EMBEDDING_API_KEY`。
远程 API 默认走 SiliconFlow（OpenAI 兼容协议），可替换为任意兼容端点。

模型连接信息（base_url / api_key / model_name）首启时按 `.env` 自动种入数据库，
运行期通过 `/admin/model-configs` 管理（多配置切换激活）。生产环境强烈建议显式设置
`MODEL_CONFIG_FERNET_KEY`（生成方式见 `.env.example`），否则派生密钥会随
`JWT_SECRET_KEY` 变更而失效，已加密的 api_key 将无法解密。

## 文档索引

| 文档 | 路径 |
|---|---|
| 变更日志 | CHANGELOG.md |
| 架构概览 | docs/claudeLogs/architecture-overview.md |
| 后端模块详解 | docs/claudeLogs/backend-modules.md |
| 数据模型与数据流 | docs/claudeLogs/data-models-and-flow.md |
| 前端架构 | docs/claudeLogs/frontend-architecture.md |
| 部署运维 | docs/claudeLogs/deployment-guide.md |
| 问题排查 | docs/claudeLogs/troubleshooting.md |
| 设计方案 | docs/AI Agent高相关记忆系统设计方案.md |
| 任务清单 | docs/AI Agent高相关记忆系统可直接执行开发任务清单.md |
