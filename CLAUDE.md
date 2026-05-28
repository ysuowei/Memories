# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

> 本文件全程使用中文，与项目设计文档及用户沟通约定保持一致。

---

## 一、项目现状（重要：先读这里再动手）

- **当前阶段**：**设计 / 规划阶段，尚无任何源代码**。
- **仓库内容**：仅存在 `docs/` 目录，包含两份中文设计文档；**根目录没有** `requirements.txt`、`docker-compose.yml`、`app/`、`tests/` 等所有在文档中被提及的产物。
- **后续实例注意**：本文件中提到的目录结构、依赖、命令、API 等，**绝大多数是"将要建立"的规划**，不是"已经存在"的事实。在动手编码前，务必先用 `Glob` / `Read` 确认文件是否真实存在，避免基于幻觉操作。
- **设计文档自带免责声明**："文档部分内容可能由 AI 生成"——遇到与现实不符或明显错误的地方（见第九节），以工程合理性为准，不要照搬。
- **结构与文档不一致提醒**：本仓库的代码结构已采用**纵切业务域**模块化布局（详见第五节），与 `docs/` 任务清单里给出的扁平分层路径（如 `app/services/memory_service.py`）**不同**。遇到任务清单中的路径，按以下映射理解：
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

## 四、规划中的技术栈

| 维度 | 选型 |
|---|---|
| 语言运行时 | Python 3.11+ |
| Web 框架 | FastAPI 0.110+ / Uvicorn |
| Agent 框架 | LangChain v0.2 |
| 向量数据库 | Milvus 2.4（standalone，向量维度 1024，索引 IVF_FLAT） |
| 关系数据库 | PostgreSQL 16 |
| 缓存 | Redis 7 |
| 嵌入模型 | `BAAI/bge-m3` |
| 重排序模型 | `BAAI/bge-reranker-v2-m3` |
| LLM | 待任务 2.3 决策（候选：OpenAI / DashScope / Claude / ChatGLM / Kimi 等） |
| 认证 | JWT |
| 监控 | Prometheus + Grafana（第四阶段引入） |

---

## 五、规划中的目录结构（纵切业务域 / 模块化）

本项目采用 **Vertical Slice / DDD-lite** 风格：一个业务域 = `app/modules/` 下的一个自包含子目录，跨域协作通过 `app/shared/` 或显式 import 业务域 `service` 完成。

```
agents/                           # 仓库根（= 项目根）
├── CLAUDE.md
├── .gitignore
├── docker-compose.yml            # 占位，待任务 1.2.1 填充
├── requirements.txt              # 占位，待任务 1.1.2 填充
├── docs/                         # 设计文档（仅此目录已有内容）
├── config/                       # 配置文件目录（.gitkeep 占位）
├── docker/                       # Dockerfile / 初始化脚本（.gitkeep 占位）
├── app/
│   ├── __init__.py
│   ├── main.py                   # FastAPI 入口，集中注册所有模块 router；含 /health
│   ├── shared/                   # 共享基础设施（被多个模块使用）
│   │   ├── __init__.py
│   │   ├── config.py             # 应用配置（pydantic-settings）
│   │   ├── database.py           # PostgreSQL + Milvus + Redis 连接池
│   │   ├── embeddings.py         # BGE-m3 封装
│   │   ├── reranker.py           # BGE-reranker-v2-m3 封装
│   │   ├── llm.py                # LLM 客户端（提供方待 2.3 决策）
│   │   ├── prompts.py            # Prompt 模板与 token 计数
│   │   ├── logger.py             # 日志
│   │   └── exceptions.py         # 全局异常处理
│   ├── modules/                  # 业务域纵切目录
│   │   ├── __init__.py
│   │   ├── memory/               # 记忆域：CRUD、双写、重要性评分、归档、提炼
│   │   │   ├── __init__.py
│   │   │   ├── router.py
│   │   │   ├── service.py
│   │   │   ├── schemas.py
│   │   │   ├── models.py
│   │   │   └── repository.py     # 可选，封装 PG/Milvus 双写
│   │   ├── retrieval/            # 检索域：多阶段流水线（无独立 HTTP 路由）
│   │   │   ├── __init__.py
│   │   │   ├── service.py
│   │   │   ├── pipeline.py       # 粗召回 → 精排 → 过滤
│   │   │   └── filters.py        # 相似度阈值、时间、冗余、冲突、上下文规则
│   │   ├── chat/                 # 对话域：RAG 编排
│   │   │   ├── __init__.py
│   │   │   ├── router.py         # /chat
│   │   │   ├── service.py
│   │   │   ├── schemas.py
│   │   │   └── chain.py          # LangChain Runnable 链
│   │   ├── session/              # 会话管理
│   │   │   ├── __init__.py
│   │   │   ├── router.py
│   │   │   ├── service.py
│   │   │   ├── schemas.py
│   │   │   └── models.py
│   │   ├── auth/                 # 用户与权限
│   │   │   ├── __init__.py
│   │   │   ├── router.py
│   │   │   ├── service.py
│   │   │   ├── schemas.py
│   │   │   ├── models.py
│   │   │   ├── deps.py           # FastAPI 依赖（get_current_user 等）
│   │   │   └── security.py       # JWT / 密码哈希
│   │   ├── admin/                # 管理后台与统计
│   │   │   ├── __init__.py
│   │   │   ├── router.py
│   │   │   ├── service.py
│   │   │   └── schemas.py
│   │   └── export/               # 记忆导出
│   │       ├── __init__.py
│   │       ├── router.py
│   │       └── service.py
│   ├── tasks/                    # 定时 / 后台任务（归档、提炼、批量索引）
│   │   ├── __init__.py
│   │   ├── memory_archive.py
│   │   └── memory_refine.py
│   └── utils/                    # 通用小工具
│       └── __init__.py
└── tests/                        # 镜像 modules 结构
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
7. **当前进度**：以上目录结构**已全部就位**（空 `__init__.py`），但 `router.py` / `service.py` / `schemas.py` 等业务文件**尚未创建**，将在任务清单第二阶段开始填充。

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
  "embedding": [/* 1024 维 */]
}
```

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

过滤硬规则：

- 余弦相似度 `< 0.6` 直接丢弃
- 记忆 > 1 年：除非相似度 `> 0.85`，否则丢弃
- 内容相似度 `> 0.9` 的多条记忆，只保留最新一条
- 同一问题的新旧矛盾回答，只保留最新正确版本
- 当前会话已出现过的记忆不重复注入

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

---

## 十、规划中的常用命令

> ⚠️ 以下命令**全部为规划中**。当前仓库**没有** `docker-compose.yml`、`requirements.txt`、`app/main.py`，执行会直接失败。
> 它们对应任务清单第一阶段（第 1 周）的产物，仅作为"实施完成后这样用"的参考。

```bash
# —— 规划中：尚未生效（等待第一阶段任务 1.1 / 1.2 完成）——

# 安装依赖
pip install -r requirements.txt

# 启动基础服务（Milvus / PostgreSQL / Redis）
docker-compose up -d

# 启动 API 服务（开发模式）
uvicorn app.main:app --reload --host 0.0.0.0 --port 8000

# 健康检查
curl http://localhost:8000/health

# 运行测试
pytest                          # 全部
pytest tests/integration/       # 仅集成测试
pytest tests/path/to_test.py::test_name   # 单个用例

# 性能测试（第四阶段引入）
locust -f tests/perf/locustfile.py
```

服务默认地址（来自任务清单 1.1.3）：

- API：`http://localhost:8000`
- Milvus 控制台：`http://localhost:9091`
- PostgreSQL：`localhost:5432`（库名 `agent_memory`）
- Redis：`localhost:6379/0`

---

## 十一、实施路线图（用于定位"现在应该做什么"）

| 阶段 | 周次 | 目标 | 核心交付 |
|---|---|---|---|
| 一 | 第 1 周 | 环境搭建 | 目录结构、`requirements.txt`、`docker-compose.yml`、FastAPI 骨架、`/health` |
| 二 | 第 2–3 周 | 核心功能 | 记忆双写、多阶段检索、RAG 链、`/chat` 接口 |
| 三 | 第 4–5 周 | 进阶功能 | 分层记忆、归档、提炼、记忆管理 API、JWT 认证、数据隔离 |
| 四 | 第 6–7 周 | 性能优化与测试 | 向量量化、缓存、批量、动态上下文、单测/集成/性能/准确率测试 |
| 五 | 第 8 周 | 部署与上线 | `docker-compose.prod.yml`、Nginx、HTTPS、备份、监控告警、文档 |

**当前位置**：第一阶段之前，仓库尚未初始化。后续 Claude 实例若被要求"开始写代码"，第一件事应该是与用户确认是否从任务 1.1.1（创建项目目录结构与 Git 仓库）开始。

---

## 十二、与用户的工作约定

- **语言**：全程使用中文进行沟通、代码注释、提交信息、文档撰写。
- **Git 提交策略（用户偏好）**：**默认不自动 `git add` / `git commit`**。完成任何代码或配置改动后，仅汇报"已改动哪些文件、未提交"，由用户在合适时机显式指示"提交"或自行处理。例外：仅当用户在当前任务中明确说"顺便提交"/"完成后提交"等指令时才执行提交。**不**自动暂存到 index、**不**自动推送远程。
- **禁止事项**：未经允许不提交 / 推送代码、不启动服务、不编造不存在的库或 API。
- **类型规范**：若引入 TypeScript 子项目，严格类型定义，避免 `any`。
