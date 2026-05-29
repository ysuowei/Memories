"""Prometheus 指标暴露（任务 4.3.3）。

在 /metrics 端点暴露应用指标，供 Prometheus 采集。
"""
from __future__ import annotations

from prometheus_client import Counter, Histogram, Gauge, generate_latest, CONTENT_TYPE_LATEST
from fastapi import Response

# ── 业务指标 ────────────────────────────────────────────────
# 请求计数
http_requests_total = Counter(
    "http_requests_total",
    "Total HTTP requests",
    ["method", "endpoint", "status"],
)

# 请求延迟
http_request_duration_seconds = Histogram(
    "http_request_duration_seconds",
    "HTTP request latency",
    ["method", "endpoint"],
    buckets=(0.01, 0.05, 0.1, 0.5, 1.0, 2.0, 5.0, 10.0),
)

# 嵌入缓存命中率
embedding_cache_hits = Counter("embedding_cache_hits_total", "Embedding cache hits", ["type"])
embedding_cache_misses = Counter("embedding_cache_misses_total", "Embedding cache misses")

# 检索耗时分解
retrieval_stage_duration_seconds = Histogram(
    "retrieval_stage_duration_seconds",
    "Retrieval pipeline stage latency",
    ["stage"],
    buckets=(0.01, 0.05, 0.1, 0.2, 0.5, 1.0, 2.0),
)

# 活跃会话数
active_sessions = Gauge("active_sessions", "Number of active sessions")

# 记忆总数
total_memories = Gauge("total_memories", "Total number of memories")


def metrics_handler() -> Response:
    """返回 Prometheus 格式的指标。"""
    return Response(content=generate_latest(), media_type=CONTENT_TYPE_LATEST)
