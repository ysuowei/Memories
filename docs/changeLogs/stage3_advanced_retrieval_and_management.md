# 第三阶段变更日志

**阶段名称**：高级检索与管理  
**完成时间**：2026-05-28  
**执行批次**：4 批（共 12 个子任务）

---

## 概述

第三阶段在第二阶段（核心功能开发）的基础上，完成了高级检索优化、记忆管理 API、认证与权限控制、定时任务等功能，使系统具备完整的生产级能力。

---

## 第 1 批任务（缓存与检索优化）

### 3.1.1 Redis 短期记忆缓存

**目标**：引入 Redis 缓存最近 N 条记忆，减少重复检索开销。

**实现内容**：
- 新增 `app/modules/memory/cache.py`（Redis 缓存操作）
- 扩展 `app/modules/memory/service.py`（save_memory 完成后推送到 Redis）
- 扩展 `app/modules/retrieval/pipeline.py`（检索前先查 Redis 缓存）
- 配置项：`REDIS_CACHE_TTL`（默认 3600 秒）、`REDIS_CACHE_MAX_ITEMS`（默认 10 条）

**数据库变更**：无

**API 变更**：无（内部优化）

**验证脚本**：`scripts/smoke_3_1.py`

---

### 3.4.1 时间过滤

**目标**：检索时应用时间衰减，降低旧记忆的权重。

**实现内容**：
- 扩展 `app/modules/memory/service.py`（新增 `decayed_importance()` 函数）
- 扩展 `app/modules/retrieval/pipeline.py`（final_score = relevance × decayed_importance）
- 配置项：`RETRIEVAL_TIME_DECAY_DAYS`（默认 365 天）、`RETRIEVAL_OLD_MEMORY_THRESHOLD`（默认 0.85）

**数据库变更**：无

**API 变更**：无（内部优化）

**验证脚本**：`scripts/smoke_3_1.py`

---

### 3.4.2 去重逻辑

**目标**：检索结果中过滤高度相似的记忆，避免冗余。

**实现内容**：
- 扩展 `app/modules/retrieval/filters.py`（新增 `deduplicate()` 函数）
- 扩展 `app/modules/retrieval/pipeline.py`（应用去重逻辑）
- 配置项：`RETRIEVAL_DEDUP_THRESHOLD`（默认 0.9）

**数据库变更**：无

**API 变更**：无（内部优化）

**验证脚本**：`scripts/smoke_3_1.py`

---

### 3.4.3 冲突解决

**目标**：检索结果中识别矛盾信息，优先返回最新记忆。

**实现内容**：
- 扩展 `app/modules/retrieval/filters.py`（新增 `resolve_conflicts()` 函数）
- 扩展 `app/modules/retrieval/pipeline.py`（应用冲突解决逻辑）

**数据库变更**：无

**API 变更**：无（内部优化）

**验证脚本**：`scripts/smoke_3_1.py`

---

## 第 2 批任务（记忆管理 API）

### 3.2.1 记忆 CRUD API

**目标**：提供记忆的查询、更新、删除接口（不提供创建，记忆只能通过对话产生）。

**实现内容**：
- 新增 `app/modules/memory/router.py`（HTTP 路由定义）
- 扩展 `app/modules/memory/schemas.py`（MemoryUpdate / MemoryListQuery / MemoryListResponse）
- 扩展 `app/modules/memory/repository.py`（get_by_id / list_by_user / update_by_id / delete_by_id / delete_vector）
- 扩展 `app/modules/memory/service.py`（get_memory / list_memories / update_memory / delete_memory）
- 修改 `app/main.py`（注册 /memories 路由）

**数据库变更**：无

**API 变更**：
- 新增 `GET /memories`（列表查询，支持分页 + 过滤）
- 新增 `GET /memories/{id}`（详情查询）
- 新增 `PUT /memories/{id}`（更新，仅允许修改 importance_score / is_pinned）
- 新增 `DELETE /memories/{id}`（删除，PG + Milvus + Redis）

**临时认证方案**：通过 Header `X-User-ID` 传递用户 ID（第 3 批任务引入 JWT 后替换）

**验证脚本**：`scripts/smoke_3_2.py`

---

### 3.2.2 记忆搜索与过滤

**目标**：支持按时间范围、重要性、关键词、会话等条件过滤记忆。

**实现内容**：
- 已合并到 `GET /memories` 接口的查询参数
- 支持过滤：session_id / start_date / end_date / min_importance / keyword
- 关键词搜索使用 PostgreSQL ILIKE（全文匹配 user_query / ai_response）

**数据库变更**：无

**API 变更**：无（扩展 GET /memories 的查询参数）

**验证脚本**：`scripts/smoke_3_2.py`

---

### 3.2.3 记忆导出

**目标**：导出用户的全部或部分记忆为 JSON/CSV 格式。

**实现内容**：
- 扩展 `app/modules/memory/router.py`（新增 GET /memories/export）
- 支持格式：JSON（默认）/ CSV
- 支持与列表相同的过滤参数
- 文件名包含时间戳（memories_YYYYMMDD_HHMMSS.{format}）

**数据库变更**：无

**API 变更**：
- 新增 `GET /memories/export`（导出记忆）

**验证脚本**：`scripts/smoke_3_2.py`

---

## 第 3 批任务（认证与隔离）

### 3.3.1 JWT 认证中间件

**目标**：引入 JWT（JSON Web Token）认证机制，替换临时的 `X-User-ID` Header 方案。

**实现内容**：
- 新增 `migrations/0002_add_auth_fields.sql`（为 users 表添加 password_hash / is_admin 字段）
- 新增 `app/modules/auth/` 模块（schemas / security / dependencies / router）
- 新增 `POST /auth/login` 接口（用户登录，返回 JWT token）
- 依赖注入：`get_current_user()` / `get_current_admin()`
- JWT 配置：30 天有效期，HS256 算法
- 默认管理员账号：username=`admin`, password=`admin123`
- 现有用户默认密码：`password123`

**数据库变更**：
- `users` 表新增字段：
  - `password_hash` VARCHAR(255) NOT NULL — bcrypt 密码哈希
  - `is_admin` BOOLEAN NOT NULL DEFAULT FALSE — 管理员标记

**API 变更**：
- 新增 `POST /auth/login`（用户登录）

**依赖变更**：
- 新增 `python-jose[cryptography]==3.3.0`
- 新增 `passlib[bcrypt]==1.7.4`

**配置变更**：
- 新增 `JWT_SECRET_KEY`（默认 dev-secret-key-change-in-production）
- 新增 `JWT_ALGORITHM`（默认 HS256）
- 新增 `JWT_EXPIRE_DAYS`（默认 30）

**验证脚本**：`scripts/smoke_3_3.py`

---

### 3.3.2 用户数据隔离强化

**目标**：确保所有接口都从 JWT token 中提取 `user_id`，禁止通过请求参数传递。

**实现内容**：
- 改造 `app/modules/session/router.py`（使用 `Depends(get_current_user)`）
- 改造 `app/modules/chat/router.py` + `schemas.py`（移除 `user_id` 字段）
- 改造 `app/modules/chat/service.py` + `chain.py`（接受 `user_id` 参数）
- 改造 `app/modules/memory/router.py`（移除 `X-User-ID` Header）

**数据库变更**：无

**API 变更**：
- 所有受保护接口需要携带 `Authorization: Bearer <token>` Header
- 不再接受 `X-User-ID` Header 或请求体中的 `user_id` 字段

**验证脚本**：`scripts/smoke_3_3.py`

---

### 3.3.3 管理员接口

**目标**：提供管理员专用接口，支持跨用户查询、删除、统计。

**实现内容**：
- 新增 `app/modules/admin/` 模块（schemas / router）
- 扩展 `app/modules/session/repository.py`（list_users / create_user / delete_user / get_stats）
- 新增接口：
  - `GET /admin/users` — 用户列表
  - `POST /admin/users` — 创建用户
  - `DELETE /admin/users/{id}` — 删除用户（级联删除会话和记忆）
  - `GET /admin/stats` — 统计信息（用户数 / 会话数 / 记忆数 / 7 天活跃用户）
  - `GET /admin/memories` — 全局记忆查询（需指定 user_id）
- 权限验证：使用 `Depends(get_current_admin)`

**数据库变更**：无

**API 变更**：
- 新增 `GET /admin/users`（用户列表）
- 新增 `POST /admin/users`（创建用户）
- 新增 `DELETE /admin/users/{id}`（删除用户）
- 新增 `GET /admin/stats`（统计信息）
- 新增 `GET /admin/memories`（全局记忆查询）

**验证脚本**：`scripts/smoke_3_3.py`

---

## 第 4 批任务（定时任务）

### 3.1.2 定时归档任务

**目标**：提供手动触发的归档接口，归档低重要性且超过 1 年的记忆。

**实现内容**：
- 新增 `migrations/0003_add_archived_field.sql`（为 memories 表添加 is_archived 字段）
- 扩展 `app/modules/memory/repository.py`（archive_old_memories）
- 扩展 `app/modules/memory/service.py`（archive_memories）
- 扩展 `app/modules/admin/schemas.py`（ArchiveResponse）
- 扩展 `app/modules/admin/router.py`（POST /admin/archive）
- 修改检索逻辑：`get_many()` 自动过滤 `is_archived=true` 的记忆

**数据库变更**：
- `memories` 表新增字段：
  - `is_archived` BOOLEAN NOT NULL DEFAULT FALSE — 归档标记
- 新增索引：`idx_memories_archived_created` (is_archived, created_at, importance_score)

**API 变更**：
- 新增 `POST /admin/archive`（手动触发归档任务）
  - Query 参数：`dry_run`（预览）、`importance_threshold`（默认 0.3）、`age_days`（默认 365）

**归档策略**：
- 标记 `is_archived=true`，检索时自动过滤
- 归档后的记忆仍可通过 `GET /memories/{id}` 查询

**验证脚本**：`scripts/smoke_3_1_2_3.py`

---

### 3.1.3 记忆提炼任务

**目标**：提供手动触发的提炼接口，合并同会话的多条记忆生成精炼摘要。

**实现内容**：
- 扩展 `app/modules/memory/repository.py`（get_sessions_for_refine / get_session_memories）
- 扩展 `app/modules/memory/service.py`（refine_session_memories）
- 扩展 `app/modules/admin/schemas.py`（RefineResponse）
- 扩展 `app/modules/admin/router.py`（POST /admin/refine）

**数据库变更**：无

**API 变更**：
- 新增 `POST /admin/refine`（手动触发提炼任务）
  - Query 参数：`session_id`（可选，指定会话）、`dry_run`（预览）、`limit`（最多处理会话数，默认 10）

**提炼策略**：
- 按 session_id 分组，调用 LLM 生成摘要
- 提炼条件：会话记忆数 ≥ 5 条且最后更新 > 7 天
- 生成新记忆：`user_query="【会话提炼】"`，`importance_score=0.8`

**验证脚本**：`scripts/smoke_3_1_2_3.py`

---

## 改动文件汇总

### 新增文件
- `migrations/0002_add_auth_fields.sql`
- `migrations/0003_add_archived_field.sql`
- `app/modules/auth/__init__.py`
- `app/modules/auth/schemas.py`
- `app/modules/auth/security.py`
- `app/modules/auth/dependencies.py`
- `app/modules/auth/router.py`
- `app/modules/admin/__init__.py`
- `app/modules/admin/schemas.py`
- `app/modules/admin/router.py`
- `app/modules/memory/cache.py`
- `app/modules/memory/router.py`
- `scripts/smoke_3_1.py`
- `scripts/smoke_3_2.py`
- `scripts/smoke_3_3.py`
- `scripts/smoke_3_1_2_3.py`

### 修改文件
- `app/requirements.txt`（新增 python-jose / passlib）
- `.env.example`（新增 JWT 配置 / Redis 缓存配置 / 检索过滤配置）
- `app/shared/config.py`（新增 JWT 配置 / Redis 缓存配置 / 检索过滤配置）
- `app/modules/memory/schemas.py`（新增 MemoryUpdate / MemoryListQuery / MemoryListResponse）
- `app/modules/memory/repository.py`（新增多个函数）
- `app/modules/memory/service.py`（新增多个函数）
- `app/modules/session/repository.py`（新增用户管理函数）
- `app/modules/session/router.py`（改用 JWT 认证）
- `app/modules/chat/schemas.py`（移除 user_id 字段）
- `app/modules/chat/router.py`（改用 JWT 认证）
- `app/modules/chat/service.py`（接受 user_id 参数）
- `app/modules/chat/chain.py`（接受 user_id 参数）
- `app/modules/retrieval/pipeline.py`（新增 Redis 缓存 / 时间衰减 / 去重 / 冲突解决）
- `app/modules/retrieval/filters.py`（新增去重 / 冲突解决函数）
- `app/main.py`（注册 auth / memory / admin 路由）

---

## 配置变更汇总

### 新增配置项（.env.example）

```bash
# ── Redis 缓存 ──────────────────────────────────────────
REDIS_CACHE_TTL=3600
REDIS_CACHE_MAX_ITEMS=10

# ── 高级检索过滤 ──────────────────────────────────────────
RETRIEVAL_TIME_DECAY_DAYS=365
RETRIEVAL_OLD_MEMORY_THRESHOLD=0.85
RETRIEVAL_DEDUP_THRESHOLD=0.9

# ── JWT 认证 ──────────────────────────────────────────────
JWT_SECRET_KEY=your-secret-key-change-in-production-min-32-chars
JWT_ALGORITHM=HS256
JWT_EXPIRE_DAYS=30
```

---

## 依赖变更汇总

### 新增依赖（app/requirements.txt）

```
python-jose[cryptography]==3.3.0
passlib[bcrypt]==1.7.4
```

---

## 数据库变更汇总

### 0002_add_auth_fields.sql
- `users` 表新增 `password_hash` VARCHAR(255) NOT NULL
- `users` 表新增 `is_admin` BOOLEAN NOT NULL DEFAULT FALSE
- 为现有用户生成默认密码（password123）
- 创建默认管理员账号（username: admin, password: admin123）

### 0003_add_archived_field.sql
- `memories` 表新增 `is_archived` BOOLEAN NOT NULL DEFAULT FALSE
- 创建索引 `idx_memories_archived_created`

---

## API 变更汇总

### 新增接口

**认证模块（/auth）**：
- `POST /auth/login` — 用户登录，返回 JWT token

**记忆管理模块（/memories）**：
- `GET /memories` — 记忆列表（分页 + 过滤）
- `GET /memories/{id}` — 记忆详情
- `PUT /memories/{id}` — 更新记忆（仅 importance_score / is_pinned）
- `DELETE /memories/{id}` — 删除记忆
- `GET /memories/export` — 导出记忆（JSON / CSV）

**管理员模块（/admin）**：
- `GET /admin/users` — 用户列表
- `POST /admin/users` — 创建用户
- `DELETE /admin/users/{id}` — 删除用户
- `GET /admin/stats` — 统计信息
- `GET /admin/memories` — 全局记忆查询
- `POST /admin/archive` — 归档低重要性记忆
- `POST /admin/refine` — 提炼会话记忆

### 修改接口

**所有受保护接口**：
- 改为从 JWT token 中提取 `user_id`
- 需要携带 `Authorization: Bearer <token>` Header
- 不再接受 `X-User-ID` Header 或请求体中的 `user_id` 字段

---

## 验证脚本汇总

- `scripts/smoke_3_1.py` — 验证缓存 / 时间过滤 / 去重 / 冲突解决
- `scripts/smoke_3_2.py` — 验证记忆 CRUD / 搜索过滤 / 导出
- `scripts/smoke_3_3.py` — 验证 JWT 认证 / 数据隔离 / 管理员接口
- `scripts/smoke_3_1_2_3.py` — 验证归档任务 / 提炼任务

---

## 已知问题与限制

1. **JWT 认证**：
   - token 长期有效（30 天），无刷新机制
   - 无 token 黑名单，无法主动撤销
   - 生产环境需修改 `JWT_SECRET_KEY` 为强随机密钥

2. **定时任务**：
   - 当前为手动触发接口，非真正的定时任务
   - 后续可引入 APScheduler 或外部 cron

3. **管理员接口**：
   - `GET /admin/memories` 全局查询未完整实现（需指定 user_id）

4. **归档与提炼**：
   - 归档后的记忆无法恢复（需手动修改数据库）
   - 提炼任务失败时仅记录日志，不重试

---

## 下一步计划

第三阶段已全部完成，建议进入：
- **第四阶段**：可观测性与优化（监控 / 日志 / 性能优化）
- **第五阶段**：部署上线（Docker / CI/CD / 生产配置）

---

**变更日志编写人**：Claude (Opus 4.7)  
**变更日志编写时间**：2026-05-28
