# 性能测试指南

## 任务 4.2.3：Locust 压测

### 前置条件

1. 安装 Locust：
```bash
pip install locust
```

2. 启动所有服务：
```bash
docker-compose up -d
```

3. 确保 `.env` 中配置了有效的 API key（嵌入 / LLM）

### 运行压测

#### 方式一：Web UI（推荐）

```bash
locust -f tests/perf/locustfile.py --host=http://localhost:8000
```

浏览器访问 `http://localhost:8089`，配置：
- **Number of users**: 10（并发用户数）
- **Spawn rate**: 2（每秒增加 2 个用户）
- 点击 **Start swarming**

#### 方式二：命令行（无 UI）

```bash
locust -f tests/perf/locustfile.py \
  --host=http://localhost:8000 \
  --users=10 \
  --spawn-rate=2 \
  --run-time=60s \
  --headless
```

### 测试场景

| 任务 | 权重 | 说明 |
|---|---|---|
| `chat_with_context` | 5 | 发起对话（触发检索 + LLM 调用） |
| `list_sessions` | 2 | 查询会话列表 |
| `list_memories` | 1 | 查询记忆列表 |

每个用户在任务间隔 1~3 秒（模拟真实思考时间）。

### 性能指标目标

| 接口 | P50 | P95 | P99 |
|---|---|---|---|
| `POST /auth/login` | < 200ms | < 300ms | < 500ms |
| `GET /sessions` | < 100ms | < 200ms | < 300ms |
| `POST /chat` | < 2000ms | < 3000ms | < 5000ms |
| `GET /memories` | < 500ms | < 800ms | < 1000ms |

> `/chat` 包含远程 API 调用（嵌入 + 重排 + LLM），延迟较高属正常。

### 优化建议

#### 若 `/chat` 延迟过高（> 5s）

1. **检查嵌入缓存命中率**：
   ```python
   from app.shared.embeddings import get_cache_stats
   print(get_cache_stats())
   ```
   命中率应 > 50%。

2. **检查 Milvus 索引**：
   ```bash
   docker logs agents-milvus-standalone | grep "index"
   ```
   确认索引类型为 `IVF_SQ8`，`nlist=2048`。

3. **检查 Redis 连接**：
   ```bash
   docker exec agents-redis-1 redis-cli ping
   ```

#### 若 `/memories` 延迟过高（> 1s）

1. **检查 PostgreSQL 索引**：
   ```sql
   \d memories
   ```
   确认 `user_id` / `session_id` / `created_at` 有索引。

2. **检查慢查询**：
   ```sql
   SELECT query, mean_exec_time, calls 
   FROM pg_stat_statements 
   ORDER BY mean_exec_time DESC 
   LIMIT 10;
   ```

### 监控指标

压测期间观察：

1. **容器资源**：
   ```bash
   docker stats
   ```
   - Milvus 内存应 < 4GB
   - PostgreSQL 内存应 < 512MB
   - Redis 内存应 < 256MB

2. **日志错误**：
   ```bash
   docker logs agents-app -f | grep ERROR
   ```

3. **Locust 报告**：
   - Failures：应为 0
   - RPS（Requests Per Second）：目标 > 10
   - Response Time Distribution：P95 < 目标值

### 结果示例

```
Type     Name                      # reqs  # fails  Avg    Min    Max    Median  P95    P99    RPS
------------------------------------------------------------------------
POST     /auth/login                 100      0     150     80    320     140    250    300    1.2
GET      /sessions [GET]             200      0      85     40    180      80    150    170    2.4
POST     /chat                       500      0    1800    800   4500    1700   2800   3500    6.0
GET      /memories [GET]             100      0     420    200    850     400    700    800    1.2
------------------------------------------------------------------------
         Aggregated                  900      0     980     40   4500     850   2800   3500   10.8
```

### 故障排查

#### 大量 502 / 503 错误

- 检查后端服务是否启动：`docker ps | grep agents-app`
- 检查日志：`docker logs agents-app --tail 50`

#### 大量 401 错误

- 检查 JWT token 是否过期（默认 30 天）
- 检查 `JWT_SECRET_KEY` 是否一致

#### 大量超时

- 增加 Locust 超时：`--timeout=30`
- 检查远程 API 可达性（嵌入 / LLM）

### 清理测试数据

压测后清理：

```bash
# 删除测试会话（标题包含"压测"）
docker exec agents-postgres-1 psql -U postgres -d agent_memory -c \
  "DELETE FROM sessions WHERE title LIKE '%压测%';"

# 清空 Redis 缓存
docker exec agents-redis-1 redis-cli FLUSHDB
```
