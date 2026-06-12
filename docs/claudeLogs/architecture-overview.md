# 项目概览 - AI Agent 高相关记忆系统

> 生成时间：2026-06-12  
> 当前阶段：第 4 阶段已完成（中转接口开发）

---

## 📊 基本信息

- **项目名称**：AI Agent Memory System（AI Agent 高相关记忆系统）
- **版本**：v0.1.0
- **开发阶段**：第 3.5 阶段已完成（前端界面），第四阶段待启动（可观测性与优化）
- **代码规模**：
  - 后端：79 个 Python 文件，约 1,348 行核心代码
  - 前端：25+ 个 TypeScript/TSX 文件
  - 数据库迁移：4 个 SQL 文件
- **技术栈**：Python 3.11 + FastAPI + React 18 + TypeScript + Docker Compose

---

## 🎯 核心目标

解决 AI 对话系统的**长会话上下文窗口受限**与**无关历史干扰回答质量**问题，通过：

1. **自动存储**：会话记录双写（PostgreSQL + Milvus）
2. **智能检索**：多阶段向量检索（粗召回 → 精排 → 过滤）
3. **精准注入**：高相关记忆注入 Prompt，提升回答质量

**核心闭环**：**自动存储 — 智能检索 — 精准注入**

---

## 🏗️ 系统架构

### 整体架构（三层设计）

```
┌─────────────────────────────────────────────────────────────────┐
│                    用户交互层                                      │
│  ┌──────────────┐  ┌──────────────┐  ┌───────────────────────┐  │
│  │  Web UI      │  │  Mobile App  │  │   第三方客户端          │  │
│  │ (React SPA)  │  │  (规划中)     │  │(OpenAI/Anthropic SDK) │  │
│  └──────────────┘  └──────────────┘  └───────────┬───────────┘  │
└───────────────────────────────────────────────────┼───────────────┘
                            ↓ HTTP/SSE              │
┌───────────────────────────────────────────────────┼───────────────┐
│                    Agent 核心层                     │               │
│  ┌──────────────────┐  ┌──────────────┐  ┌──────▼──────────┐   │
│  │  会话管理器      │→│  记忆检索器   │→│ LLM 推理引擎    │   │
│  │  (Session)      │  │ (Retrieval)  │  │  (Chat)        │   │
│  └──────────────────┘  └──────────────┘  └─────────────────┘   │
│  ┌──────────────────┐  ┌──────────────┐  ┌─────────────────┐   │
│  │ 中转接口         │←│ 模型配置     │→│ 多协议分发      │   │
│  │(Relay: OpenAI/  │  │(ModelConfig)│  │(OpenAI/Anthropic)│  │
│  │ Anthropic兼容)  │  └──────────────┘  └─────────────────┘   │
│  └───────┬──────────┘           ↓                  ↓             │
│          │         ┌──────────────────────────────────────┐    │
│          │         │  记忆写回（Memory Writeback）         │    │
│          └────────→└──────────────────────────────────────┘    │
└─────────────────────────────────────────────────────────────────┘
                            ↓
┌─────────────────────────────────────────────────────────────┐
│                    知识库层                                   │
│  ┌──────────────┐  ┌──────────────┐  ┌──────────────┐      │
│  │ PostgreSQL   │  │   Milvus     │  │    Redis     │      │
│  │ (结构化数据)  │  │  (向量数据)   │  │ (短期缓存)    │      │
│  └──────────────┘  └──────────────┘  └──────────────┘      │
└─────────────────────────────────────────────────────────────┘
```

---

## 🛠️ 技术栈

| 维度 | 选型 | 状态 |
|---|---|---|
| 后端框架 | FastAPI + Uvicorn | ✅ |
| 前端框架 | React 18 + TypeScript + Vite | ✅ |
| 向量数据库 | Milvus 2.4 | ✅ |
| 关系数据库 | PostgreSQL 16 | ✅ |
| 缓存 | Redis 7 | ✅ |
| 认证 | JWT（python-jose + bcrypt） | ✅ |
| 远程 API | OpenAI 兼容协议（嵌入/重排/LLM） | ✅ |
| 容器化 | Docker Compose | ✅ |
| UI 组件库 | Ant Design 5 | ✅ |
| 状态管理 | Zustand 4 | ✅ |

---

## 📁 目录结构（纵切业务域）

采用 **Vertical Slice / DDD-lite** 风格：一个业务域 = `app/modules/` 下的一个自包含子目录。

```
app/
├── main.py                    # FastAPI 入口，路由注册
├── shared/                    # 共享基础设施层
│   ├── config.py              # 环境变量配置
│   ├── db.py                  # SQLAlchemy Core 引擎
│   ├── database.py            # Redis 客户端
│   ├── milvus.py              # Milvus 集合管理
│   ├── embeddings.py          # 远程嵌入 API（双层缓存 + model_config 激活）
│   ├── reranker.py            # 远程重排 API（model_config 激活）
│   ├── llm.py                 # LLM 调用（同步 + 流式 + 多协议分发）
│   └── ...
│
├── modules/                   # 业务域（纵切）
│   ├── auth/                  # 认证域
│   ├── session/               # 会话域
│   ├── memory/                # 记忆域
│   ├── retrieval/             # 检索域（无 HTTP 路由）
│   ├── chat/                  # 对话域
│   ├── relay/                 # 中转接口域（OpenAI/Anthropic 兼容）
│   ├── model_config/          # 模型配置域（多 provider 管理）
│   └── admin/                 # 管理员域
└── ...

admin-web/src/
├── api/                       # API 封装
│   ├── relay.ts              # 中转设置 API
│   └── modelConfigs.ts       # 模型配置 API
├── stores/                    # Zustand 状态管理
│   └── modelStore.ts         # 模型配置选择状态
├── pages/                     # 页面组件
│   ├── ModelConfigs/         # 模型配置管理页
│   └── RelaySettings/        # 中转设置管理页
├── hooks/                     # 自定义 Hooks
└── ...
```

完整目录结构详见：[backend-modules.md](backend-modules.md)

---

## 🚀 快速开始

### 环境要求

- Docker + Docker Compose
- Python 3.11+（本地开发）
- Node.js 18+（前端开发）

### 启动服务

```bash
# 1. 配置环境变量（首次启动前）
cp .env.example .env
# 编辑 .env，至少填入 EMBEDDING_API_KEY

# 2. 启动所有服务
docker-compose up -d

# 3. 访问服务
# - 前端：http://localhost:3000
# - 后端：http://localhost:8000
# - API 文档：http://localhost:8000/docs
```

### 默认账号

- 管理员：username=`admin`, password=`admin123`

详见：[deployment-guide.md](deployment-guide.md)

---

## 🗺️ 路线图

| 阶段 | 状态 | 核心交付 |
|---|---|---|
| 第一阶段 | ✅ | 环境搭建、FastAPI 骨架 |
| 第二阶段 | ✅ | 记忆双写、多阶段检索、RAG 链 |
| 第三阶段 | ✅ | 分层记忆、JWT 认证、记忆管理 API |
| 第 3.5 阶段 | ✅ | React 前端界面、SSE 流式对话 |
| 第四阶段 | ✅ | 中转接口、模型配置入库、多协议分发 |
| 第五阶段 | ⏳ | 性能优化、测试、监控、生产部署 |

---

## 📚 相关文档

- [后端模块详解](backend-modules.md) - 所有后端业务域的详细说明
- [数据模型与数据流](data-models-and-flow.md) - PostgreSQL/Milvus/Redis 数据结构 + RAG 链路
- [前端架构](frontend-architecture.md) - React 组件、状态管理、SSE 实现
- [部署运维指南](deployment-guide.md) - Docker Compose、环境变量、健康检查
- [问题排查](troubleshooting.md) - 已知问题、优化方向、常见错误

---

## 🔗 常用链接

- **API 文档**：http://localhost:8000/docs（FastAPI 自动生成）
- **Milvus 控制台**：http://localhost:9091
- **健康检查**：http://localhost:8000/health

---

**文档维护**：本文档应随项目演进持续更新，建议每完成一个阶段后同步修订。
