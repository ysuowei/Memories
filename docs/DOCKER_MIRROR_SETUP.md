# Docker 国内镜像源配置指南

## 问题说明

Docker Hub 在国内访问速度较慢，可以通过配置镜像加速器来提升拉取速度。

## 解决方案

### 方案 1：配置 Docker Engine 镜像加速（推荐）

#### Windows / Mac (Docker Desktop)

1. **打开 Docker Desktop**
2. **进入设置**：Settings → Docker Engine
3. **修改配置**：

```json
{
  "builder": {
    "gc": {
      "defaultKeepStorage": "20GB",
      "enabled": true
    }
  },
  "experimental": false,
  "registry-mirrors": [
    "https://docker.m.daocloud.io",
    "https://docker.mirrors.ustc.edu.cn",
    "https://hub-mirror.c.163.com",
    "https://dockerproxy.com"
  ]
}
```

4. **应用并重启**：点击 "Apply & Restart"

#### Linux

编辑 `/etc/docker/daemon.json`：

```bash
sudo nano /etc/docker/daemon.json
```

添加内容：

```json
{
  "registry-mirrors": [
    "https://docker.m.daocloud.io",
    "https://docker.mirrors.ustc.edu.cn",
    "https://hub-mirror.c.163.com",
    "https://dockerproxy.com"
  ]
}
```

重启 Docker：

```bash
sudo systemctl daemon-reload
sudo systemctl restart docker
```

---

### 方案 2：使用国内镜像仓库（docker-compose.yml 中指定）

修改 `docker-compose.yml`，为每个镜像指定国内源：

```yaml
services:
  postgres:
    # 原镜像：postgres:16-alpine
    # 国内镜像：
    image: dockerproxy.com/library/postgres:16-alpine
    # 或
    # image: docker.m.daocloud.io/library/postgres:16-alpine

  redis:
    image: dockerproxy.com/library/redis:7-alpine

  etcd:
    # quay.io 镜像
    image: dockerproxy.com/quay/coreos/etcd:v3.5.5

  minio:
    image: dockerproxy.com/minio/minio:RELEASE.2023-03-20T20-16-18Z

  milvus:
    image: dockerproxy.com/milvusdb/milvus:v2.4.0
```

---

### 方案 3：手动拉取镜像（临时方案）

如果不想修改配置，可以手动从国内源拉取：

```bash
# 使用 dockerproxy.com 拉取
docker pull dockerproxy.com/library/postgres:16-alpine
docker tag dockerproxy.com/library/postgres:16-alpine postgres:16-alpine

docker pull dockerproxy.com/library/redis:7-alpine
docker tag dockerproxy.com/library/redis:7-alpine redis:7-alpine

docker pull dockerproxy.com/quay/coreos/etcd:v3.5.5
docker tag dockerproxy.com/quay/coreos/etcd:v3.5.5 quay.io/coreos/etcd:v3.5.5

docker pull dockerproxy.com/minio/minio:RELEASE.2023-03-20T20-16-18Z
docker tag dockerproxy.com/minio/minio:RELEASE.2023-03-20T20-16-18Z minio/minio:RELEASE.2023-03-20T20-16-18Z

docker pull dockerproxy.com/milvusdb/milvus:v2.4.0
docker tag dockerproxy.com/milvusdb/milvus:v2.4.0 milvusdb/milvus:v2.4.0

# 然后正常启动
docker-compose up -d
```

---

## 推荐的国内镜像源（2025 年可用）

| 镜像源 | 地址 | 说明 |
|---|---|---|
| DaoCloud | https://docker.m.daocloud.io | 稳定，推荐 |
| 中科大 | https://docker.mirrors.ustc.edu.cn | 教育网友好 |
| 网易 | https://hub-mirror.c.163.com | 老牌镜像 |
| DockerProxy | https://dockerproxy.com | 支持多仓库代理 |

---

## 验证镜像源配置

```bash
# 查看 Docker 配置
docker info | grep -A 5 "Registry Mirrors"

# 测试拉取速度
time docker pull hello-world
```

---

## 注意事项

1. **镜像源可用性**：国内镜像源可能随时变化，建议配置多个备用源

2. **私有镜像**：镜像加速器只对公开镜像有效，私有镜像仍需直连

3. **安全性**：使用官方或知名机构提供的镜像源

4. **缓存时间**：镜像源可能有缓存延迟，最新镜像可能需要等待同步

---

## 当前问题排查

您之前遇到的错误：
```
mirror.ccs.tencentyun.com: no such host
```

说明 Docker Desktop 配置了腾讯云镜像源，但该源当前不可用。

**解决方法**：
1. 打开 Docker Desktop → Settings → Docker Engine
2. 找到 `"registry-mirrors"` 配置
3. 删除或替换 `mirror.ccs.tencentyun.com`
4. 使用上述推荐的镜像源
5. Apply & Restart

---

## 快速修复脚本

```bash
# 备份当前配置
cp ~/.docker/daemon.json ~/.docker/daemon.json.backup 2>/dev/null || true

# 写入新配置（Linux/Mac）
cat > ~/.docker/daemon.json <<EOF
{
  "registry-mirrors": [
    "https://docker.m.daocloud.io",
    "https://docker.mirrors.ustc.edu.cn",
    "https://dockerproxy.com"
  ]
}
EOF

# 重启 Docker（Linux）
sudo systemctl restart docker

# 验证
docker info | grep -A 5 "Registry Mirrors"
```

---

**建议**：优先使用方案 1（修改 Docker Engine 配置），这是最标准和最方便的方法。
