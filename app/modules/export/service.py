"""导出编排服务：取数据 → 衍生子图 → 调用 renderer。"""
from __future__ import annotations

import logging
from datetime import datetime, timezone
from typing import Iterator
from uuid import UUID

from app.modules.export import graph as graph_module
from app.modules.export import jsonbuilder, markdown, source, template
from app.modules.export.schemas import ExportMeta, ExportRequest

logger = logging.getLogger(__name__)


def export_memories(
    user_id: UUID,
    username: str,
    req: ExportRequest,
) -> tuple[Iterator[str], str, str]:
    """编排导出。

    Returns:
        (stream, media_type, suggested_filename)
    """
    memories, source_kind, source_desc = source.resolve_memories(
        user_id, req.source, req.max_records
    )

    sub_graph = graph_module.derive_subgraph(memories) if req.include_graph else None

    now = datetime.now(timezone.utc)
    meta = ExportMeta(
        exported_at=now,
        username=username or "unknown",
        user_id=user_id,
        source_kind=source_kind,
        source_desc=source_desc,
        record_count=len(memories),
        include_graph=req.include_graph,
    )

    timestamp = now.strftime("%Y%m%d-%H%M%S")
    if req.format == "markdown":
        stream = markdown.render_markdown(memories, sub_graph, meta, req.markdown_options)
        return stream, "text/markdown; charset=utf-8", f"memories-{timestamp}.md"

    if req.format == "custom":
        # 校验已在 ExportRequest 保证 custom_template 非空
        tpl = req.custom_template
        ext = _safe_ext(tpl.file_extension)
        stream = template.render_template(memories, meta, tpl)
        return stream, "text/plain; charset=utf-8", f"memories-{timestamp}.{ext}"

    stream = jsonbuilder.render_json(memories, sub_graph, meta)
    return stream, "application/json; charset=utf-8", f"memories-{timestamp}.json"


def _safe_ext(ext: str) -> str:
    """清洗用户提供的扩展名，只保留字母数字，兜底 txt。"""
    cleaned = "".join(c for c in (ext or "") if c.isalnum()).lower()
    return cleaned or "txt"
