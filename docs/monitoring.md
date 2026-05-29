# 监控告警配置指南（任务 4.3.3）

## 架构

```
FastAPI (/metrics) → Prometheus → Grafana
                   ↓
              Alertmanager
```

## 快速启动

### 1. 添加 Prometheus + Grafana 到 docker-compose

在 `docker-compose.yml` 中添加：

```yaml
  prometheus:
    image: prom/prometheus:v2.45.0
    container_name: agents-prometheus
    restart: unless-stopped
    networks:
      - agent-network
    volumes:
      - ./config/prometheus.yml:/etc/prometheus/prometheus.yml:ro
      - prometheus_data:/prometheus
    ports:
      - "9090:9090"
    command:
      - '--config.file=/etc/prometheus/prometheus.yml'
      - '--storage.tsdb.path=/prometheus'
      - '--web.console.libraries=/usr/share/prometheus/console_libraries'
      - '--web.console.templates=/usr/share/prometheus/consoles'

  grafana:
    image: grafana/grafana:10.0.0
    container_name: agents-grafana
    restart: unless-stopped
    networks:
      - agent-network
    environment:
      - GF_SECURITY_ADMIN_PASSWORD=admin
      - GF_USERS_ALLOW_SIGN_UP=false
    volumes:
      - grafana_data:/var/lib/grafana
    ports:
      - "3001:3000"
    depends_on:
      - prometheus

volumes:
  prometheus_data:
    name: agent-prometheus-data
  grafana_data:
    name: agent-grafana-data
```

### 2. 在 FastAPI 中注册 /metrics 端点

在 `app/main.py` 中添加：

```python
from app.shared.metrics import metrics_handler

@app.get("/metrics", include_in_schema=False)
def metrics():
    return metrics_handler()
```

### 3. 启动服务

```bash
docker-compose up -d prometheus grafana
```

访问：
- Prometheus: http://localhost:9090
- Grafana: http://localhost:3001 (admin/admin)

## 核心指标

### 应用指标

| 指标 | 类型 | 说明 |
|---|---|---|
| `http_requests_total` | Counter | HTTP 请求总数（按 method/endpoint/status） |
| `http_request_duration_seconds` | Histogram | HTTP 请求延迟 |
| `embedding_cache_hits_total` | Counter | 嵌入缓存命中数（按 type: lru/redis） |
| `embedding_cache_misses_total` | Counter | 嵌入缓存未命中数 |
| `retrieval_stage_duration_seconds` | Histogram | 检索各阶段耗时（embed/milvus/rerank/filter） |
| `active_sessions` | Gauge | 活跃会话数 |
| `total_memories` | Gauge | 记忆总数 |

### 系统指标（通过 Exporter）

- **PostgreSQL**: 连接数、慢查询、表大小
- **Redis**: 内存使用、命中率、连接数
- **Milvus**: 向量数、索引状态

## Grafana 仪表盘

### 创建数据源

1. 登录 Grafana (http://localhost:3001)
2. Configuration → Data Sources → Add data source
3. 选择 Prometheus
4. URL: `http://prometheus:9090`
5. Save & Test

### 导入仪表盘模板

创建 `config/grafana-dashboard.json`（示例面板）：

```json
{
  "dashboard": {
    "title": "AI Agent Memory System",
    "panels": [
      {
        "title": "Request Rate",
        "targets": [
          {
            "expr": "rate(http_requests_total[5m])"
          }
        ]
      },
      {
        "title": "P95 Latency",
        "targets": [
          {
            "expr": "histogram_quantile(0.95, rate(http_request_duration_seconds_bucket[5m]))"
          }
        ]
      },
      {
        "title": "Cache Hit Rate",
        "targets": [
          {
            "expr": "rate(embedding_cache_hits_total[5m]) / (rate(embedding_cache_hits_total[5m]) + rate(embedding_cache_misses_total[5m]))"
          }
        ]
      }
    ]
  }
}
```

## 告警规则

在 `config/prometheus.yml` 中添加：

```yaml
rule_files:
  - 'alerts.yml'
```

创建 `config/alerts.yml`：

```yaml
groups:
  - name: agent_memory_alerts
    interval: 30s
    rules:
      # 高错误率
      - alert: HighErrorRate
        expr: rate(http_requests_total{status=~"5.."}[5m]) > 0.05
        for: 5m
        labels:
          severity: critical
        annotations:
          summary: "High error rate detected"
          description: "Error rate is {{ $value }} req/s"

      # 高延迟
      - alert: HighLatency
        expr: histogram_quantile(0.95, rate(http_request_duration_seconds_bucket[5m])) > 5
        for: 5m
        labels:
          severity: warning
        annotations:
          summary: "High P95 latency"
          description: "P95 latency is {{ $value }}s"

      # 缓存命中率低
      - alert: LowCacheHitRate
        expr: |
          rate(embedding_cache_hits_total[5m]) 
          / (rate(embedding_cache_hits_total[5m]) + rate(embedding_cache_misses_total[5m])) 
          < 0.3
        for: 10m
        labels:
          severity: warning
        annotations:
          summary: "Low embedding cache hit rate"
          description: "Hit rate is {{ $value | humanizePercentage }}"

      # 内存使用过高
      - alert: HighMemoryUsage
        expr: container_memory_usage_bytes{name="agents-app"} / container_spec_memory_limit_bytes{name="agents-app"} > 0.9
        for: 5m
        labels:
          severity: critical
        annotations:
          summary: "High memory usage"
          description: "Memory usage is {{ $value | humanizePercentage }}"
```

## 常用 PromQL 查询

### 请求速率（QPS）

```promql
rate(http_requests_total[5m])
```

### P50/P95/P99 延迟

```promql
histogram_quantile(0.50, rate(http_request_duration_seconds_bucket[5m]))
histogram_quantile(0.95, rate(http_request_duration_seconds_bucket[5m]))
histogram_quantile(0.99, rate(http_request_duration_seconds_bucket[5m]))
```

### 错误率

```promql
rate(http_requests_total{status=~"5.."}[5m]) / rate(http_requests_total[5m])
```

### 缓存命中率

```promql
rate(embedding_cache_hits_total[5m]) 
/ (rate(embedding_cache_hits_total[5m]) + rate(embedding_cache_misses_total[5m]))
```

### 检索各阶段耗时

```promql
rate(retrieval_stage_duration_seconds_sum[5m]) 
/ rate(retrieval_stage_duration_seconds_count[5m])
```

## 集成到代码

### 中间件（自动记录请求指标）

在 `app/shared/middleware.py` 中：

```python
import time
from fastapi import Request
from app.shared.metrics import http_requests_total, http_request_duration_seconds

async def metrics_middleware(request: Request, call_next):
    start = time.time()
    response = await call_next(request)
    duration = time.time() - start
    
    http_requests_total.labels(
        method=request.method,
        endpoint=request.url.path,
        status=response.status_code,
    ).inc()
    
    http_request_duration_seconds.labels(
        method=request.method,
        endpoint=request.url.path,
    ).observe(duration)
    
    return response
```

在 `app/main.py` 中注册：

```python
from app.shared.middleware import metrics_middleware
app.middleware("http")(metrics_middleware)
```

### 嵌入缓存指标

在 `app/shared/embeddings.py` 中：

```python
from app.shared.metrics import embedding_cache_hits, embedding_cache_misses

def _cache_lookup(text: str) -> list[float] | None:
    key = _cache_key(text)
    vec = _lru_get(key)
    if vec is not None:
        embedding_cache_hits.labels(type="lru").inc()
        return vec
    vec = _redis_get(key)
    if vec is not None:
        embedding_cache_hits.labels(type="redis").inc()
        _lru_put(key, vec)
        return vec
    embedding_cache_misses.inc()
    return None
```

### 检索阶段耗时

在 `app/modules/retrieval/pipeline.py` 中：

```python
from app.shared.metrics import retrieval_stage_duration_seconds

def run(req: RetrieveQuery, *, exclude_ids: set[UUID] | None = None):
    # 嵌入阶段
    t0 = time.monotonic()
    query_vector = embeddings.embed(req.query)
    retrieval_stage_duration_seconds.labels(stage="embed").observe(time.monotonic() - t0)
    
    # Milvus 检索
    t0 = time.monotonic()
    pairs = memory_repo.search_vectors(...)
    retrieval_stage_duration_seconds.labels(stage="milvus").observe(time.monotonic() - t0)
    
    # 精排
    t0 = time.monotonic()
    reranked = reranker.rerank(...)
    retrieval_stage_duration_seconds.labels(stage="rerank").observe(time.monotonic() - t0)
```

## 故障排查

### Prometheus 无法采集指标

1. 检查 `/metrics` 端点：`curl http://localhost:8000/metrics`
2. 检查 Prometheus targets：http://localhost:9090/targets
3. 检查网络连通性：`docker exec agents-prometheus ping app`

### Grafana 无数据

1. 检查数据源配置：URL 是否正确
2. 检查时间范围：是否在有数据的时间段
3. 检查 PromQL 语法：在 Prometheus UI 中验证

### 告警不触发

1. 检查告警规则：http://localhost:9090/alerts
2. 检查 Alertmanager 配置（如已启用）
3. 检查告警条件：是否真的满足阈值

## 生产建议

1. **持久化存储**：Prometheus 数据默认保留 15 天，生产环境建议配置远程存储（如 Thanos / VictoriaMetrics）
2. **告警通知**：配置 Alertmanager 发送邮件 / Slack / 钉钉通知
3. **访问控制**：Grafana 启用 LDAP / OAuth 认证
4. **备份**：定期备份 Grafana 仪表盘配置
