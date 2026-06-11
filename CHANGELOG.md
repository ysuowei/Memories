# 变更日志 (CHANGELOG)

本文件记录 AI Agent 高相关记忆系统的所有重要变更。

格式基于 [Keep a Changelog](https://keepachangelog.com/zh-CN/1.0.0/)。

---

## [Unreleased]

### 新增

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
