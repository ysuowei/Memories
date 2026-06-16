"""Markdown 渲染器：流式产出 Markdown 字符串片段。

默认采用"轻量元信息"风格（更适合人阅读）：
1. 文档头（导出元信息表，可关）
2. 每条记忆：标题 + 单行行内元信息（时间·重要性·实体·主题）+ 引用块问答
3. 知识图谱（可选）：节点表 + Mermaid 图 + 边表

通过 MarkdownOptions 可切回旧版 YAML front matter（便于反向解析回灌）、
调整标题级别、开关各元信息字段、关闭引用块等。
"""
from __future__ import annotations

import re
from typing import Iterator

from app.modules.export.schemas import ExportMeta, MarkdownOptions
from app.modules.memory.schemas import KnowledgeGraphResponse, MemoryResponse


def render_markdown(
    memories: list[MemoryResponse],
    graph: KnowledgeGraphResponse | None,
    meta: ExportMeta,
    options: MarkdownOptions | None = None,
) -> Iterator[str]:
    opts = options or MarkdownOptions()
    if opts.include_doc_header:
        yield from _render_header(meta)
    yield from _render_memories(memories, opts)
    if graph is not None:
        yield from _render_graph(graph)


def _render_header(meta: ExportMeta) -> Iterator[str]:
    yield f"# 记忆导出 - {meta.username}\n\n"
    yield "> 文档由 Agent Memory System 自动生成，可被反向解析回灌。\n\n"
    yield "| 字段 | 值 |\n|---|---|\n"
    yield f"| Schema | `{meta.schema_version}` |\n"
    yield f"| 导出时间 | {meta.exported_at.isoformat()} |\n"
    yield f"| 用户 | {meta.username} ({meta.user_id}) |\n"
    yield f"| 来源 | {meta.source_kind} |\n"
    yield f"| 范围 | {_md_escape_inline(meta.source_desc)} |\n"
    yield f"| 条数 | {meta.record_count} |\n"
    yield f"| 含图谱 | {'是' if meta.include_graph else '否'} |\n\n"


def _render_memories(memories: list[MemoryResponse], opts: MarkdownOptions) -> Iterator[str]:
    hashes = "#" * opts.heading_level
    yield "---\n\n## 记忆条目\n\n"
    if not memories:
        yield "_（无）_\n\n"
        return

    for idx, mem in enumerate(memories, 1):
        title = _truncate(mem.user_query, 60)
        yield f"{hashes} {idx}. {_md_escape_inline(title)}\n\n"
        if opts.use_yaml_frontmatter:
            yield from _render_yaml_meta(mem)
        else:
            yield from _render_inline_meta(mem, opts)
        yield from _render_qa(mem, opts)
        yield "\n---\n\n"


def _render_yaml_meta(mem: MemoryResponse) -> Iterator[str]:
    """旧版 YAML front matter（可被 import-markdown 反向解析回灌）。"""
    yield "```yaml\n"
    yield f"memory_id: {mem.memory_id}\n"
    yield f"session_id: {mem.session_id}\n"
    yield f"turn_id: {mem.turn_id}\n"
    yield f"created_at: {mem.created_at.isoformat()}\n"
    yield f"importance_score: {mem.importance_score}\n"
    yield f"entities: {_yaml_list(mem.entities)}\n"
    yield f"topics: {_yaml_list(mem.topics)}\n"
    if mem.summary:
        yield f"summary: {_yaml_scalar(mem.summary)}\n"
    yield "```\n\n"


def _render_inline_meta(mem: MemoryResponse, opts: MarkdownOptions) -> Iterator[str]:
    """轻量单行元信息：`🕐 时间 · ⭐ 重要性 · 🏷 实体` 形式。"""
    parts: list[str] = []
    if opts.show_created_at:
        parts.append(f"🕐 {mem.created_at.strftime('%Y-%m-%d %H:%M')}")
    if opts.show_importance:
        parts.append(f"⭐ {mem.importance_score:.2f}")
    if opts.show_entities and mem.entities:
        parts.append("🏷 " + _md_escape_inline("、".join(mem.entities)))
    if opts.show_topics and mem.topics:
        parts.append("📂 " + _md_escape_inline("、".join(mem.topics)))
    if parts:
        yield "<sub>" + "  ·  ".join(parts) + "</sub>\n\n"
    if opts.show_summary and mem.summary:
        yield f"> **摘要：** {_md_escape_inline(mem.summary)}\n\n"


def _render_qa(mem: MemoryResponse, opts: MarkdownOptions) -> Iterator[str]:
    if opts.quote_qa:
        yield "**问：**\n\n"
        yield from _quote_block(mem.user_query)
        yield "\n**答：**\n\n"
        yield from _quote_block(mem.ai_response)
    else:
        yield "**问：**\n\n"
        yield from _safe_block(mem.user_query)
        yield "\n**答：**\n\n"
        yield from _safe_block(mem.ai_response)


def _render_graph(graph: KnowledgeGraphResponse) -> Iterator[str]:
    yield "## 知识图谱\n\n"
    if not graph.nodes:
        yield "_（无）_\n\n"
        return

    yield "### 节点统计\n\n"
    yield "| 标签 | 类型 | 出现次数 |\n|---|---|---|\n"
    for node in graph.nodes:
        yield f"| {_md_escape_inline(node.label)} | {node.type} | {node.weight} |\n"
    yield "\n"

    yield "### Mermaid 视图\n\n"
    yield "```mermaid\n"
    yield "graph TD\n"
    id_map: dict[str, str] = {}
    for i, node in enumerate(graph.nodes):
        nid = f"n{i}"
        id_map[node.id] = nid
        label = _mermaid_label(node.label)
        shape = "((%s))" if node.type == "topic" else "[%s]"
        yield f"  {nid}{shape % label}\n"
    for edge in graph.edges:
        a = id_map.get(edge.source)
        b = id_map.get(edge.target)
        if not a or not b:
            continue
        yield f"  {a} --- {b}\n"
    yield "```\n\n"

    yield "### 边列表\n\n"
    yield "| 起点 | 终点 | 权重 |\n|---|---|---|\n"
    for edge in graph.edges:
        yield f"| {_md_escape_inline(edge.source)} | {_md_escape_inline(edge.target)} | {edge.weight} |\n"
    yield "\n"


# ── 工具函数 ──────────────────────────────────────────────


def _truncate(text: str, n: int) -> str:
    text = (text or "").strip().replace("\n", " ")
    return text if len(text) <= n else text[:n] + "…"


def _md_escape_inline(text: str) -> str:
    """转义会破坏行内 Markdown 表格 / 标题的字符。"""
    if text is None:
        return ""
    return (
        text.replace("\\", "\\\\")
        .replace("|", "\\|")
        .replace("\r", "")
        .replace("\n", " ")
    )


def _yaml_scalar(text: str) -> str:
    """安全的 YAML 单行字符串（含特殊字符强制双引号）。"""
    if text is None:
        return '""'
    one_line = text.replace("\r", " ").replace("\n", " ").strip()
    escaped = one_line.replace("\\", "\\\\").replace('"', '\\"')
    return f'"{escaped}"'


def _yaml_list(items: list[str] | None) -> str:
    if not items:
        return "[]"
    return "[" + ", ".join(_yaml_scalar(i) for i in items) + "]"


_FENCE_RE = re.compile(r"`{3,}")


def _safe_block(text: str) -> Iterator[str]:
    """直接输出富文本，但若内部含 ``` 围栏则用 4 反引号外包以保险。"""
    if not text:
        yield "_（空）_\n"
        return
    longest = 0
    for match in _FENCE_RE.finditer(text):
        longest = max(longest, len(match.group()))
    fence = "`" * max(3, longest + 1)
    if longest >= 3:
        yield f"{fence}\n{text}\n{fence}\n"
    else:
        yield text.rstrip() + "\n"


def _quote_block(text: str) -> Iterator[str]:
    """把多行文本转成 Markdown 引用块（每行前加 `> `）。

    若文本含 ``` 代码围栏，则退化为 _safe_block 以免破坏代码块语义。
    """
    if not text:
        yield "> _（空）_\n"
        return
    if _FENCE_RE.search(text):
        yield from _safe_block(text)
        return
    for line in text.rstrip().split("\n"):
        stripped = line.rstrip()
        yield (f"> {stripped}\n" if stripped else ">\n")


def _mermaid_label(label: str) -> str:
    """Mermaid 节点标签：去除会破坏语法的字符。"""
    if label is None:
        return ""
    return (
        label.replace('"', "'")
        .replace("`", "'")
        .replace("|", "/")
        .replace("\n", " ")
        .replace("\r", " ")
        .replace("[", "(")
        .replace("]", ")")
    )
