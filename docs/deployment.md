# 生产部署指南

## 任务 5.1 ~ 5.5：完整部署流程

### 前置条件

1. **服务器要求**：
   - CPU: 4 核+
   - 内存: 16GB+
   - 磁盘: 100GB+ SSD
   - 操作系统: Ubuntu 22.04 LTS / CentOS 8+

2. **软件依赖**：
   ```bash
   # Docker
   curl -fsSL https://get.docker.com | sh
   sudo systemctl enable docker
   sudo systemctl start docker
   
   # Docker Compose
   sudo curl -L "https://github.com/docker/compose/releases/download/v2.20.0/docker-compose-$(uname -s)-$(uname -m)" -o /usr/local/bin/docker-compose
   sudo chmod +x /usr/local/bin/docker-compose
   ```

3. **域名与 DNS**：
   - 注册域名并配置 A 记录指向服务器 IP
   - 示例：`agent-memory.example.com` → `1.2.3.4`

---

## 第一步：克隆代码

```bash
git clone https://github.com/your-org/agents.git
cd agents
```

---

## 第二步：配置环境变量

```bash
# 复制生产环境模板
cp .env.production.example .env.production

# 生成强密码
openssl rand -base64 32  # 用于 JWT_SECRET_KEY
openssl rand -base64 16  # 用于数据库密码

# 编辑配置文件
vim .env.production
```

**必填项检查清单**：
- [ ] `POSTGRES_PASSWORD`
- [ ] `REDIS_PASSWORD`
- [ ] `MINIO_ROOT_PASSWORD`
- [ ] `JWT_SECRET_KEY`（至少 32 字符）
- [ ] `EMBEDDING_API_KEY`
- [ ] `LLM_API_KEY`
- [ ] `GRAFANA_ADMIN_PASSWORD`
- [ ] `DOMAIN`

---

## 第三步：配置 SSL 证书（Let's Encrypt）

### 方式一：自动申请（推荐）

```bash
# 安装 Certbot
sudo apt install certbot

# 申请证书（HTTP-01 验证）
sudo certbot certonly --standalone -d your-domain.com

# 证书路径
# /etc/letsencrypt/live/your-domain.com/fullchain.pem
# /etc/letsencrypt/live/your-domain.com/privkey.pem

# 复制到项目目录
sudo mkdir -p config/ssl
sudo cp /etc/letsencrypt/live/your-domain.com/fullchain.pem config/ssl/
sudo cp /etc/letsencrypt/live/your-domain.com/privkey.pem config/ssl/
sudo chown -R $USER:$USER config/ssl
```

### 方式二：手动上传

```bash
mkdir -p config/ssl
# 上传 fullchain.pem 和 privkey.pem 到 config/ssl/
```

### 自动续期

```bash
# 添加 cron 任务
sudo crontab -e

# 每月 1 号凌晨 2 点续期
0 2 1 * * certbot renew --quiet && cp /etc/letsencrypt/live/your-domain.com/*.pem /path/to/agents/config/ssl/ && docker exec agents-nginx-prod nginx -s reload
```

---

## 第四步：修改 Nginx 配置

```bash
vim config/nginx.conf

# 修改 server_name
server_name your-domain.com;
```

---

## 第五步：启动服务

```bash
# 构建镜像
docker-compose -f docker-compose.prod.yml build

# 启动所有服务
docker-compose -f docker-compose.prod.yml up -d

# 查看日志
docker-compose -f docker-compose.prod.yml logs -f

# 检查服务状态
docker-compose -f docker-compose.prod.yml ps
```

---

## 第六步：验证部署

### 1. 健康检查

```bash
curl https://your-domain.com/api/health
# 预期输出：{"status":"healthy"}
```

### 2. 登录测试

```bash
curl -X POST https://your-domain.com/api/auth/login \
  -H "Content-Type: application/json" \
  -d '{"username":"admin","password":"admin123"}'
```

### 3. 访问前端

浏览器访问：`https://your-domain.com`

### 4. 访问监控

- Grafana: `https://your-domain.com/grafana`
- Prometheus: 内网访问 `http://<server-ip>:9090`

---

## 第七步：配置备份

### 数据库备份脚本

创建 `scripts/backup.sh`：

```bash
#!/bin/bash
# 数据库备份脚本

BACKUP_DIR=/backup
DATE=$(date +%Y%m%d_%H%M%S)

# PostgreSQL 备份
docker exec agents-postgres-prod pg_dump -U postgres agent_memory | gzip > $BACKUP_DIR/postgres_$DATE.sql.gz

# Redis 备份
docker exec agents-redis-prod redis-cli --no-auth-warning -a $REDIS_PASSWORD SAVE
docker cp agents-redis-prod:/data/dump.rdb $BACKUP_DIR/redis_$DATE.rdb

# Milvus 备份（通过 MinIO）
docker exec agents-minio-prod mc alias set myminio http://localhost:9000 minioadmin $MINIO_ROOT_PASSWORD
docker exec agents-minio-prod mc cp --recursive myminio/milvus $BACKUP_DIR/milvus_$DATE/

# 清理 7 天前的备份
find $BACKUP_DIR -name "*.gz" -mtime +7 -delete
find $BACKUP_DIR -name "*.rdb" -mtime +7 -delete
find $BACKUP_DIR -type d -name "milvus_*" -mtime +7 -exec rm -rf {} +

echo "Backup completed: $DATE"
```

### 定时备份

```bash
chmod +x scripts/backup.sh

# 添加 cron 任务（每天凌晨 3 点）
crontab -e
0 3 * * * /path/to/agents/scripts/backup.sh >> /var/log/backup.log 2>&1
```

---

## 第八步：配置告警

### Alertmanager 配置

创建 `config/alertmanager.yml`：

```yaml
global:
  resolve_timeout: 5m

route:
  group_by: ['alertname']
  group_wait: 10s
  group_interval: 10s
  repeat_interval: 1h
  receiver: 'email'

receivers:
  - name: 'email'
    email_configs:
      - to: 'ops@example.com'
        from: 'alertmanager@example.com'
        smarthost: 'smtp.example.com:587'
        auth_username: 'alertmanager@example.com'
        auth_password: 'your-smtp-password'
```

在 `docker-compose.prod.yml` 中添加：

```yaml
  alertmanager:
    image: prom/alertmanager:v0.26.0
    container_name: agents-alertmanager-prod
    restart: always
    networks:
      - agent-network
    volumes:
      - ./config/alertmanager.yml:/etc/alertmanager/alertmanager.yml:ro
    command:
      - '--config.file=/etc/alertmanager/alertmanager.yml'
    ports:
      - "9093:9093"
```

---

## 第九步：性能调优

### 1. 数据库优化

```bash
# 进入 PostgreSQL 容器
docker exec -it agents-postgres-prod psql -U postgres -d agent_memory

-- 创建索引（如未自动创建）
CREATE INDEX IF NOT EXISTS idx_memories_user_session ON memories(user_id, session_id);
CREATE INDEX IF NOT EXISTS idx_memories_created_at ON memories(created_at DESC);

-- 查看慢查询
SELECT query, mean_exec_time, calls 
FROM pg_stat_statements 
ORDER BY mean_exec_time DESC 
LIMIT 10;
```

### 2. Redis 优化

```bash
# 检查内存使用
docker exec agents-redis-prod redis-cli --no-auth-warning -a $REDIS_PASSWORD INFO memory

# 检查命中率
docker exec agents-redis-prod redis-cli --no-auth-warning -a $REDIS_PASSWORD INFO stats | grep keyspace
```

### 3. Milvus 优化

```bash
# 检查索引状态
docker exec agents-milvus-prod curl http://localhost:9091/api/v1/collection/agent_memory

# 查看内存使用
docker stats agents-milvus-prod
```

---

## 第十步：监控与维护

### 日常检查

```bash
# 查看容器状态
docker-compose -f docker-compose.prod.yml ps

# 查看资源使用
docker stats

# 查看错误日志
docker-compose -f docker-compose.prod.yml logs --tail=100 app | grep ERROR

# 查看 Nginx 访问日志
docker exec agents-nginx-prod tail -f /var/log/nginx/access.log
```

### 重启服务

```bash
# 重启单个服务
docker-compose -f docker-compose.prod.yml restart app

# 重启所有服务
docker-compose -f docker-compose.prod.yml restart

# 优雅重启（零停机）
docker-compose -f docker-compose.prod.yml up -d --no-deps --build app
```

### 扩容

```bash
# 增加 app 副本数
docker-compose -f docker-compose.prod.yml up -d --scale app=3

# 修改 Nginx upstream 配置支持负载均衡
```

---

## 故障排查

### 服务无法启动

```bash
# 查看详细日志
docker-compose -f docker-compose.prod.yml logs <service-name>

# 检查端口占用
sudo netstat -tulpn | grep <port>

# 检查磁盘空间
df -h
```

### 502 Bad Gateway

```bash
# 检查后端服务是否运行
docker ps | grep agents-app-prod

# 检查后端日志
docker logs agents-app-prod --tail 50

# 检查 Nginx 配置
docker exec agents-nginx-prod nginx -t
```

### 数据库连接失败

```bash
# 检查 PostgreSQL 是否运行
docker ps | grep agents-postgres-prod

# 测试连接
docker exec agents-postgres-prod psql -U postgres -d agent_memory -c "SELECT 1;"

# 检查密码是否正确
grep POSTGRES_PASSWORD .env.production
```

### SSL 证书过期

```bash
# 检查证书有效期
openssl x509 -in config/ssl/fullchain.pem -noout -dates

# 手动续期
sudo certbot renew
sudo cp /etc/letsencrypt/live/your-domain.com/*.pem config/ssl/
docker exec agents-nginx-prod nginx -s reload
```

---

## 安全加固

### 1. 防火墙配置

```bash
# 仅开放必要端口
sudo ufw allow 22/tcp    # SSH
sudo ufw allow 80/tcp    # HTTP
sudo ufw allow 443/tcp   # HTTPS
sudo ufw enable
```

### 2. 修改默认密码

```bash
# 修改管理员密码
docker exec -it agents-app-prod python -c "
from app.modules.auth.security import hash_password
print(hash_password('new-strong-password'))
"

# 更新数据库
docker exec agents-postgres-prod psql -U postgres -d agent_memory -c \
  "UPDATE users SET password_hash='<new-hash>' WHERE username='admin';"
```

### 3. 限制 API 访问

在 `config/nginx.conf` 中添加 IP 白名单：

```nginx
location /api/admin/ {
    allow 1.2.3.4;  # 允许的 IP
    deny all;
    proxy_pass http://backend/admin/;
}
```

---

## 回滚方案

### 快速回滚

```bash
# 停止当前版本
docker-compose -f docker-compose.prod.yml down

# 切换到上一个版本
git checkout <previous-commit>

# 重新启动
docker-compose -f docker-compose.prod.yml up -d
```

### 数据恢复

```bash
# 恢复 PostgreSQL
gunzip < /backup/postgres_20260529_030000.sql.gz | \
  docker exec -i agents-postgres-prod psql -U postgres agent_memory

# 恢复 Redis
docker cp /backup/redis_20260529_030000.rdb agents-redis-prod:/data/dump.rdb
docker-compose -f docker-compose.prod.yml restart redis
```

---

## 性能基准

生产环境预期性能指标：

| 指标 | 目标值 |
|---|---|
| QPS（总） | > 100 |
| P95 延迟（/chat） | < 3s |
| P95 延迟（/memories） | < 500ms |
| 缓存命中率 | > 60% |
| 可用性 | > 99.9% |

---

## 联系与支持

- 文档：`docs/`
- 问题反馈：GitHub Issues
- 监控面板：`https://your-domain.com/grafana`
