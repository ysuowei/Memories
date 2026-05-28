# Docker 环境问题排查与解决指南

## 当前问题

Docker Desktop 配置的镜像加速源（mirror.ccs.tencentyun.com）无法访问，导致镜像拉取失败。

## 解决步骤

### 方案 1：移除镜像加速源（推荐）

1. **打开 Docker Desktop**
   - Windows: 系统托盘找到 Docker 图标，右键 → Settings
   - Mac: 菜单栏找到 Docker 图标，点击 → Preferences

2. **修改 Docker Engine 配置**
   - 左侧菜单选择 "Docker Engine"
   - 找到 `"registry-mirrors"` 配置项
   - 将其修改为空数组：`"registry-mirrors": []`
   - 或者完全删除该配置项

3. **应用并重启**
   - 点击 "Apply & Restart" 按钮
   - 等待 Docker Desktop 重启完成（约 30 秒）

4. **重新启动服务**
   ```bash
   cd e:\huayun\agents
   docker-compose up -d
   ```

### 方案 2：使用其他镜像源

如果您需要镜像加速，可以尝试以下国内镜像源：

```json
{
  "registry-mirrors": [
    "https://docker.mirrors.ustc.edu.cn",
    "https://hub-mirror.c.163.com",
    "https://docker.m.daocloud.io"
  ]
}
```

**注意**：镜像源的可用性可能随时变化，建议优先使用方案 1（直接连接 Docker Hub）。

### 方案 3：手动拉取镜像（临时方案）

如果无法修改 Docker 配置，可以尝试手动拉取每个镜像：

```bash
# 拉取 PostgreSQL
docker pull postgres:16-alpine

# 拉取 Redis
docker pull redis:7-alpine

# 拉取 Milvus 相关镜像
docker pull milvusdb/milvus:v2.4.0
docker pull minio/minio:RELEASE.2023-03-20T20-16-18Z
docker pull quay.io/coreos/etcd:v3.5.5

# 启动服务
docker-compose up -d
```

## 验证服务状态

服务启动后，运行以下命令验证：

```bash
# 检查容器状态
docker ps

# 运行状态检查脚本
bash scripts/check_status.sh

# 测试 API 健康检查
curl http://localhost:8000/health
```

## 预期结果

成功启动后，您应该看到以下容器：

- `agents-postgres-1` - PostgreSQL 数据库
- `agents-redis-1` - Redis 缓存
- `agents-milvus-standalone` - Milvus 向量数据库
- `agents-etcd` - Milvus 依赖的 etcd
- `agents-minio` - Milvus 依赖的 MinIO

## 常见问题

### Q: 修改配置后仍然报错？
A: 确保点击了 "Apply & Restart" 并等待 Docker 完全重启。

### Q: 镜像拉取速度很慢？
A: 这是正常现象，Milvus 镜像较大（约 1GB），请耐心等待。

### Q: 容器启动失败？
A: 检查端口占用：
```bash
# Windows
netstat -ano | findstr "5432 6379 19530 9091"

# 如果端口被占用，需要停止占用端口的程序
```

## 下一步

服务启动成功后，继续执行：

1. 启动 API 服务：`uvicorn app.main:app --reload`
2. 运行验证脚本：`python scripts/smoke_*.py`

---

**需要帮助？** 如果问题仍未解决，请提供以下信息：
- Docker Desktop 版本
- 错误日志完整输出
- `docker version` 命令输出
