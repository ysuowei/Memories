# 📊 知识图谱架构完整梳理

## 📋 目录
1. [整体架构](#整体架构)
2. [信息提取](#信息提取)
3. [数据存储](#数据存储)
4. [图谱构建](#图谱构建)
5. [前端可视化](#前端可视化)
6. [力导向布局算法](#力导向布局算法)
7. [交互功能](#交互功能)
8. [相关文件](#相关文件)

---

## 整体架构

```
┌─────────────────────────────────────────────────────────────────────────────┐
│                    对话输入层 (用户 + AI)                                      │
└─────────────────────────────────────┬───────────────────────────────────────┘
                                      │
┌─────────────────────────────────────▼───────────────────────────────────────┐
│                   信息提取层 (extraction.py)                                │
│  ┌───────────────────────────────────────────────────────────────────────┐ │
│  │  LLM 提取:                                                              │ │
│  │    • entities: 人名, 地名, 组织名, 产品名, 技术术语                    │ │
│  │    • topics: 对话主题标签                                              │ │
│  │    • summary: 对话摘要                                                 │ │
│  └───────────────────────────────────────────────────────────────────────┘ │
└─────────────────────────────────────┬───────────────────────────────────────┘
                                      │
┌─────────────────────────────────────▼───────────────────────────────────────┐
│                   数据存储层 (models.py)                                    │
│  ┌───────────────────────────────────────────────────────────────────────┐ │
│  │  memories 表:                                                          │ │
│  │    • id, user_id, session_id, turn_id                                │ │
│  │    • user_query, ai_response, summary                                  │ │
│  │    • entities[] (ARRAY), topics[] (ARRAY)                             │ │
│  │    • importance_score, is_archived, is_pinned, created_at             │ │
│  └───────────────────────────────────────────────────────────────────────┘ │
└─────────────────────────────────────┬───────────────────────────────────────┘
                                      │
┌─────────────────────────────────────▼───────────────────────────────────────┐
│                  图谱构建层 (service.py + graph.py)                        │
│  ┌───────────────────────────────────────────────────────────────────────┐ │
│  │  统计共现关系:                                                        │ │
│  │  for 记忆 in 所有记忆:                                                │ │
│  │    for 实体 in 记忆.entities: 节点计数[实体] += 1                      │ │
│  │    for 主题 in 记忆.topics: 节点计数[主题] += 1                        │ │
│  │    for i, a in 所有标签:                                              │ │
│  │      for j, b in 所有标签[i+1:]:                                      │ │
│  │        边计数[(a,b)] += 1 (如果 a != b)                                │ │
│  │                                                                         │ │
│  │  输出格式:                                                             │ │
│  │  • nodes: [{id, type, label, weight}]                                  │ │
│  │  • edges: [{source, target, weight}]                                   │ │
│  └───────────────────────────────────────────────────────────────────────┘ │
└─────────────────────────────────────┬───────────────────────────────────────┘
                                      │
┌─────────────────────────────────────▼───────────────────────────────────────┐
│                  可视化层 (KnowledgeGraph.tsx)                             │
│  ┌───────────────────────────────────────────────────────────────────────┐ │
│  │  力导向布局物理引擎:                                                  │ │
│  │  • 节点间斥力: REPULSION / distance²                                  │ │
│  │  • 边的引力: ATTRACTION * distance * weight                           │ │
│  │  • 中心引力: 防止整体偏移                                             │ │
│  │  • 冷却: COOLING，逐渐收敛                                           │ │
│  │                                                                         │ │
│  │  交互功能:                                                             │ │
│  │  • 搜索过滤、节点拖拽、缩放控制                                       │ │
│  │  • 点击节点查看相关记忆抽屉                                         │ │
│  └───────────────────────────────────────────────────────────────────────┘ │
└─────────────────────────────────────────────────────────────────────────────┘
```

---

## 信息提取

### LLM 提取 (app/modules/memory/extraction.py)

```python
def extract(user_query: str, ai_response: str) -> tuple[list[str], list[str], str | None]:
    """
    使用提示词模板调用 LLM 提取:
    - entities: 命名实体列表 (最多 10 个)
    - topics: 主题标签列表 (最多 5 个)
    - summary: 对话摘要 (不超过 100 字)
    """
    prompt = f"""从以下对话中提取结构化信息，返回严格的 JSON 格式：

用户: {user_query[:500]}
AI: {ai_response[:1000]}

要求：
1. entities: 提取命名实体（人名、地名、组织名、产品名、技术术语），最多 10 个
2. topics: 提取对话主题标签（如"编程"、"健康"、"旅行"），最多 5 个
3. summary: 一句话概括这段对话的核心内容（不超过 50 字）

返回格式：
{{"entities": [...], "topics": [...], "summary": "..."}}"""
```

**提取规则:**
- entities: 命名实体识别（人名、地名、组织名、产品名、技术术语）
- topics: 主题分类标签
- summary: 简洁摘要
- 失败时返回 `([], [], None)` 不阻塞主流程

---

## 数据存储

### memories 表结构

| 字段 | 类型 | 说明 |
|------|------|------|
| id | UUID | 记忆唯一标识 |
| user_id | UUID | 用户 ID（数据隔离） |
| session_id | UUID | 会话 ID |
| turn_id | Integer | 轮次编号 |
| user_query | Text | 用户原始查询 |
| ai_response | Text | AI 原始回答 |
| summary | Text | 对话摘要 |
| entities | ARRAY(Text) | 命名实体列表 |
| topics | ARRAY(Text) | 主题标签列表 |
| importance_score | Float | 重要性评分 [0-1] |
| is_archived | Boolean | 是否已归档 |
| is_pinned | Boolean | 是否人工标记重要 |
| created_at | DateTime | 创建时间 |

---

## 图谱构建

### API 端点: `GET /memories/graph`

**查询参数:**
- `limit`: 最大节点数 (默认 200)
- `min_importance`: 最低记忆重要性 (默认 0.3)

### 构建算法

```python
def build_knowledge_graph(user_id: UUID, limit: int = 200, min_importance: float = 0.3):
    # 1. 从数据库获取符合条件的记忆
    memories = repository.get_entities_topics_for_graph(
        user_id, limit=limit, min_importance=min_importance
    )

    # 2. 统计节点权重
    node_counts: Counter[str] = Counter()
    node_types: dict[str, str] = {}

    for mem in memories:
        for entity in mem.entities:
            node_counts[entity] += 1
            node_types[entity] = "entity"
        for topic in mem.topics:
            node_counts[topic] += 1
            if topic not in node_types:
                node_types[topic] = "topic"

    # 3. 统计边权重（同一记忆内的共现）
    edge_counts: Counter[tuple[str, str]] = Counter()

    for mem in memories:
        all_tags = list(mem.entities) + list(mem.topics)
        for i in range(len(all_tags)):
            for j in range(i + 1, len(all_tags)):
                a, b = all_tags[i], all_tags[j]
                if a == b:
                    continue
                pair = tuple(sorted([a, b]))
                edge_counts[pair] += 1

    # 4. 构建输出格式
    nodes = [
        GraphNode(id=name, type=node_types[name], label=name, weight=count)
        for name, count in node_counts.most_common(limit)
    ]
    node_ids = {n.id for n in nodes}
    edges = [
        GraphEdge(source=pair[0], target=pair[1], weight=count)
        for pair, count in edge_counts.most_common(500)
        if pair[0] in node_ids and pair[1] in node_ids
    ]

    return KnowledgeGraphResponse(nodes=nodes, edges=edges)
```

### 输出格式

```typescript
interface GraphNode {
  id: string;
  type: "entity" | "topic";
  label: string;
  weight: number;
}

interface GraphEdge {
  source: string;
  target: string;
  weight: number;
}

interface KnowledgeGraphResponse {
  nodes: GraphNode[];
  edges: GraphEdge[];
}
```

---

## 前端可视化

### 组件: `KnowledgeGraph.tsx`

**功能特性:**
1. **力导向布局** - 物理引擎模拟节点运动
2. **节点拖拽** - 可拖动节点调整位置
3. **缩放控制** - 支持 0.5x - 2x 缩放查看
4. **搜索高亮** - 实时搜索节点，高亮匹配项
5. **详情抽屉** - 点击节点查看相关对话记忆

### 控制面板

| 控件 | 说明 |
|------|------|
| 最低重要性 Slider | 过滤记忆的最低 importance_score |
| 节点上限 Input | 最多显示多少个节点 |
| 搜索 Input | 实时搜索并高亮节点 |
| 图例 | 蓝色=实体, 绿色=主题 |
| 导出按钮 | 导出图谱相关数据 |

---

## 力导向布局算法

### 物理引擎

```typescript
// 常量配置
const COOLING = 0.95;           // 冷却系数
const REPULSION = 8000;         // 节点间斥力
const ATTRACTION = 0.01;       // 边的引力
const DAMPING = 0.9;            // 速度衰减
const CENTER_STRENGTH = 0.005;  // 中心引力

// 每帧 tick
function tick() {
  // 1. 节点间斥力
  for (let i = 0; i < nodes.length; i++) {
    for (let j = i + 1; j < nodes.length; j++) {
      const dx = nodes[i].x - nodes[j].x;
      const dy = nodes[i].y - nodes[j].y;
      const distSq = dx * dx + dy * dy || 1;
      const dist = Math.sqrt(distSq);
      const force = REPULSION / distSq;

      nodes[i].vx += (dx / dist) * force * alpha;
      nodes[i].vy += (dy / dist) * force * alpha;
      nodes[j].vx -= (dx / dist) * force * alpha;
      nodes[j].vy -= (dy / dist) * force * alpha;
    }
  }

  // 2. 边的引力
  for (const edge of edges) {
    const s = findNode(edge.source);
    const t = findNode(edge.target);
    const dx = s.x - t.x;
    const dy = s.y - t.y;
    const dist = Math.sqrt(dx * dx + dy * dy) || 1;
    const force = ATTRACTION * dist * edge.weight;

    s.vx -= (dx / dist) * force * alpha;
    s.vy -= (dy / dist) * force * alpha;
    t.vx += (dx / dist) * force * alpha;
    t.vy += (dy / dist) * force * alpha;
  }

  // 3. 中心引力（防止整体偏移）
  for (const node of nodes) {
    node.vx += (centerX - node.x) * CENTER_STRENGTH * alpha;
    node.vy += (centerY - node.y) * CENTER_STRENGTH * alpha;
  }

  // 4. 更新位置 + 阻尼
  for (const node of nodes) {
    node.vx *= DAMPING;
    node.vy *= DAMPING;
    node.x += node.vx * alpha;
    node.y += node.vy * alpha;

    // 边界约束
    node.x = Math.max(padding, Math.min(width - padding, node.x));
    node.y = Math.max(padding, Math.min(height - padding, node.y));
  }

  // 5. 冷却
  alpha *= COOLING;
}
```

### 节点渲染

| 视觉元素 | 说明 |
|---------|------|
| 圆半径 | 8 + (weight / maxWeight) * 20 |
| 颜色 | 实体=#1677ff, 主题=#52c41a |
| 透明度 | 搜索时非匹配项=0.3 |
| 选中光晕 | 选中时显示额外外圈 |
| 标签 | 缩放>0.6时显示，最长8字 |

---

## 交互功能

### 1. 节点搜索

```typescript
// 实时过滤并高亮匹配节点
const filteredNodes = simNodes.filter(n =>
  !searchText || n.label.toLowerCase().includes(searchText.toLowerCase())
);
const highlightedIds = new Set(filteredNodes.map(n => n.id));
```

### 2. 节点拖拽

```typescript
function handleMouseDown(e: React.MouseEvent, node: SimNode) {
  setDragging(node.id);
  // 记录拖拽偏移
  setDragOffset({
    x: e.clientX - rect.left - node.x * scale - offset.x,
    y: e.clientY - rect.top - node.y * scale - offset.y,
  });
}

function handleMouseMove(e: React.MouseEvent) {
  if (!dragging) return;
  // 更新拖拽节点位置，速度置 0
  setSimNodes(prev => prev.map(n => {
    if (n.id === dragging) {
      return {
        ...n,
        x: (e.clientX - rect.left - offset.x - dragOffset.x) / scale,
        y: (e.clientY - rect.top - offset.y - dragOffset.y) / scale,
        vx: 0,
        vy: 0,
      };
    }
    return n;
  }));
}
```

### 3. 缩放控制

```typescript
// 右下角浮动控件
<div style={{ position: 'absolute', bottom: 16, right: 16 }}>
  <ZoomInOutlined onClick={() => setScale(s => Math.min(2, s + 0.2))} />
  <ZoomOutOutlined onClick={() => setScale(s => Math.max(0.5, s - 0.2))} />
  <ReloadOutlined onClick={() => { setScale(1); setOffset({ x: 0, y: 0 }); }} />
</div>
```

### 4. 详情抽屉

```typescript
function handleNodeClick(node: SimNode) {
  setSelectedNode(node);
  setDrawerVisible(true);

  // 查询包含该节点的相关记忆
  const filters: MemoryFilters = { is_archived: false, limit: 50 };
  const result = await listMemories(filters);
  const related = result.items.filter((m: Memory) =>
    m.entities.includes(node.label) || m.topics.includes(node.label)
  );
  setRelatedMemories(related);
}
```

---

## 相关文件

| 文件 | 说明 |
|------|------|
| `app/modules/memory/extraction.py` | 信息提取模块 |
| `app/modules/memory/models.py` | 数据库模型 |
| `app/modules/memory/service.py` | 图谱构建服务 |
| `app/modules/memory/router.py` | API 路由 |
| `app/modules/export/graph.py` | 图谱导出 |
| `admin-web/src/pages/Memories/KnowledgeGraph.tsx` | 前端可视化 |
| `admin-web/src/types/api.ts` | TypeScript 类型定义 |
| `docs/claudeLogs/retrieval-qa-flow.md` | 检索问答流程 |

---

## 设计原则

1. **实体优先** - 同名标签既被识别为实体又被识别为主题时，保留实体类型
2. **共现关系** - 同一记忆内同时出现的标签建立边连接
3. **权重反映频率** - 节点/边的 weight = 出现次数
4. **力导向自然聚类** - 物理引擎让相关节点自然靠近
5. **交互优先** - 支持拖拽、搜索、缩放、详情查看

---

## 增强功能总结 (2026-06-10 更新)

✅ **力导向布局** - 物理引擎模拟节点运动，自然形成聚类  
✅ **节点拖拽** - 可拖动节点调整位置  
✅ **缩放控制** - 支持 0.5x - 2x 缩放查看  
✅ **搜索高亮** - 实时搜索节点，高亮匹配项  
✅ **详情抽屉** - 点击节点查看相关对话记忆  
✅ **节点分类** - 蓝色=实体, 绿色=主题

---

*文档生成日期: 2026-06-10*
