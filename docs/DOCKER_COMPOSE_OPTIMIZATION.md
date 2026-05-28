# docker-compose.yml 优化说明

## 优化时间
2025-01-XX

## 优化内容

### 1. 网络配置 ✅
**优化前**：无显式网络配置，使用默认网络
**优化后**：
```yaml
networks:
  agent-network:
    driver: bridge
    name: agent-memory-network
```
**优势**：
- 服务间通信更稳定
- 网络隔离更清晰
- 便于故障排查

---

### 2. 数据卷命名 ✅
**优化前**：使用默认卷名（如 `agents_postgres_data`）
**优化后**：
```yaml
volumes:
  postgres_data:
    name: agent-postgres-data
```
**优势**：
- 卷名更清晰易识别
- 避免项目名变化导致的卷名混乱

---

### 3. 服务重启策略 ✅
**新增**：所有服务添加 `restart: unless-stopped`
**优势**：
- 容器异常退出自动重启
- 系统重启后自动恢复服务
- 手动停止的容器不会自动启动

---

### 4. PostgreSQL 优化 ✅

#### 4.1 健康检查增强
**优化前**：
```yaml
test: ["CMD-SHELL", "pg_isready -U postgres"]
```
**优化后**：
```yaml
test: ["CMD-SHELL", "pg_isready -U postgres -d agent_memory"]
start_period: 10s
```
**优势**：
- 检查特定数据库是否就绪
- 启动期间不计入失败次数

#### 4.2 新增环境变量
```yaml
POSTGRES_INITDB_ARGS: "--encoding=UTF8 --locale=C"
TZ: Asia/Shanghai
```
**优势**：
- 确保数据库编码正确
- 时区统一为中国时区

#### 4.3 资源限制
```yaml
deploy:
  resources:
    limits:
      memory: 512M
    reservations:
      memory: 256M
```
**优势**：
- 防止内存溢出
- 保证最小资源分配

---

### 5. Redis 优化 ✅

#### 5.1 命令参数优化
**优化前**：
```yaml
command: redis-server --appendonly yes
```
**优化后**：
```yaml
command: >
  redis-server
  --appendonly yes
  --appendfsync everysec
  --maxmemory 256mb
  --maxmemory-policy allkeys-lru
```
**优势**：
- 每秒同步 AOF，平衡性能与安全
- 限制最大内存使用
- LRU 淘汰策略，适合缓存场景

#### 5.2 健康检查增强
```yaml
start_period: 5s
```
**优势**：启动期间不计入失败次数

---

### 6. etcd 优化 ✅

#### 6.1 健康检查修复
**优化前**：
```yaml
test: ["CMD", "etcdctl", "endpoint", "health"]
```
**问题**：`etcdctl` 命令可能不存在

**优化后**：
```yaml
test: ["CMD", "wget", "--spider", "-q", "http://localhost:2379/health"]
start_period: 20s
```
**优势**：
- 使用 HTTP 健康检查，更可靠
- 启动期间不计入失败次数

#### 6.2 新增环境变量
```yaml
ETCD_LISTEN_CLIENT_URLS: http://0.0.0.0:2379
ETCD_ADVERTISE_CLIENT_URLS: http://etcd:2379
TZ: Asia/Shanghai
```
**优势**：
- 明确监听和广播地址
- 统一时区

---

### 7. MinIO 优化 ✅

#### 7.1 环境变量更新
**优化前**：
```yaml
MINIO_ACCESS_KEY: minioadmin
MINIO_SECRET_KEY: minioadmin
```
**优化后**：
```yaml
MINIO_ROOT_USER: minioadmin
MINIO_ROOT_PASSWORD: minioadmin
```
**原因**：新版 MinIO 使用 `MINIO_ROOT_USER/PASSWORD`

#### 7.2 端口映射补充
**新增**：
```yaml
ports:
  - "9000:9000"  # API 端口
  - "9001:9001"  # Console 端口
```
**优势**：可以访问 MinIO 控制台（http://localhost:9001）

#### 7.3 健康检查增强
```yaml
start_period: 30s
```

---

### 8. Milvus 优化 ✅

#### 8.1 依赖关系强化
**优化前**：
```yaml
depends_on:
  - etcd
  - minio
```
**优化后**：
```yaml
depends_on:
  etcd:
    condition: service_healthy
  minio:
    condition: service_healthy
```
**优势**：
- 确保依赖服务健康后再启动
- 避免启动失败

#### 8.2 新增环境变量
```yaml
MINIO_ACCESS_KEY_ID: minioadmin
MINIO_SECRET_ACCESS_KEY: minioadmin
MINIO_USE_SSL: "false"
COMMON_STORAGETYPE: minio
TZ: Asia/Shanghai
```
**优势**：
- 补充 MinIO 认证信息
- 明确存储类型
- 统一时区

#### 8.3 资源限制
```yaml
deploy:
  resources:
    limits:
      memory: 4G
    reservations:
      memory: 2G
```
**优势**：
- Milvus 是内存密集型应用，需要足够内存
- 防止 OOM

---

## 优化效果对比

| 项目 | 优化前 | 优化后 |
|---|---|---|
| 网络配置 | ❌ 无 | ✅ 独立网络 |
| 重启策略 | ❌ 无 | ✅ unless-stopped |
| 健康检查 | ⚠️ 基础 | ✅ 增强（start_period） |
| 服务依赖 | ⚠️ 弱依赖 | ✅ 健康检查依赖 |
| 资源限制 | ❌ 无 | ✅ 内存限制 |
| 时区配置 | ❌ 无 | ✅ Asia/Shanghai |
| MinIO 认证 | ⚠️ 部分 | ✅ 完整 |
| Redis 配置 | ⚠️ 基础 | ✅ 优化（内存/淘汰策略） |

---

## 使用说明

### 启动服务
```bash
# 停止旧服务（如果有）
docker-compose down

# 启动优化后的服务
docker-compose up -d

# 查看服务状态
docker-compose ps

# 查看日志
docker-compose logs -f
```

### 验证服务
```bash
# 运行状态检查脚本
bash scripts/check_status.sh

# 或手动检查
docker ps
curl http://localhost:8000/health
curl http://localhost:9091  # Milvus Attu
curl http://localhost:9001  # MinIO Console
```

### 清理旧数据（可选）
如果需要全新启动：
```bash
# 停止并删除容器、网络、卷
docker-compose down -v

# 重新启动
docker-compose up -d
```

---

## 注意事项

1. **内存要求**：优化后配置要求至少 6GB 可用内存
   - PostgreSQL: 512MB
   - Redis: 512MB
   - etcd: 512MB
   - MinIO: 1GB
   - Milvus: 4GB

2. **端口占用**：确保以下端口未被占用
   - 5432 (PostgreSQL)
   - 6379 (Redis)
   - 9000 (MinIO API)
   - 9001 (MinIO Console)
   - 9091 (Milvus Attu)
   - 19530 (Milvus gRPC)

3. **备份文件**：原配置已备份为 `docker-compose.yml.backup`

4. **网络名称**：新网络名为 `agent-memory-network`

5. **卷名称**：所有卷名添加了 `agent-` 前缀

---

## 回滚方法

如果优化后出现问题，可以回滚：
```bash
# 停止服务
docker-compose down

# 恢复备份
cp docker-compose.yml.backup docker-compose.yml

# 重新启动
docker-compose up -d
```

---

## 后续优化建议

1. **生产环境**：
   - 修改默认密码（postgres / minioadmin）
   - 启用 SSL/TLS
   - 配置日志轮转
   - 增加监控（Prometheus + Grafana）

2. **性能优化**：
   - 根据实际负载调整资源限制
   - 优化 PostgreSQL 配置（shared_buffers / work_mem）
   - 调整 Milvus 索引参数

3. **高可用**：
   - 使用 Milvus 集群模式
   - PostgreSQL 主从复制
   - Redis 哨兵模式

---

**优化完成时间**：2025-01-XX  
**优化人员**：Claude (Opus 4.7)
