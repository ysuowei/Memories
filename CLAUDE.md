# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

> 本文件全程使用中文，与项目设计文档及用户沟通约定保持一致。

---

## 📋 快速导航

### 核心文档索引

| 文档 | 用途 | 路径 |
|---|---|---|
| **架构概览** | 项目目标、技术栈、目录结构、快速开始 | [docs/claudeLogs/architecture-overview.md](docs/claudeLogs/architecture-overview.md) |
| **后端模块详解** | 所有后端业务域（auth/session/memory/retrieval/chat/admin）详细说明 | [docs/claudeLogs/backend-modules.md](docs/claudeLogs/backend-modules.md) |
| **数据模型与数据流** | PostgreSQL/Milvus/Redis 数据结构 + RAG 链路详解 | [docs/claudeLogs/data-models-and-flow.md](docs/claudeLogs/data-models-and-flow.md) |
| **前端架构** | React 组件、状态管理、SSE 流式对话实现 | [docs/claudeLogs/frontend-architecture.md](docs/claudeLogs/frontend-architecture.md) |
| **部署运维指南** | Docker Compose 部署、环境变量、健康检查、运维命令 | [docs/claudeLogs/deployment-guide.md](docs/claudeLogs/deployment-guide.md) |
| **问题排查** | 已知问题、常见错误、优化方向、调试技巧 | [docs/claudeLogs/troubleshooting.md](docs/claudeLogs/troubleshooting.md) |
| **设计方案** | 系统级设计：架构图、模块划分、数据结构、检索/注入策略 | [docs/AI Agent高相关记忆系统设计方案.md](docs/AI%20Agent高相关记忆系统设计方案.md) |
| **任务清单** | 8 周 / 5 阶段的逐项任务、子任务、交付物、验收标准 | [docs/AI Agent高相关记忆系统可直接执行开发任务清单.md](docs/AI%20Agent高相关记忆系统可直接执行开发任务清单.md) |
| **变更日志** | 项目演进历史、重大变更记录 | [docs/changeLogs/](docs/changeLogs/) |

### 推荐阅读顺序

- **新人上手**：架构概览 → 部署运维指南 → 数据模型与数据流
- **后端开发**：架构概览 → 后端模块详解 → 数据模型与数据流 → 问题排查
- **前端开发**：架构概览 → 前端架构 → 数据模型与数据流（SSE 部分）
- **运维人员**：部署运维指南 → 问题排查 → 架构概览

### 问题排查索引

| 问题类型 | 参考文档 |
|---|---|
| Docker 相关问题 | [docs/DOCKER_TROUBLESHOOTING.md](docs/DOCKER_TROUBLESHOOTING.md) |
| 前后端对齐问题 | [docs/claudeLogs/troubleshooting.md](docs/claudeLogs/troubleshooting.md) §已知问题 |
| 性能优化 | [docs/claudeLogs/troubleshooting.md](docs/claudeLogs/troubleshooting.md) §性能优化方向 |
| 认证错误（401/403） | [docs/claudeLogs/troubleshooting.md](docs/claudeLogs/troubleshooting.md) §常见错误 |
| SSE 连接问题 | [docs/claudeLogs/troubleshooting.md](docs/claudeLogs/troubleshooting.md) §SSE 连接问题 |

---

## 一、项目现状（重要：先读这里再动手）

- **当前阶段**：**第四阶段进行中**（测试已完成，监控待启动）；**第 3.5 阶段已完成**（前端界面）；**第三阶段已完成**（高级检索与管理）；**第五阶段部分启动**（备份脚本已就绪）。
- **代码规模**：后端 79 个 Python 文件（~1,348 行），前端 25+ 个 TypeScript/TSX 文件，4 个数据库迁移文件，测试套件 10+ 个文件（unit/integration/perf）。
- **技术栈**：Python 3.11 + FastAPI + React 18 + TypeScript + Docker Compose + Milvus + PostgreSQL + Redis
- **部署方式**：7 个 Docker 容器（admin-web / app / postgres / redis / milvus / etcd / minio）

**重大变更**：
- ✅ JWT 认证已实现（`user_id` 从 token 提取，不接受请求参数）
- ✅ React 前端界面已实现（SSE 流式对话）
- ✅ 记忆管理 API 已实现（CRUD / 搜索 / 过滤 / 导出）
- ✅ 高级检索过滤已实现（时间衰减 / 去重 / 冲突解决）
- ✅ 测试套件已搭建（pytest 单元 + 集成 + Locust 性能压测）
- ✅ 数据备份脚本已就绪（`scripts/backup.sh` / `scripts/restore.sh`）
- ✅ 架构文档已模块化拆分（6 个专项文档替代单一长文档）

**注意事项**：
- 本仓库采用**纵切业务域**模块化布局（`app/modules/<domain>/`），与任务清单中的扁平路径不同
- 设计文档部分示例代码存在瑕疵，以工程合理性为准（详见架构分析报告 §已知问题）
- 动手前建议用 `Glob` / `Read` 二次确认文件状态

---

## 二、项目目标

构建一个 **AI Agent 高相关记忆系统**：

> 自动存储 AI 会话记录 → 语义检索高相关历史片段 → 精准注入 Prompt，
> 解决长会话上下文窗口受限与无关历史干扰回答质量的问题。

核心闭环：**自动存储 — 智能检索 — 精准注入**。

---

## 三、快速开始

### 3.1 环境要求
- Docker + Docker Compose
- Python 3.11+（本地开发）
- Node.js 18+（前端开发）

### 3.2 启动服务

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

### 3.3 默认账号
- 管理员：username=`admin`, password=`admin123`

详见：[docs/deployment.md](docs/deployment.md)

---

## 四、技术栈概览

| 维度 | 选型 | 状态 |
|---|---|---|
| 后端框架 | FastAPI + Uvicorn | ✅ |
| 前端框架 | React 18 + TypeScript + Vite | ✅ |
| 向量数据库 | Milvus 2.4 | ✅ |
| 关系数据库 | PostgreSQL 16 | ✅ |
| 缓存 | Redis 7 | ✅ |
| 认证 | JWT（python-jose + bcrypt） | ✅ |
| 远程 API | OpenAI 兼容协议（嵌入/重排/LLM） | ✅ |

完整技术栈详见：[docs/claudeLogs/architecture-overview.md](docs/claudeLogs/architecture-overview.md) §技术栈

---

## 五、目录结构（纵切业务域）

```
app/
├── main.py                    # FastAPI 入口
├── shared/                    # 共享基础设施
│   ├── config.py              # 环境变量配置
│   ├── embeddings.py          # 远程嵌入 API（双层缓存）
│   ├── llm.py                 # LLM 调用（同步 + 流式）
│   └── ...
├── modules/                   # 业务域（纵切）
│   ├── auth/                  # 认证域
│   ├── session/               # 会话域
│   ├── memory/                # 记忆域
│   ├── retrieval/             # 检索域（无 HTTP 路由）
│   ├── chat/                  # 对话域
│   └── admin/                 # 管理员域
└── ...

admin-web/src/
├── api/                       # API 封装
├── stores/                    # Zustand 状态管理
├── pages/                     # 页面组件
└── ...
```

完整目录结构详见：[docs/claudeLogs/architecture-overview.md](docs/claudeLogs/architecture-overview.md) §目录结构

---

## 六、核心数据流

### 6.1 RAG 链路（写路径）

```
用户发送消息 → 检索相关历史 → 构建 Prompt → LLM 生成 → 回写记忆
                                                    ↓
                                    PostgreSQL + Milvus 双写
```

### 6.2 多阶段检索（读路径）

```
1. Redis 短期缓存（最近 10 轮）
2. Milvus 粗召回（向量相似度，top 50）
3. BGE Reranker 精排（交叉编码器，top 10-20）
4. 过滤（时间衰减 + 去重 + 冲突解决 + 归档过滤）
5. 排序截断（relevance × importance，top 3-8）
```

详见：[docs/claudeLogs/data-models-and-flow.md](docs/claudeLogs/data-models-and-flow.md) §核心数据流

---

## 七、数据模型

### 7.1 PostgreSQL 表

- `users`：用户表（id / username / password_hash / is_admin）
- `sessions`：会话表（id / user_id / title）
- `memories`：记忆表（id / user_id / session_id / turn_id / user_query / ai_response / importance_score / is_archived）

### 7.2 Milvus 集合

- `agent_memories`：向量集合（memory_id / user_id / session_id / embedding[1024]）
- 索引：IVF_FLAT + COSINE

### 7.3 Redis 缓存

- 短期记忆：`recent:{user_id}:{session_id}` → 最近 10 轮
- 嵌入缓存：`embed:{model}:{sha256(text)}` → 向量（7 天 TTL）

详见：[docs/claudeLogs/data-models-and-flow.md](docs/claudeLogs/data-models-and-flow.md) §数据模型

---

## 八、API 接口

| 路由 | 方法 | 功能 | 认证 |
|---|---|---|---|
| `/health` | GET | 健康检查 | ❌ |
| `/auth/login` | POST | 用户登录 | ❌ |
| `/sessions` | GET/POST | 会话管理 | ✅ |
| `/chat` | POST | 对话（流式/非流式） | ✅ |
| `/memories` | GET/PUT/DELETE | 记忆管理 | ✅ |
| `/admin/*` | * | 管理员接口 | 🔐 Admin |

完整接口清单详见：[docs/claudeLogs/backend-modules.md](docs/claudeLogs/backend-modules.md) §API 接口

---

## 九、常用命令

```bash
# 启动服务
docker-compose up -d

# 查看日志
docker logs agents-app --tail 50
docker logs agent-admin-web --tail 50

# 重启服务
docker-compose restart app
docker-compose restart admin-web

# 健康检查
curl http://localhost:8000/health
curl http://localhost:3000

# 登录获取 token
curl -X POST http://localhost:8000/auth/login \
  -H "Content-Type: application/json" \
  -d '{"username": "admin", "password": "admin123"}'

# 运行 smoke 验证脚本
python scripts/smoke_3_3.py        # JWT 认证 + 数据隔离
python scripts/smoke_3_1_2_3.py    # 第三阶段全量验证
bash scripts/verify_services.sh    # 服务可达性
bash scripts/check_status.sh       # Docker 容器状态

# 测试套件（第四阶段已就绪）
pytest tests/unit/                 # 单元测试
pytest tests/integration/          # 集成测试（端到端 RAG）
pytest tests/unit/modules/memory/test_service.py  # 单文件
pytest -k "test_security" -v       # 按关键字过滤
locust -f tests/perf/locustfile.py --host=http://localhost:8000  # 性能压测

# 数据备份与恢复（第五阶段已就绪）
bash scripts/backup.sh             # 备份 PostgreSQL + Milvus + Redis
bash scripts/restore.sh <date>     # 按日期恢复
```

---

## 十、开发约定

### 10.1 模块约定

1. **自包含原则**：每个 `app/modules/<domain>/` 内部尽量自给自足
2. **路由集中注册**：所有 HTTP 路由在 `app/main.py` 显式注册
3. **检索域无路由**：`retrieval/` 是纯业务能力，只对外暴露 `service.py`
4. **数据隔离强约束**：所有 `service` 接口必须接收并透传 `user_id`

### 10.2 Git 提交策略

- **默认不自动提交**：完成改动后仅汇报"已改动哪些文件、未提交"
- 仅当用户明确说"提交"/"顺便提交"时才执行 `git commit`

### 10.3 语言约定

- 全程使用中文进行沟通、代码注释、提交信息、文档撰写

---

## 十一、路线图

| 阶段 | 状态 | 核心交付 |
|---|---|---|
| 第一阶段 | ✅ | 环境搭建、FastAPI 骨架 |
| 第二阶段 | ✅ | 记忆双写、多阶段检索、RAG 链 |
| 第三阶段 | ✅ | 分层记忆、JWT 认证、记忆管理 API |
| 第 3.5 阶段 | ✅ | React 前端界面、SSE 流式对话 |
| 第四阶段 | 🔄 | 测试套件 ✅（unit/integration/perf）；性能优化 ⏳；监控 ⏳ |
| 第五阶段 | 🔄 | 备份脚本 ✅；HTTPS ⏳；生产部署 ⏳ |

---

## 十二、已知问题

1. **前后端对齐问题**（已修复）：422 错误、嵌入 API 错误、SSE 帧解析错误
2. **设计文档瑕疵**：时间戳获取错误、缺少过滤字段、未写 PostgreSQL 等

详见：[docs/claudeLogs/troubleshooting.md](docs/claudeLogs/troubleshooting.md) §已知问题

---

## 十三、后续优化方向

- [ ] 知识图谱（长期记忆结构化）
- [ ] 多模态记忆（图片 / 音频 / 视频）
- [ ] 向量索引升级（HNSW / GPU 加速）
- [ ] 分布式部署（Milvus 集群 / PG 主从）
- [ ] 单元测试（目标覆盖率 > 80%）

详见：[docs/claudeLogs/troubleshooting.md](docs/claudeLogs/troubleshooting.md) §后续优化方向

---

**文档维护**：本文件作为索引，详细内容请查阅对应的专项文档。建议每完成一个阶段后同步更新。
