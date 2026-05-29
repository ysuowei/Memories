#!/bin/bash
# 生产环境恢复脚本（任务 5.4）
# 用途：从备份恢复 PostgreSQL / Redis / Milvus 数据
# 使用：./restore.sh <backup-date>
# 示例：./restore.sh 20260529_030000

set -e

# ── 配置 ────────────────────────────────────────────────
BACKUP_DIR=${BACKUP_DIR:-/backup}
LOG_FILE=${LOG_FILE:-/var/log/restore.log}

# 从 .env.production 读取密码
ENV_FILE="$(dirname "$0")/../.env.production"
if [ -f "$ENV_FILE" ]; then
    export $(grep -v '^#' "$ENV_FILE" | xargs)
fi

# ── 函数 ────────────────────────────────────────────────
log() {
    echo "[$(date '+%Y-%m-%d %H:%M:%S')] $*" | tee -a "$LOG_FILE"
}

check_container() {
    if ! docker ps --format '{{.Names}}' | grep -q "^$1$"; then
        log "ERROR: Container $1 is not running"
        return 1
    fi
}

# ── 参数检查 ────────────────────────────────────────────
if [ $# -ne 1 ]; then
    echo "Usage: $0 <backup-date>"
    echo "Example: $0 20260529_030000"
    echo ""
    echo "Available backups:"
    ls -1 "$BACKUP_DIR/postgres" | grep "backup_" | sed 's/backup_//;s/.sql.gz//'
    exit 1
fi

BACKUP_DATE=$1

# 检查备份文件是否存在
PG_BACKUP="$BACKUP_DIR/postgres/backup_$BACKUP_DATE.sql.gz"
REDIS_BACKUP="$BACKUP_DIR/redis/backup_$BACKUP_DATE.rdb"
MILVUS_BACKUP="$BACKUP_DIR/milvus/backup_$BACKUP_DATE.tar.gz"

if [ ! -f "$PG_BACKUP" ]; then
    log "ERROR: PostgreSQL backup not found: $PG_BACKUP"
    exit 1
fi

# ── 确认操作 ────────────────────────────────────────────
log "WARNING: This will OVERWRITE current data with backup from $BACKUP_DATE"
read -p "Are you sure? (yes/no): " CONFIRM

if [ "$CONFIRM" != "yes" ]; then
    log "Restore cancelled"
    exit 0
fi

log "Starting restore from backup: $BACKUP_DATE"

# ── 恢复 PostgreSQL ─────────────────────────────────────
log "Restoring PostgreSQL..."
if check_container "agents-postgres-prod"; then
    # 停止应用服务（避免写入冲突）
    log "Stopping app service..."
    docker-compose -f "$(dirname "$0")/../docker-compose.prod.yml" stop app

    # 删除现有数据库
    docker exec agents-postgres-prod psql \
        -U "${POSTGRES_USER:-postgres}" \
        -c "DROP DATABASE IF EXISTS ${POSTGRES_DB:-agent_memory};" > /dev/null 2>&1

    # 重建数据库
    docker exec agents-postgres-prod psql \
        -U "${POSTGRES_USER:-postgres}" \
        -c "CREATE DATABASE ${POSTGRES_DB:-agent_memory};" > /dev/null 2>&1

    # 恢复数据
    gunzip < "$PG_BACKUP" | docker exec -i agents-postgres-prod psql \
        -U "${POSTGRES_USER:-postgres}" \
        "${POSTGRES_DB:-agent_memory}" > /dev/null 2>&1

    if [ $? -eq 0 ]; then
        log "PostgreSQL restore completed"
    else
        log "ERROR: PostgreSQL restore failed"
        exit 1
    fi
fi

# ── 恢复 Redis ──────────────────────────────────────────
if [ -f "$REDIS_BACKUP" ]; then
    log "Restoring Redis..."
    if check_container "agents-redis-prod"; then
        # 停止 Redis
        docker-compose -f "$(dirname "$0")/../docker-compose.prod.yml" stop redis

        # 复制备份文件
        docker cp "$REDIS_BACKUP" agents-redis-prod:/data/dump.rdb

        # 启动 Redis
        docker-compose -f "$(dirname "$0")/../docker-compose.prod.yml" start redis

        # 等待 Redis 启动
        sleep 5

        if [ $? -eq 0 ]; then
            log "Redis restore completed"
        else
            log "ERROR: Redis restore failed"
        fi
    fi
else
    log "SKIP: Redis backup not found"
fi

# ── 恢复 Milvus ─────────────────────────────────────────
if [ -f "$MILVUS_BACKUP" ]; then
    log "Restoring Milvus..."
    if check_container "agents-milvus-prod" && check_container "agents-minio-prod"; then
        # 停止 Milvus
        docker-compose -f "$(dirname "$0")/../docker-compose.prod.yml" stop milvus

        # 解压备份
        TEMP_DIR=$(mktemp -d)
        tar -xzf "$MILVUS_BACKUP" -C "$TEMP_DIR"

        # 配置 MinIO 客户端
        docker exec agents-minio-prod mc alias set myminio \
            http://localhost:9000 \
            "${MINIO_ROOT_USER:-minioadmin}" \
            "${MINIO_ROOT_PASSWORD}" > /dev/null 2>&1

        # 删除现有数据
        docker exec agents-minio-prod mc rm --recursive --force myminio/milvus > /dev/null 2>&1

        # 恢复数据
        docker cp "$TEMP_DIR/backup_$BACKUP_DATE/." agents-minio-prod:/tmp/restore/
        docker exec agents-minio-prod mc cp --recursive /tmp/restore/ myminio/milvus/ > /dev/null 2>&1

        # 清理临时文件
        rm -rf "$TEMP_DIR"

        # 启动 Milvus
        docker-compose -f "$(dirname "$0")/../docker-compose.prod.yml" start milvus

        # 等待 Milvus 启动
        sleep 10

        if [ $? -eq 0 ]; then
            log "Milvus restore completed"
        else
            log "ERROR: Milvus restore failed"
        fi
    fi
else
    log "SKIP: Milvus backup not found"
fi

# ── 重启应用服务 ────────────────────────────────────────
log "Restarting app service..."
docker-compose -f "$(dirname "$0")/../docker-compose.prod.yml" start app

# 等待服务启动
sleep 10

# ── 验证恢复 ────────────────────────────────────────────
log "Verifying restore..."

# 检查 PostgreSQL
PG_COUNT=$(docker exec agents-postgres-prod psql \
    -U "${POSTGRES_USER:-postgres}" \
    -d "${POSTGRES_DB:-agent_memory}" \
    -t -c "SELECT COUNT(*) FROM memories;" 2>/dev/null | xargs)

if [ -n "$PG_COUNT" ]; then
    log "PostgreSQL verification: $PG_COUNT memories found"
else
    log "WARNING: PostgreSQL verification failed"
fi

# 检查应用健康
HEALTH=$(curl -s http://localhost:8000/health 2>/dev/null | grep -o '"status":"healthy"')
if [ -n "$HEALTH" ]; then
    log "Application health check: OK"
else
    log "WARNING: Application health check failed"
fi

log "Restore completed from backup: $BACKUP_DATE"
log "Please verify the application manually: https://your-domain.com"

exit 0
