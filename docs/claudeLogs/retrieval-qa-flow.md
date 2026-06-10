# 🔍 检索智能问答流程完整梳理

## 📋 目录
1. [整体架构](#整体架构)
2. [API 入口](#api-入口)
3. [RAG 四步链](#rag-四步链)
4. [多阶段检索流水线](#多阶段检索流水线)
5. [Prompt 构建](#prompt-构建)
6. [数据回写](#数据回写)
7. [归档记忆检索](#归档记忆检索)
8. [Markdown 导入](#markdown-导入)
9. [知识图谱](#知识图谱)
10. [性能优化](#性能优化)

---

## 整体架构

```
┌─────────────────────────────────────────────────────────────────────────────┐
│                         前端 (React)                                         │
│  ┌───────────────────────────────────────────────────────────────────────┐ │
│  │  1. 用户输入消息                                                       │ │
│  │  2. 流式/非流式渲染响应 (SSE)                                          │ │
│  │  3. 显示检索到的记忆来源                                               │ │
│  │  4. Markdown 文档导入                                                 │ │
│  │  5. 知识图谱可视化                                                     │ │
│  └───────────────────────────────────────────────────────────────────────┘ │
└─────────────────────────────────────┬───────────────────────────────────────┘
                                      │
                                      ├─ POST /chat
                                      │
┌─────────────────────────────────────▼───────────────────────────────────────┐
│                      FastAPI 路由层 (chat/router.py)                       │
│  ┌───────────────────────────────────────────────────────────────────────┐ │
│  │  • JWT 认证 (get_current_user)                                        │ │
│  │  • 流式判定: req.stream / Accept:text/event-stream / 默认配置        │ │
│  │  • 分发: chat_sync() / chat_stream()                                  │ │
│  └───────────────────────────────────────────────────────────────────────┘ │
└─────────────────────────────────────┬───────────────────────────────────────┘
                                      │
┌─────────────────────────────────────▼───────────────────────────────────────┐
│                   Chat 业务编排层 (chat/service.py)                        │
│  ┌───────────────────────────────────────────────────────────────────────┐ │
│  │  • 模型白名单校验                                                      │ │
│  │  • 流式响应组装 (SSE 帧格式)                                          │ │
│  └───────────────────────────────────────────────────────────────────────┘ │
└─────────────────────────────────────┬───────────────────────────────────────┘
                                      │
┌─────────────────────────────────────▼───────────────────────────────────────┐
│                    RAG 四步链 (chat/chain.py)                              │
│  ┌───────────────────────────────────────────────────────────────────────┐ │
│  │  1. retrieve_step: 会话管理 + 记忆检索                                │ │
│  │  2. build_step: Prompt 构建                                           │ │
│  │  3. generate_step: LLM 生成 (同步/流式)                              │ │
│  │  4. writeback_step: 保存记忆 + 会话标题更新                          │ │
│  └───────────────────────────────────────────────────────────────────────┘ │
└─────────────────────────────────────┬───────────────────────────────────────┘
                                      │
┌─────────────────────────────────────▼───────────────────────────────────────┐
│                 检索服务 (retrieval/service.py)                            │
│  ┌───────────────────────────────────────────────────────────────────────┐ │
│  │  • pipeline.run(req, exclude_ids)  # 唯一入口                          │ │
│  └───────────────────────────────────────────────────────────────────────┘ │
└─────────────────────────────────────┬───────────────────────────────────────┘
                                      │
┌─────────────────────────────────────▼───────────────────────────────────────┐
│            多阶段检索流水线 (retrieval/pipeline.py)                       │
│  ┌───────────────────────────────────────────────────────────────────────┐ │
│  │  0. Redis 缓存查询 (并行)                                              │ │
│  │  1. 向量嵌入生成 (并行)                                                │ │
│  │  2. Milvus 粗召回 (cosine 相似度)                                     │ │
│  │  3. PG 回查完整数据 (含 is_archived 状态)                             │ │
│  │  4. Reranker 精排 (交叉编码器)                                        │ │
│  │  5. 过滤层 (filters.apply)                                            │ │
│  │  6. 时间衰减打分 + 排序 + 截断                                         │ │
│  │  7. 合并缓存与向量结果 (归档记忆正常参与)                             │ │
│  └───────────────────────────────────────────────────────────────────────┘ │
└─────────────────────────────────────┬───────────────────────────────────────┘
                                      │
┌─────────────────────────────────────▼───────────────────────────────────────┐
│                 数据层 (PG + Milvus + Redis)                              │
│  ┌───────────────────────────────────────────────────────────────────────┐ │
│  │  • memories 表 (结构化记忆 + is_archived 标记)                        │ │
│  │  • Milvus collection (向量索引 - 无归档状态)                         │ │
│  │  • Redis (当前会话最近记忆缓存)                                      │ │
│  └───────────────────────────────────────────────────────────────────────┘ │
└─────────────────────────────────────────────────────────────────────────────┘
```

---

## API 入口

### 端点: `POST /chat`

**请求体 (ChatRequest):**
```typescript
{
  session_id?: string;          // 会话 ID，不传则新建
  message: string;               // 用户输入消息
  stream?: boolean;             // 是否流式响应
  model?: string;               // 模型名称（白名单校验）
}
```

**响应模式:**

| 模式 | 判定优先级 | 响应格式 |
|------|------------|---------|
| 流式 | `req.stream: true` > `Accept:text/event-stream` > 配置默认 | SSE 流 |
| 非流式 | 否则 | JSON |

**SSE 帧格式:**
```
event: delta   data: {"text": "..."}        // 每个文本片段一帧
event: meta    data: {"session_id": "...", "memory_id": "...", "turn_id": N, "retrieved_memory_ids": [...]}
event: done    data: {}
event: error   data: {"message": "..."}     // 异常时
```

---

## RAG 四步链

### Step 1: Retrieve (检索)
```python
def retrieve_step(req: ChatRequest, *, user_id: UUID) -> tuple[UUID, list[RetrievedMemory]]:
    """确定 session_id（必要时新建会话），并执行多阶段检索。"""
    if req.session_id is None:
        new_session = create_session(SessionCreate(user_id=user_id, title=None))
        session_id = new_session.id
        retrieved = []  # 新会话无历史可检索
    else:
        session_id = req.session_id
        retrieved = retrieve_memories(RetrieveQuery(
            user_id=user_id,
            session_id=session_id,
            query=req.message,
        ))
    return session_id, retrieved
```

### Step 2: Build (构建 Prompt)
```python
def build_step(user_message: str, retrieved: list[RetrievedMemory]) -> list[ChatMessage]:
    """调用 prompts.build_messages() 组装系统提示 + 相关记忆 + 当前查询。"""
    return prompts.build_messages(user_message, retrieved)
```

### Step 3: Generate (LLM 生成)
```python
# 同步模式
def generate_step_sync(messages: list[ChatMessage], *, model: str | None) -> str:
    return llm.chat_complete(messages, model=model)

# 流式模式
def generate_step_stream(messages: list[ChatMessage], *, model: str | None) -> Iterator[str]:
    return llm.chat_complete_stream(messages, model=model)
```

### Step 4: Writeback (数据回写)
```python
def writeback_step(
    *, user_id: UUID, session_id: UUID, user_message: str, ai_response: str,
) -> MemoryResponse:
    # 保存记忆（PG + Milvus + Redis 三写）
    memory = save_memory(MemoryCreate(...))
    # 首轮回话自动更新会话标题
    update_session_title_if_empty(session_id, user_message)
    return memory
```

---

## 多阶段检索流水线

### 完整流水线 (retrieval/pipeline.py)

```
用户查询
      │
      ├─ [并行]──────────────────┐
      │                           │
      ├─ Redis 缓存查询          ├─ 当前会话最近 N 条记忆
      │                           │
      └─ Embedding API 调用      └─ 查询文本向量化
                              │
              ┌───────────────┴───────────────┐
              │  Milvus 粗召回               │
              │  (user_id + session_id 过滤) │
              │  cosine 相似度 Top 50-100  │
              │  【归档记忆正常参与召回】      │
              └───────────────┬───────────────┘
                              │
              ┌───────────────┴───────────────┐
              │  PG 回查完整数据              │
              │  (获取 entities/topics/      │
              │   is_archived 等)            │
              └───────────────┬───────────────┘
                              │
              ┌───────────────┴───────────────┐
              │  Reranker 精排                │
              │  (交叉编码器重打分)            │
              └───────────────┬───────────────┘
                              │
              ┌───────────────┴───────────────┐
              │  过滤层 (filters.apply)      │
              ├───────────────────────────────┤
              │  1. 相似度阈值过滤            │
              │  2. 旧记忆时间过滤 (>1年且<0.85)│
              │  3. exclude_ids 去重         │
              │  4. 内容去重 (>0.9 相似度)    │
              │  5. 冲突解决 (保留最新)      │
              │  【归档记忆不被过滤】           │
              └───────────────┬───────────────┘
                              │
              ┌───────────────┴───────────────┐
              │  最终打分排序                 │
              │  final_score = relevance ×    │
              │                decayed_importance │
              └───────────────┬───────────────┘
                              │
              ┌───────────────┴───────────────┐
              │  合并缓存 + 向量结果          │
              │  (取最高 final_score)         │
              └───────────────┬───────────────┘
                              │
              ┌───────────────┴───────────────┐
              │  Top K 截断 (默认 3-8)       │
              └───────────────────────────────┘
                              │
                    [RetrievedMemory 列表]
                    (含 is_archived 标记)
```

### 性能优化亮点

| 优化项 | 实现方式 |
|--------|---------|
| **并行查询** | Redis 缓存 + Embedding API 同时调用 (ThreadPoolExecutor) |
| **缓存短路** | Redis 命中直接返回，跳过向量检索 |
| **时间打点** | 各阶段耗时记录 (DEBUG 日志) |
| **空结果短路** | Milvus 无结果直接返回缓存 |

---

## Prompt 构建

### 模板 (shared/prompts.py)

```python
def build_messages(user_message: str, retrieved: list[RetrievedMemory]) -> list[ChatMessage]:
    """
    组装格式:
    ┌─────────────────────────────────────────┐
    │  系统提示: 你是有长期记忆的 AI 助手...  │
    ├─────────────────────────────────────────┤
    │  [相关历史记忆]                         │
    │  ─────────────────────────────────      │
    │  1. 用户: ...                          │
    │     AI: ...                            │
    │  2. 用户: ...                          │
    │     AI: ...                            │
    ├─────────────────────────────────────────┤
    │  当前查询: {user_message}               │
    ├─────────────────────────────────────────┤
    │  你的回答:                              │
    └─────────────────────────────────────────┘
    """
```

**注入记忆规则:**
- 按 `final_score` 降序排列
- 不超过上下文窗口限制
- 标注来源记忆的 relevance_score
- 归档记忆正常参与注入，UI 会显示 [已归档] 标记

---

## 数据回写

### 三写流程

```
用户 + AI 对话
      │
      ├─ 1. 信息提取 (LLM)
      │     ├─ entities: 命名实体
      │     ├─ topics: 主题标签
      │     └─ summary: 对话摘要
      │
      ├─ 2. 重要性打分 (规则引擎)
      │     ├─ 基础分: 0.5
      │     ├─ 明确指令"记住": +1.0
      │     ├─ 弱关键词: +0.2
      │     ├─ 实体≥3: +0.3
      │     ├─ 强情感+感叹号: +0.2
      │     ├─ is_pinned: +0.5
      │     └─ clamp(0, 1)
      │
      ├─ 3. 向量嵌入 (Embedding API)
      │
      ├─ 4. PostgreSQL 写入
      │     └─ memories 表
      │         (is_archived 默认 false)
      │
      ├─ 5. Milvus 写入
      │     └─ id + vector + user_id + session_id + importance
      │         (不存 is_archived)
      │
      └─ 6. Redis 缓存推送
            └─ 当前会话最近记忆
```

### 会话标题自动更新

```python
# 首轮回话触发
update_session_title_if_empty(session_id, user_message):
    # 使用 LLM 从首句生成简洁标题 (≤20 字)
    # 幂等：仅当 title 为空时写入
```

---

## 归档记忆检索

### 设计原则
- **归档记忆完全开放检索** (方案 A)
- 归档状态仅作为 UI 标记，不影响检索流程
- Milvus 中不存储归档状态，减少向量索引复杂度
- PG 回查时获取 `is_archived` 状态，随 RetrievedMemory 返回

### 归档/取消归档操作
```python
# 批量归档
POST /memories/batch-archive
body: {"memory_ids": ["uuid1", "uuid2"]}

# 批量取消归档
POST /memories/batch-unarchive
body: {"memory_ids": ["uuid1", "uuid2"]}
```

### 列表查询时的归档过滤
```python
GET /memories?is_archived=true    # 仅查看已归档
GET /memories?is_archived=false   # 仅查看未归档
GET /memories                     # 默认：仅未归档 (None → false)
```

---

## Markdown 导入

### 功能概述
- 支持上传 `.md` 文件或直接输入 Markdown 内容
- 可选择按标题自动分割为多条记忆
- 导入的记忆自动标记为 `is_archived=true`
- 自动提取实体、主题、计算重要性

### API 端点
```python
POST /memories/import-markdown
body: {
  "content": "# 标题\n\n内容...",
  "source_name": "文档名称",
  "auto_split": true
}

response: {
  "imported_count": 5,
  "session_id": "uuid"
}
```

### 分割规则 (`_split_markdown_by_headings`)
- 按 `#`、`##`、`###` 等标题分割
- 每个段落作为一条独立记忆
- `user_query` 存储标题，`ai_response` 存储内容
- 创建专门的会话用于导入的文档

---

## 知识图谱

### 数据来源与构建逻辑 (`service.build_knowledge_graph`)

```
PG: memories 表
  WHERE user_id = ? AND importance_score >= min_importance
  ORDER BY importance_score DESC
  LIMIT limit
        │
        ▼
对每条记忆的 entities + topics：
  ├─ 节点计数: node_counts[name] += 1
  ├─ 节点类型: node_types[name] = "entity" | "topic"
  └─ 共现边计数: 同一记忆内任意两个 tag 之间 +1
        │
        ▼
  nodes = top 100 节点（按出现频率降序）
  edges = top 300 共现边（两端节点都在 nodes 内）
```

**关键细节：**
- 边的语义是**共现关系**（同一条记忆内），不是层级关系
- 已归档记忆同样参与图谱构建（`get_entities_topics_for_graph` 不过滤 `is_archived`）
- 节点 `weight` = 该 tag 出现的记忆数量；边 `weight` = 两 tag 共现的记忆数量

### API 端点
```
GET /memories/graph?limit=200&min_importance=0.3
```

响应结构：
```python
{
  "nodes": [GraphNode(id=name, type="entity"|"topic", label=name, weight=count)],
  "edges": [GraphEdge(source=tag1, target=tag2, weight=count)]
}
```

### 更新时机
图谱**无缓存、无增量更新**——每次调用 `GET /memories/graph` 都实时重新查询 PG 构建。因此：
- 新增/删除/更新记忆后，下次访问图谱页面自动反映最新状态
- 性能瓶颈在 PG 查询（受 `limit` 参数控制上界）

### 交互功能（前端 KnowledgeGraph 组件）
- 点击节点 → 切换到记忆列表 Tab，按该 tag 关键词过滤
- 支持 `min_importance` 滑块实时调整节点密度

---

## 过滤层详解

### 5 层过滤规则 (retrieval/filters.py)

| 层级 | 规则 | 阈值 |
|------|------|-----|
| 1. 相似度阈值 | 过滤 rerank 分低于阈值的记忆 | `RERANKER_SCORE_THRESHOLD` (默认 0.6) |
| 2. 旧记忆过滤 | >1年 且 相似度 < 0.85 → 过滤 | 365天, 0.85 |
| 3. exclude_ids | 避免当前会话重复注入记忆 | 传入 set |
| 4. 内容去重 | 相似度 > 0.9 → 保留最新一条 | 0.9 |
| 5. 冲突解决 | 同一问题矛盾回答 → 保留最新 | 问题相似度 > 0.85 视为同一 |

**注意**: 归档记忆不会被专门过滤，与普通记忆按相同规则处理。

---

## 完整时序图

```
用户         前端           FastAPI         ChatService        RAGChain      Retrieval        数据层
 │            │               │               │                │            │              │
 ├─输入消息──>│               │               │                │            │              │
 │            └─POST /chat────>│               │                │            │              │
 │            │               ├─JWT认证───────>│                │            │              │
 │            │               │               ├─retrieve_step──>│            │              │
 │            │               │               │                ├─并行───────┤              │
 │            │               │               │                ├─Redis查询──>│              │
 │            │               │               │                ├─Embedding─>│              │
 │            │               │               │                │<─返回──────┤              │
 │            │               │               │                ├─Milvus搜索>│              │
 │            │               │               │                │  (含归档)  │              │
 │            │               │               │                │<─返回──────┤              │
 │            │               │               │                ├─PG回查────>│              │
 │            │               │               │                │  (is_archived)            │
 │            │               │               │                │<─返回──────┤              │
 │            │               │               │                ├─Rerank────>│              │
 │            │               │               │                │<─返回──────┤              │
 │            │               │               │                ├─过滤───────┤              │
 │            │               │               │                ├─合并排序───┤              │
 │            │               │               │<─返回记忆───────┤            │              │
 │            │               │               │  (含已归档)    │            │              │
 │            │               │               ├─build_step─────┤            │              │
 │            │               │               ├─generate_step─>│            │              │
 │            │               │<─SSE流开始────┤                │            │              │
 │<─delta帧───│               │               │                │            │              │
 │<─delta帧───│               │               │                │            │              │
 │<─delta帧───│               │               │                │            │              │
 │            │               │               ├─writeback_step>│            │              │
 │            │               │               │                ├─PG写入────>│              │
 │            │               │               │                ├─Milvus写入>│              │
 │            │               │               │                ├─Redis推送─>│              │
 │<─meta帧────│               │<─meta帧───────┤                │            │              │
 │<─done帧────│               │<─done帧───────┤                │            │              │
 │            │               │               │                │            │              │
```

---

## 核心配置项

| 配置项 | 环境变量 | 默认值 | 说明 |
|--------|---------|-------|------|
| 粗召回数量 | `RETRIEVAL_COARSE_TOP_N` | 50-100 | Milvus 召回数量 |
| 最终数量 | `RETRIEVAL_TOP_K` | 3-8 | 最终注入记忆数 |
| Rerank 阈值 | `RERANKER_SCORE_THRESHOLD` | 0.6 | 低于此值过滤 |
| 旧记忆阈值 | `RETRIEVAL_OLD_MEMORY_THRESHOLD` | 0.85 | 旧记忆需达此相似度 |
| 去重阈值 | `RETRIEVAL_DEDUP_THRESHOLD` | 0.9 | 内容相似度超过此值去重 |
| 时间衰减天数 | `RETRIEVAL_TIME_DECAY_DAYS` | 365 | 超过此天数视为旧记忆 |
| 流式默认 | `LLM_STREAM_ENABLED` | true | 默认是否流式响应 |
| 模型白名单 | `LLM_ALLOWED_MODELS` | - | 可用模型 CSV 列表 |

---

## 相关文件

### 检索与问答
- `app/modules/chat/router.py` - API 路由
- `app/modules/chat/service.py` - 业务编排
- `app/modules/chat/chain.py` - RAG 四步链
- `app/modules/retrieval/service.py` - 检索服务入口
- `app/modules/retrieval/pipeline.py` - 检索流水线
- `app/modules/retrieval/filters.py` - 过滤规则

### 记忆管理
- `app/modules/memory/router.py` - 记忆 CRUD + 导入 + 知识图谱
- `app/modules/memory/service.py` - 业务逻辑
- `app/modules/memory/repository.py` - 数据访问
- `app/modules/memory/cache.py` - Redis 缓存

### 其他
- `app/modules/export/router.py` - 导出功能
- `docs/claudeLogs/backend-modules.md` - 后端模块详解
- `docs/claudeLogs/data-models-and-flow.md` - 数据模型与流

---

## 设计原则

1. **分层清晰** - retrieval 域无路由，仅暴露 service 入口
2. **数据隔离** - 所有检索强制按 user_id 过滤
3. **性能优先** - 并行查询 + Redis 缓存 + 各阶段短路
4. **用户体验** - 支持流式响应 + 检索来源透明化
5. **可观测性** - 各阶段耗时打点、DEBUG 日志
6. **归档即标记** - 归档记忆完全开放检索，仅作 UI 区分
7. **模块化** - Markdown 导入、知识图谱等功能独立实现

---

*文档生成日期: 2026-06-10*
*最后更新: 归档记忆检索 + Markdown 导入 + 知识图谱*

