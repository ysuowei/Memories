# 应用运行时镜像：FastAPI 服务 + scripts/smoke_*.py 执行环境
#
# 第二阶段任务 2.1 验证用：通过 docker-compose run --rm app python scripts/smoke_2_1.py
# 进入容器内端到端跑通"PG 迁移 → Milvus 集合 → memory 双写 → session 详情"流程。
#
# 设计要点：
#   - 源码不在 image 内 COPY，由 docker-compose volumes 挂载（./:/app），改代码即生效。
#   - 仅 requirements.txt 进入镜像层，触发依赖层重建的粒度合理。
#   - 使用清华 pip 镜像源加速国内网络下的 torch / transformers 等大依赖下载。
#   - psycopg2-binary 自带预编译扩展，无需 gcc / libpq-dev。
#   - 安装 curl 仅用于 healthcheck 探活 /health。

FROM python:3.11-slim

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_INDEX_URL=https://pypi.tuna.tsinghua.edu.cn/simple

WORKDIR /app

RUN apt-get update \
 && apt-get install -y --no-install-recommends curl \
 && rm -rf /var/lib/apt/lists/*

COPY app/requirements.txt ./
RUN pip install -r requirements.txt

EXPOSE 8000

CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
