"""JSON 导出渲染器：流式产出，与 Markdown 同时保留作为机器友好格式。"""
from __future__ import annotations

import json
from typing import Iterator

from app.modules.export.schemas import ExportMeta
from app.modules.memory.schemas import KnowledgeGraphResponse, MemoryResponse


def render_json(
    memories: list[MemoryResponse],
    graph: KnowledgeGraphResponse | None,
    meta: ExportMeta,
) -> Iterator[str]:
    yield "{\n"
    yield '  "meta": '
    yield _dumps(meta.model_dump(mode="json"), indent_level=1)
    yield ",\n"

    yield '  "memories": [\n'
    last = len(memories) - 1
    for idx, mem in enumerate(memories):
        yield "    "
        yield _dumps(mem.model_dump(mode="json"), indent_level=2)
        if idx != last:
            yield ","
        yield "\n"
    yield "  ]"

    if graph is not None:
        yield ',\n  "graph": '
        yield _dumps(graph.model_dump(mode="json"), indent_level=1)

    yield "\n}\n"


def _dumps(obj, *, indent_level: int) -> str:
    return json.dumps(obj, ensure_ascii=False, indent=2).replace(
        "\n", "\n" + "  " * indent_level
    )
