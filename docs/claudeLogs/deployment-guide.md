# 部署运维指南 - AI Agent 高相关记忆系统

> 本文档详细说明 Docker Compose 部署、环境变量配置、健康检查和运维命令

---

## 🐳 Docker Compose 架构

### 服务清单（7 个容器）

```
┌─────────────────────────────────────────────────────────────┐
│                   Docker Compose 服务                         │
│                                                              │
│  ┌──────────────┐  ┌──────────────┐  ┌──────────────┐      │
│  │  admin-web   │  │     app      │  │   postgres   │      │
│  │  (前端)       │  │   (后端)      │  │  (关系数据库) │      │
│  │  端口: 3000   │  │  端口: 8000   │  │  端口: 5432   │      │
│  └──────────────┘  └──────────────┘  └──────────────┘      │
│                                                              │
│  ┌──────────────┐  ┌──────────────┐  ┌──────────────┐      │
│  │    redis     │  │   milvus     │  │     etcd     │      │
│  │   (缓存)      │  │ (向量数据库)  │  │ (Milvus元数据)│      │
│  │  端口: 6379   │  │  端口: 19530  │  │  端口: 2379   │      │
│  └──────────────┘  └──────────────┘  └──────────────┘      │
│                                                              │
│  ┌──────────────┐                                           │
│  │    minio     │                                           │
│  │(Milvus对象存储)│                                           │
│  │端口: 9000/9001│                                           │
│  └──────────────┘                                           │
└─────────────────────────────────────────────────────────────┘
```

### 容器依赖关系

```
etcd + minio → milvus → app → admin-web
postgres + redis ────────┘
```

**启动顺序**：
1. `etcd` + `minio`（Milvus 依赖）
2. `postgres` + `redis`（后端依赖）
3. `milvus`（向量数据库）
4. `app`（后端服务）
5. `admin-web`（前端服务）

---

## 🚀 快速开始

### 环境要求

- Docker 20.10+
- Docker Compose 2.0+
- 至少 8GB 可用内存
- 至少 20GB 可用磁盘空间

### 启动步骤

```bash
# 1. 克隆仓库（如果尚未克隆）
git clone <repository-url>
cd agents

# 2. 配置环境变量
cp .env.example .env
# 编辑 .env，至少填入以下字段：
# - EMBEDDING_API_KEY
# - JWT_SECRET_KEY（生产环境必须修改）

# 3. 启动所有服务
docker-compose up -d

# 4. 查看启动日志
docker-compose logs -f

# 5. 等待所有服务就绪（约 30-60 秒）
# 可使用健康检查脚本验证
bash scripts/verify_services.sh
```

### 访问服务

- **前端**：http://localhost:3000
- **后端**：http://localhost:8000
- **API 文档**：http://localhost:8000/docs
- **健康检查**：http://localhost:8000/health
- **Milvus 控制台**：http://localhost:9091

### 默认账号

- **管理员**：username=`admin`, password=`admin123`
- **普通用户**：username=`user1`, password=`password123`

---

## ⚙️ 环境变量配置

### .env 文件详解

```bash
# ── 环境 ────────────────────────────────────────────
ENV=development  # development / production

# ── 后端服务 ────────────────────────────────────────
API_HOST=0.0.0.0
API_PORT=8000

# ── 数据库连接 ──────────────────────────────────────
MILVUS_URI=http://localhost:19530
POSTGRES_URL=postgresql://postgres:postgres@localhost:5432/agent_memory
REDIS_URL=redis://localhost:6379/0
REDIS_CACHE_TTL=3600
REDIS_RECENT_TURNS_LIMIT=10

# ── 嵌入服务 ────────────────────────────────────────
EMBEDDING_API_BASE_URL=http://111.229.22.125:3001/v1
EMBEDDING_API_KEY=sk-BpI5OE2CfqtAPo4Ba4SRC4MN7xKZAxVIl61uu3pF1vnVQPhF
EMBEDDING_MODEL=text-embedding-v4
EMBEDDING_DIM=1024
EMBEDDING_TIMEOUT_SECONDS=30
EMBEDDING_BATCH_SIZE=32

# ── 重排服务 ────────────────────────────────────────
RERANKER_API_BASE_URL=http://111.229.22.125:3001/v1
RERANKER_API_KEY=sk-BpI5OE2CfqtAPo4Ba4SRC4MN7xKZAxVIl61uu3pF1vnVQPhF
RERANKER_MODEL=text-embedding-v4
RERANKER_TIMEOUT_SECONDS=30
RERANKER_SCORE_THRESHOLD=0.6

# ── LLM（SiliconFlow，OpenAI 兼容）─────────────────────
LLM_API_BASE_URL=http://111.229.22.125:3001/v1
LLM_API_KEY=sk-BpI5OE2CfqtAPo4Ba4SRC4MN7xKZAxVIl61uu3pF1vnVQPhF
LLM_MODEL=deepseek-v4-pro
LLM_TIMEOUT_SECONDS=60
LLM_STREAM_ENABLED=true
LLM_MAX_TOKENS=2048
LLM_TEMPERATURE=0.7
LLM_CONTEXT_WINDOW=32768

# ── 高级检索过滤 ──────────────────────────────────────
RETRIEVAL_TIME_DECAY_DAYS=365
RETRIEVAL_OLD_MEMORY_THRESHOLD=0.85
RETRIEVAL_DEDUP_THRESHOLD=0.9

# ── JWT 认证 ──────────────────────────────────────────
JWT_SECRET_KEY=your-secret-key-change-in-production-min-32-chars
JWT_ALGORITHM=HS256
JWT_EXPIRE_DAYS=30

# ── 日志 ──────────────────────────────────────────────
LOG_LEVEL=INFO  # DEBUG / INFO / WARNING / ERROR
LOG_FORMAT=console  # console / json
```

### 关键配置说明

#### 远程 API 配置

⚠️ **重要**：`EMBEDDING_API_BASE_URL` 必须包含 `/v1` 路径，否则会请求到 Web UI 而非 API。

```bash
# ✅ 正确
EMBEDDING_API_BASE_URL=http://111.229.22.125:3001/v1

# ❌ 错误（缺少 /v1）
EMBEDDING_API_BASE_URL=http://111.229.22.125:3001
```

#### JWT 密钥

⚠️ **生产环境必须修改**：默认密钥仅用于开发环境。

```bash
# 生成随机密钥（Linux/macOS）
openssl rand -hex 32

# 生成随机密钥（Python）
python -c "import secrets; print(secrets.token_hex(32))"
```

---

## 🔧 资源限制

### 容器资源配置

```yaml
# docker-compose.yml
services:
  app:
    deploy:
      resources:
        limits:
          memory: 2G
        reservations:
          memory: 1G
  
  milvus:
    deploy:
      resources:
        limits:
          memory: 4G
        reservations:
          memory: 2G
  
  postgres:
    deploy:
      resources:
        limits:
          memory: 512M
        reservations:
          memory: 256M
  
  redis:
    deploy:
      resources:
        limits:
          memory: 512M
        reservations:
          memory: 128M
    command: redis-server --maxmemory 256mb --maxmemory-policy allkeys-lru
  
  admin-web:
    deploy:
      resources:
        limits:
          memory: 256M
        reservations:
          memory: 128M
```

### 推荐硬件配置

| 环境 | CPU | 内存 | 磁盘 |
|---|---|---|---|
| 开发环境 | 4 核 | 8GB | 20GB |
| 生产环境（小规模） | 8 核 | 16GB | 100GB SSD |
| 生产环境（大规模） | 16 核 | 32GB | 500GB SSD |

---

## 💾 数据持久化

### 数据卷清单

```yaml
volumes:
  postgres_data:      # PostgreSQL 数据
  redis_data:         # Redis AOF 持久化
  milvus_data:        # Milvus 向量数据
  etcd_data:          # etcd 元数据
  minio_data:         # MinIO 对象存储
```

### 数据备份

```bash
# 备份 PostgreSQL
docker exec agents-postgres pg_dump -U postgres agent_memory > backup_$(date +%Y%m%d).sql

# 备份 Milvus（停止服务后备份数据卷）
docker-compose stop milvus
docker run --rm -v agents_milvus_data:/data -v $(pwd):/backup alpine tar czf /backup/milvus_backup_$(date +%Y%m%d).tar.gz /data
docker-compose start milvus

# 备份 Redis
docker exec agents-redis redis-cli BGSAVE
docker cp agents-redis:/data/dump.rdb redis_backup_$(date +%Y%m%d).rdb
```

### 数据恢复

```bash
# 恢复 PostgreSQL
docker exec -i agents-postgres psql -U postgres agent_memory < backup_20260529.sql

# 恢复 Milvus
docker-compose stop milvus
docker run --rm -v agents_milvus_data:/data -v $(pwd):/backup alpine tar xzf /backup/milvus_backup_20260529.tar.gz -C /
docker-compose start milvus

# 恢复 Redis
docker cp redis_backup_20260529.rdb agents-redis:/data/dump.rdb
docker-compose restart redis
```

---

## 🩺 健康检查

### 自动健康检查脚本

```bash
# scripts/verify_services.sh
#!/bin/bash

echo "检查服务健康状态..."

# 检查后端
echo -n "后端 (app): "
curl -s http://localhost:8000/health > /dev/null && echo "✅ 正常" || echo "❌ 异常"

# 检查前端
echo -n "前端 (admin-web): "
curl -s http://localhost:3000 > /dev/null && echo "✅ 正常" || echo "❌ 异常"

# 检查 PostgreSQL
echo -n "PostgreSQL: "
docker exec agents-postgres pg_isready -U postgres > /dev/null 2>&1 && echo "✅ 正常" || echo "❌ 异常"

# 检查 Redis
echo -n "Redis: "
docker exec agents-redis redis-cli ping > /dev/null 2>&1 && echo "✅ 正常" || echo "❌ 异常"

# 检查 Milvus
echo -n "Milvus: "
curl -s http://localhost:19530/healthz > /dev/null && echo "✅ 正常" || echo "❌ 异常"
```

### 手动健康检查

```bash
# 后端健康检查
curl http://localhost:8000/health

# 预期响应
{
  "status": "healthy",
  "services": {
    "postgres": "connected",
    "redis": "connected",
    "milvus": "connected"
  }
}
```

---

## 📋 常用运维命令

### 服务管理

```bash
# 启动所有服务
docker-compose up -d

# 停止所有服务
docker-compose stop

# 重启所有服务
docker-compose restart

# 重启单个服务
docker-compose restart app
docker-compose restart admin-web

# 停止并删除所有容器（保留数据卷）
docker-compose down

# 停止并删除所有容器和数据卷（⚠️ 数据会丢失）
docker-compose down -v
```

### 日志查看

```bash
# 查看所有服务日志
docker-compose logs -f

# 查看单个服务日志
docker logs agents-app --tail 50 -f
docker logs agents-admin-web --tail 50 -f
docker logs agents-postgres --tail 50 -f

# 查看错误日志
docker-compose logs | grep ERROR
```

### 容器状态

```bash
# 查看所有容器状态
docker-compose ps

# 查看资源占用
docker stats

# 进入容器 Shell
docker exec -it agents-app bash
docker exec -it agents-postgres psql -U postgres agent_memory
docker exec -it agents-redis redis-cli
```

### 数据库操作

```bash
# PostgreSQL
docker exec -it agents-postgres psql -U postgres agent_memory

# 常用 SQL
SELECT COUNT(*) FROM users;
SELECT COUNT(*) FROM sessions;
SELECT COUNT(*) FROM memories;
SELECT * FROM memories ORDER BY created_at DESC LIMIT 10;

# Redis
docker exec -it agents-redis redis-cli

# 常用命令
KEYS *
GET recent:user_id:session_id
DBSIZE
INFO memory
```

---

## 🔄 更新部署

### 更新后端代码

```bash
# 1. 拉取最新代码
git pull origin main

# 2. 重新构建后端镜像
docker-compose build app

# 3. 重启后端服务
docker-compose up -d app

# 4. 查看日志确认启动成功
docker logs agents-app --tail 50 -f
```

### 更新前端代码

```bash
# 1. 拉取最新代码
git pull origin main

# 2. 重新构建前端镜像
docker-compose build admin-web

# 3. 重启前端服务
docker-compose up -d admin-web

# 4. 清除浏览器缓存后访问
```

### 数据库迁移

```bash
# 后端启动时会自动执行迁移（app/shared/migrations.py）
# 如需手动执行：
docker exec agents-app python -c "from app.shared.migrations import run_migrations; run_migrations()"
```

---

## 🌐 生产环境部署（规划中，任务 5.2）

### Nginx 反向代理

```nginx
# /etc/nginx/sites-available/agent-memory
server {
    listen 80;
    server_name your-domain.com;
    
    # 重定向到 HTTPS
    return 301 https://$server_name$request_uri;
}

server {
    listen 443 ssl http2;
    server_name your-domain.com;
    
    # SSL 证书
    ssl_certificate /etc/letsencrypt/live/your-domain.com/fullchain.pem;
    ssl_certificate_key /etc/letsencrypt/live/your-domain.com/privkey.pem;
    
    # 前端
    location / {
        proxy_pass http://localhost:3000;
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
    }
    
    # 后端 API
    location /api/ {
        proxy_pass http://localhost:8000/;
        proxy_http_version 1.1;
        proxy_set_header Connection "";
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
        
        # SSE 支持
        proxy_buffering off;
        proxy_cache off;
    }
    
    # Rate Limiting
    limit_req_zone $binary_remote_addr zone=api_limit:10m rate=10r/s;
    limit_req zone=api_limit burst=20 nodelay;
}
```

### HTTPS 证书（Let's Encrypt）

```bash
# 安装 Certbot
sudo apt install certbot python3-certbot-nginx

# 申请证书
sudo certbot --nginx -d your-domain.com

# 自动续期
sudo certbot renew --dry-run
```

### 高可用部署

```
┌─────────────────────────────────────────────────────────────┐
│                   Nginx 反向代理 + SSL                        │
│                   (Rate Limiting + HTTPS)                    │
└─────────────────────────────────────────────────────────────┘
                            ↓
┌─────────────────────────────────────────────────────────────┐
│                   Docker Swarm / K8s                         │
│  ┌──────────────┐  ┌──────────────┐  ┌──────────────┐      │
│  │  admin-web   │  │     app      │  │     app      │      │
│  │   (x1)       │  │   (x3)       │  │   (x3)       │      │
│  └──────────────┘  └──────────────┘  └──────────────┘      │
└─────────────────────────────────────────────────────────────┘
                            ↓
┌─────────────────────────────────────────────────────────────┐
│                   数据层（高可用）                             │
│  ┌──────────────┐  ┌──────────────┐  ┌──────────────┐      │
│  │ PostgreSQL   │  │   Milvus     │  │    Redis     │      │
│  │  (主从复制)   │  │  (集群模式)   │  │  (哨兵模式)   │      │
│  └──────────────┘  └──────────────┘  └──────────────┘      │
└─────────────────────────────────────────────────────────────┘
```

---

## 🔍 故障排查

### 常见问题

#### 1. 容器启动失败

```bash
# 查看容器日志
docker logs agents-app --tail 100

# 常见原因：
# - 端口被占用：修改 docker-compose.yml 中的端口映射
# - 环境变量缺失：检查 .env 文件
# - 依赖服务未就绪：等待 postgres/redis/milvus 启动完成
```

#### 2. 数据库连接失败

```bash
# 检查 PostgreSQL 是否就绪
docker exec agents-postgres pg_isready -U postgres

# 检查连接字符串
echo $POSTGRES_URL

# 手动连接测试
docker exec -it agents-postgres psql -U postgres agent_memory
```

#### 3. Milvus 连接失败

```bash
# 检查 Milvus 健康状态
curl http://localhost:19530/healthz

# 检查 etcd 和 minio 是否正常
docker-compose ps etcd minio

# 重启 Milvus
docker-compose restart milvus
```

#### 4. 前端无法访问后端

```bash
# 检查 Nginx 配置
docker exec agents-admin-web cat /etc/nginx/conf.d/default.conf

# 检查后端是否可达
curl http://localhost:8000/health

# 查看前端日志
docker logs agents-admin-web --tail 50
```

---

## 📚 相关文档

- [架构概览](architecture-overview.md) - 系统整体架构
- [后端模块详解](backend-modules.md) - 后端服务详细说明
- [问题排查](troubleshooting.md) - 更多故障排查方法
