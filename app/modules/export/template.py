"""自定义文本模板渲染器：按占位符模板逐条渲染记忆。

设计要点：
- 安全替换：仅识别白名单占位符 `{name}`，不走 str.format，避免用户文本中
  出现的 `{}`、属性访问、索引等触发异常或信息泄露。
- 未知占位符原样保留（方便用户排错），缺失值渲染为空串。
- 转义：`{{` / `}}` 输出字面量 `{` / `}`。
- 流式产出，header → 每条 item（separator 连接）→ footer。

支持占位符见 schemas.CustomTemplate 文档。
"""
from __future__ import annotations

import re
from typing import Iterator

from app.modules.export.schemas import CustomTemplate, ExportMeta
from app.modules.memory.schemas import MemoryResponse

# 匹配 {{  }}  或 {name}
_TOKEN_RE = re.compile(r"\{\{|\}\}|\{([a-zA-Z_][a-zA-Z0-9_]*)\}")


def render_template(
    memories: list[MemoryResponse],
    meta: ExportMeta,
    tpl: CustomTemplate,
) -> Iterator[str]:
    doc_ctx = _doc_context(meta, len(memories))

    if tpl.header:
        yield _expand(tpl.header, doc_ctx)
        yield "\n"

    last = len(memories) - 1
    for idx, mem in enumerate(memories):
        ctx = {**doc_ctx, **_memory_context(mem, idx, tpl)}
        yield _expand(tpl.item, ctx)
        if idx != last:
            yield tpl.separator

    if tpl.footer:
        yield "\n"
        yield _expand(tpl.footer, doc_ctx)
    yield "\n"


def _doc_context(meta: ExportMeta, count: int) -> dict[str, str]:
    return {
        "username": meta.username,
        "user_id": str(meta.user_id),
        "exported_at": meta.exported_at.isoformat(),
        "record_count": str(count),
        "total": str(count),
        "source": meta.source_desc,
    }


def _memory_context(mem: MemoryResponse, idx: int, tpl: CustomTemplate) -> dict[str, str]:
    sep = tpl.list_separator
    try:
        created = mem.created_at.strftime(tpl.date_format)
    except (ValueError, TypeError):
        created = mem.created_at.isoformat()
    return {
        "index": str(idx + 1),
        "memory_id": str(mem.memory_id),
        "session_id": str(mem.session_id),
        "turn_id": str(mem.turn_id),
        "turn": str(mem.turn_id),
        "query": mem.user_query or "",
        "response": mem.ai_response or "",
        "summary": mem.summary or "",
        "entities": sep.join(mem.entities or []),
        "topics": sep.join(mem.topics or []),
        "importance": f"{mem.importance_score:.2f}",
        "created_at": created,
        "created_date": mem.created_at.strftime("%Y-%m-%d"),
    }


def _expand(template: str, ctx: dict[str, str]) -> str:
    def _replace(m: re.Match) -> str:
        token = m.group(0)
        if token == "{{":
            return "{"
        if token == "}}":
            return "}"
        name = m.group(1)
        # 未知占位符原样保留，便于用户发现拼写错误
        return ctx.get(name, token)

    return _TOKEN_RE.sub(_replace, template)
