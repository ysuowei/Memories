# Memories · AI Agent 长期记忆系统

## 产品描述

Memories 是一个面向 AI Agent 的长期记忆与语义检索系统，核心目标是让 AI 在多轮对话、跨会话使用和第三方客户端接入场景中，能够自动沉淀用户历史、检索高相关记忆，并将记忆精准注入 Prompt，从而获得更连续、更个性化、更贴近上下文的回答。

系统内置后端 API、前端管理台、向量检索、短期缓存、模型配置管理和 OpenAI / Anthropic 兼容中转接口，可作为个人 AI 记忆中心、企业内部智能助手底座，或多客户端统一模型中转服务使用。

## 功能描述

Memories 的核心能力围绕“超长期记忆 + 知识图谱 + 大模型 API 中转 + 自定义知识库”构建。

1. **超长期 AI 记忆**：AI 可以持续沉淀长期对话内容，并基于实体、主题、关系构建属于自己的记忆知识图谱，形成可检索、可合并、可优化的记忆管理体系。
2. **大模型 API 中转**：系统提供 OpenAI / Anthropic 兼容接口，在转发大模型请求的同时，可将交互内容自动写入记忆系统，逐步构建专属记忆知识库。
3. **自定义知识记忆库**：支持导入、设计和维护自己的知识记忆库，让 AI 不只依赖对话历史，也能使用用户主动整理的知识资料。
4. **理论无上限超长期记忆**：通过活跃记忆与超长期归档记忆分层管理，兼顾高频检索效率与长期知识沉淀，支持持续扩展的记忆规模。

Memories 会在用户与 AI 对话时自动完成以下流程：

```text
用户提问
  ↓
检索历史记忆：Redis 短期缓存 + Milvus 向量召回 + Reranker 精排
  ↓
构建增强 Prompt：注入高相关历史上下文
  ↓
调用 LLM 生成回答：支持同步与流式输出
  ↓
写回新记忆：PostgreSQL + Milvus + Redis
```

系统同时提供可视化管理后台，支持用户、会话、记忆、模型配置和中转 API Key 管理。模型连接信息不再依赖运行时环境变量，而是支持入库管理、多配置切换和密钥加密存储。

第三方客户端可以通过 OpenAI / Anthropic 兼容接口接入：

- OpenAI Chat Completions：`/v1/chat/completions`
- Anthropic Messages：`/v1/messages`
- 模型列表：`/v1/models`

## 核心特性

- **超长期记忆体系**：自动沉淀用户输入、AI 回复、摘要、实体、主题和重要性评分，形成可持续扩展的长期记忆。
- **活跃记忆 + 归档记忆**：将高频使用内容保留为活跃记忆，将低频历史内容归档为超长期记忆，在效率和容量之间取得平衡。
- **AI 自建知识图谱**：基于实体、主题和关系组织记忆，让 AI 逐步形成属于自己的知识结构。
- **记忆合并与优化**：支持记忆去重、冲突处理、合并优化和重要性管理，减少重复记忆和过期信息干扰。
- **高相关语义检索**：结合 Milvus 向量召回、Reranker 精排、时间衰减、去重和冲突过滤，提升记忆命中质量。
- **Prompt 精准增强**：将历史记忆按相关性注入当前对话上下文，让 AI 能引用用户过去的信息。
- **大模型 API 中转**：提供 OpenAI / Anthropic 协议兼容端点，可接入第三方客户端或 SDK，并在中转过程中构建记忆知识库。
- **自定义知识库导入**：支持导入、设计和维护专属知识记忆库，让 AI 使用用户主动整理的知识资料。
- **多用户数据隔离**：基于 JWT 身份识别，所有会话、记忆和检索结果均按用户隔离。
- **模型配置入库**：LLM、Embedding、Reranker 的 base URL、API Key、模型名称支持后台配置和激活切换。
- **密钥安全存储**：模型 API Key 使用 Fernet 加密，中转 API Key 仅保存 SHA-256 哈希。
- **可视化管理后台**：支持会话管理、记忆检索、批量操作、知识图谱、模型配置和中转设置。
- **Docker 一键部署**：内置 FastAPI、React、PostgreSQL、Redis、Milvus、etcd、MinIO、Nginx 完整服务栈。

## 快速开始

### 1. 克隆项目

```bash
git clone https://github.com/ysuowei/Memories.git
cd Memories
```

### 2. 一键启动

```bash
docker-compose up -d
```

首次启动会自动拉取依赖镜像、构建后端和前端服务，并初始化数据库迁移。

### 3. 访问系统

服务启动后访问：

- 管理后台：http://localhost:3000
- 后端服务：http://localhost:8000
- 健康检查：http://localhost:8000/health
- API 文档：http://localhost:8000/docs

### 4. 登录后台

默认管理员账号：

```text
用户名：admin
密码：admin123
```

也可以通过接口获取 JWT：

```bash
curl -X POST http://localhost:8000/auth/login \
  -H "Content-Type: application/json" \
  -d '{"username": "admin", "password": "admin123"}'
```

### 5. 更新代码后重建

如果修改了代码或需要重新构建镜像，可按需执行：

```bash
# 重建后端
docker-compose build app --no-cache && docker-compose up -d app

# 重建前端
docker-compose build admin-web --no-cache && docker-compose up -d admin-web
```

### 6. 常用运维命令

```bash
# 查看容器状态
docker-compose ps

# 查看后端日志
docker logs agents-app --tail 50

# 查看前端日志
docker logs agent-admin-web --tail 50

# 停止服务
docker-compose down
```

### 7. 本地开发

后端：

```bash
pip install -r app/requirements.txt
uvicorn app.main:app --host 0.0.0.0 --port 8000
```

前端：

```bash
cd admin-web
npm install
npm run dev
npm run build
```

## License

本项目基于 [MIT License](LICENSE) 开源，允许自由使用、复制、修改、分发和商用，但需保留原始版权声明和许可证文本。
