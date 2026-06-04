"""从 memories 集合反推子图（节点 + 边）。

与 memory.service.build_knowledge_graph 同 schema，便于前端 / 文档复用渲染。
"""
from __future__ import annotations

from collections import Counter
from typing import Iterable

from app.modules.memory.schemas import GraphEdge, GraphNode, KnowledgeGraphResponse, MemoryResponse


def derive_subgraph(memories: Iterable[MemoryResponse]) -> KnowledgeGraphResponse:
    node_counts: Counter[str] = Counter()
    edge_counts: Counter[tuple[str, str]] = Counter()
    node_types: dict[str, str] = {}

    for mem in memories:
        entities = list(mem.entities or [])
        topics = list(mem.topics or [])

        for e in entities:
            node_counts[e] += 1
            node_types[e] = "entity"
        for t in topics:
            node_counts[t] += 1
            # 实体优先：若同名既被识别为实体又被识别为主题，保留实体类型
            node_types.setdefault(t, "topic")

        all_tags = [*entities, *topics]
        for i in range(len(all_tags)):
            for j in range(i + 1, len(all_tags)):
                a, b = all_tags[i], all_tags[j]
                if a == b:
                    continue
                pair = tuple(sorted([a, b]))
                edge_counts[pair] += 1

    nodes = [
        GraphNode(id=name, type=node_types[name], label=name, weight=count)
        for name, count in node_counts.most_common(200)
    ]
    node_ids = {n.id for n in nodes}
    edges = [
        GraphEdge(source=pair[0], target=pair[1], weight=count)
        for pair, count in edge_counts.most_common(500)
        if pair[0] in node_ids and pair[1] in node_ids
    ]
    return KnowledgeGraphResponse(nodes=nodes, edges=edges)
