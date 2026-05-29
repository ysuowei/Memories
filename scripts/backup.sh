#!/bin/bash
# 生产环境备份脚本（任务 5.4）
# 用途：定时备份 PostgreSQL / Redis / Milvus 数据
# 使用：crontab -e 添加 "0 3 * * * /path/to/backup.sh"

set -e

# ── 配置 ────────────────────────────────────────────────
BACKUP_DIR=${BACKUP_DIR:-/backup}
RETENTION_DAYS=${RETENTION_DAYS:-7}
DATE=$(date +%Y%m%d_%H%M%S)
LOG_FILE=${LOG_FILE:-/var/log/backup.log}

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

# ── 创建备份目录 ────────────────────────────────────────
mkdir -p "$BACKUP_DIR"/{postgres,redis,milvus}

log "Starting backup: $DATE"

# ── PostgreSQL 备份 ─────────────────────────────────────
log "Backing up PostgreSQL..."
if check_container "agents-postgres-prod"; then
    docker exec agents-postgres-prod pg_dump \
        -U "${POSTGRES_USER:-postgres}" \
        "${POSTGRES_DB:-agent_memory}" \
        | gzip > "$BACKUP_DIR/postgres/backup_$DATE.sql.gz"

    if [ $? -eq 0 ]; then
        SIZE=$(du -h "$BACKUP_DIR/postgres/backup_$DATE.sql.gz" | cut -f1)
        log "PostgreSQL backup completed: $SIZE"
    else
        log "ERROR: PostgreSQL backup failed"
    fi
fi

# ── Redis 备份 ──────────────────────────────────────────
log "Backing up Redis..."
if check_container "agents-redis-prod"; then
    # 触发 RDB 快照
    docker exec agents-redis-prod redis-cli \
        --no-auth-warning -a "${REDIS_PASSWORD}" SAVE > /dev/null 2>&1

    # 复制 dump.rdb
    docker cp agents-redis-prod:/data/dump.rdb \
        "$BACKUP_DIR/redis/backup_$DATE.rdb"

    if [ $? -eq 0 ]; then
        SIZE=$(du -h "$BACKUP_DIR/redis/backup_$DATE.rdb" | cut -f1)
        log "Redis backup completed: $SIZE"
    else
        log "ERROR: Redis backup failed"
    fi
fi

# ── Milvus 备份（通过 MinIO）───────────────────────────
log "Backing up Milvus..."
if check_container "agents-minio-prod"; then
    MILVUS_BACKUP_DIR="$BACKUP_DIR/milvus/backup_$DATE"
    mkdir -p "$MILVUS_BACKUP_DIR"

    # 配置 MinIO 客户端
    docker exec agents-minio-prod mc alias set myminio \
        http://localhost:9000 \
        "${MINIO_ROOT_USER:-minioadmin}" \
        "${MINIO_ROOT_PASSWORD}" > /dev/null 2>&1

    # 复制 Milvus 数据
    docker exec agents-minio-prod mc cp --recursive \
        myminio/milvus "$MILVUS_BACKUP_DIR/" > /dev/null 2>&1

    if [ $? -eq 0 ]; then
        # 压缩
        tar -czf "$MILVUS_BACKUP_DIR.tar.gz" -C "$BACKUP_DIR/milvus" "backup_$DATE"
        rm -rf "$MILVUS_BACKUP_DIR"
        SIZE=$(du -h "$MILVUS_BACKUP_DIR.tar.gz" | cut -f1)
        log "Milvus backup completed: $SIZE"
    else
        log "ERROR: Milvus backup failed"
    fi
fi

# ── 清理旧备份 ──────────────────────────────────────────
log "Cleaning up old backups (retention: $RETENTION_DAYS days)..."

find "$BACKUP_DIR/postgres" -name "backup_*.sql.gz" -mtime +$RETENTION_DAYS -delete
find "$BACKUP_DIR/redis" -name "backup_*.rdb" -mtime +$RETENTION_DAYS -delete
find "$BACKUP_DIR/milvus" -name "backup_*.tar.gz" -mtime +$RETENTION_DAYS -delete

# ── 备份统计 ────────────────────────────────────────────
TOTAL_SIZE=$(du -sh "$BACKUP_DIR" | cut -f1)
BACKUP_COUNT=$(find "$BACKUP_DIR" -type f | wc -l)

log "Backup completed successfully"
log "Total size: $TOTAL_SIZE, Files: $BACKUP_COUNT"

# ── 可选：上传到远程存储 ────────────────────────────────
# 示例：上传到 S3
# if [ -n "$AWS_S3_BUCKET" ]; then
#     log "Uploading to S3..."
#     aws s3 sync "$BACKUP_DIR" "s3://$AWS_S3_BUCKET/backups/" --delete
# fi

# 示例：上传到阿里云 OSS
# if [ -n "$ALIYUN_OSS_BUCKET" ]; then
#     log "Uploading to OSS..."
#     ossutil cp -r "$BACKUP_DIR" "oss://$ALIYUN_OSS_BUCKET/backups/"
# fi

exit 0
