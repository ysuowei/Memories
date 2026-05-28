#!/bin/bash
# 系统状态检查脚本

echo "=========================================="
echo "AI Agent Memory System - 状态检查"
echo "=========================================="
echo ""

# 1. Docker 服务状态
echo "1. Docker 容器状态："
echo "---"
docker ps --format "table {{.Names}}\t{{.Status}}\t{{.Ports}}" 2>/dev/null || echo "❌ Docker 未运行或无容器"
echo ""

# 2. API 服务状态
echo "2. API 服务状态："
echo "---"
if curl -s http://localhost:8000/health > /dev/null 2>&1; then
    echo "✅ API 服务运行正常"
    curl -s http://localhost:8000/health | python -m json.tool 2>/dev/null || echo "响应格式异常"
else
    echo "❌ API 服务未运行（端口 8000）"
fi
echo ""

# 3. PostgreSQL 状态
echo "3. PostgreSQL 状态："
echo "---"
if docker exec agents-postgres-1 pg_isready -U postgres > /dev/null 2>&1; then
    echo "✅ PostgreSQL 运行正常"
else
    echo "❌ PostgreSQL 未就绪"
fi
echo ""

# 4. Milvus 状态
echo "4. Milvus 状态："
echo "---"
if curl -s http://localhost:9091 > /dev/null 2>&1; then
    echo "✅ Milvus Attu 控制台可访问（端口 9091）"
else
    echo "❌ Milvus Attu 控制台不可访问"
fi
echo ""

# 5. Redis 状态
echo "5. Redis 状态："
echo "---"
if docker exec agents-redis-1 redis-cli ping > /dev/null 2>&1; then
    echo "✅ Redis 运行正常"
else
    echo "❌ Redis 未就绪"
fi
echo ""

# 6. 环境配置检查
echo "6. 环境配置检查："
echo "---"
if [ -f .env ]; then
    echo "✅ .env 文件存在"
    if grep -q "EMBEDDING_API_KEY=.*[^[:space:]]" .env 2>/dev/null; then
        echo "✅ EMBEDDING_API_KEY 已配置"
    else
        echo "⚠️  EMBEDDING_API_KEY 未配置或为空"
    fi
else
    echo "❌ .env 文件不存在"
fi
echo ""

echo "=========================================="
echo "检查完成"
echo "=========================================="
