#!/usr/bin/env bash
# 任务 1.2.2：服务可用性验证
# 用法（Git Bash / WSL / Linux）：bash scripts/verify_services.sh
# 仅探测已启动的服务是否响应，不会启动服务。

set -u

PASS=0
FAIL=0

check() {
  local label="$1"
  shift
  if "$@" >/dev/null 2>&1; then
    echo "  [OK]   $label"
    PASS=$((PASS + 1))
  else
    echo "  [FAIL] $label"
    FAIL=$((FAIL + 1))
  fi
}

echo "== 服务可用性验证 =="
check "Milvus     (http://localhost:9091/healthz)"  curl -fsS http://localhost:9091/healthz
check "PostgreSQL (localhost:5432)"                 bash -c 'echo > /dev/tcp/localhost/5432'
check "Redis      (localhost:6379)"                 bash -c 'echo > /dev/tcp/localhost/6379'
check "Ollama     (http://localhost:11434/api/tags)" curl -fsS http://localhost:11434/api/tags
echo
echo "通过: $PASS    失败: $FAIL"

[ "$FAIL" -eq 0 ]
