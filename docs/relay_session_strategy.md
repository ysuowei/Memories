# 中转接口会话 ID 策略

## 功能概述

中转接口现在支持在**中转设置**中配置默认会话 ID，当客户端未传入 `session_id` 时自动使用该配置。

## 会话 ID 选择策略

| 优先级 | 条件 | 行为 |
|-------|------|------|
| 1 | 客户端传入 `session_id` | 直接使用客户端传入的值 |
| 2 | 配置了 `default_session_id` 且有效 | 使用中转设置中配置的默认会话 |
| 3 | 未配置或配置无效 | 为每个用户自动创建固定默认会话 `[Relay Default]` |

## 接口对比

### `/chat` 接口（原有逻辑，不受影响）
- **没有 session_id**：每次创建新会话
- **有 session_id**：使用传入的会话
- **适用场景**：正常的对话流程

### `/v1/chat/completions` 和 `/v1/messages`（中转接口）
- **没有 session_id**：使用配置的默认会话 ID 或自动创建的固定会话
- **有 session_id**：使用传入的会话
- **适用场景**：外部客户端调用（Cursor、ChatBox、OpenAI SDK 等）

## 配置方式

### 1. 通过前端管理界面

1. 访问 **中转设置** 页面
2. 在 **基础设置** 标签页找到 **默认会话 ID** 配置卡片
3. 输入会话 UUID 或留空使用自动创建的默认会话
4. 点击 **保存** 按钮

![中转设置界面](relay-settings-ui.png)

### 2. 通过 API 配置

```bash
# 获取当前设置
curl -X GET http://localhost:8000/admin/relay-settings \
  -H "Authorization: Bearer <JWT_TOKEN>"

# 设置默认会话 ID
curl -X PUT http://localhost:8000/admin/relay-settings \
  -H "Authorization: Bearer <JWT_TOKEN>" \
  -H "Content-Type: application/json" \
  -d '{
    "default_session_id": "550e8400-e29b-41d4-a716-446655440000"
  }'

# 清空默认会话 ID（使用自动创建的固定会话）
curl -X PUT http://localhost:8000/admin/relay-settings \
  -H "Authorization: Bearer <JWT_TOKEN>" \
  -H "Content-Type: application/json" \
  -d '{
    "default_session_id": null
  }'
```

## 使用示例

### 场景 1：使用配置的默认会话（所有对话在一个会话中累积）

```python
from openai import OpenAI

client = OpenAI(
    base_url="http://localhost:8000/v1",
    api_key="sk-relay-xxx",
)

# 不传 session_id，自动使用配置的默认会话
response = client.chat.completions.create(
    model="Qwen/Qwen2.5-7B-Instruct",
    messages=[
        {"role": "user", "content": "我叫张三"}
    ],
)

# 第二次调用，仍在同一会话中（可以记住上下文）
response = client.chat.completions.create(
    model="Qwen/Qwen2.5-7B-Instruct",
    messages=[
        {"role": "user", "content": "我叫什么名字？"}
    ],
)
# 如果启用了 RAG，AI 会从默认会话的历史记忆中检索到"我叫张三"
```

### 场景 2：指定特定会话（隔离不同主题的对话）

```python
# 工作相关的会话
work_session_id = "550e8400-e29b-41d4-a716-446655440000"

response = client.chat.completions.create(
    model="Qwen/Qwen2.5-7B-Instruct",
    messages=[{"role": "user", "content": "帮我写个 Python 脚本"}],
    extra_body={"session_id": work_session_id},
)

# 生活相关的会话
life_session_id = "660e8400-e29b-41d4-a716-446655440001"

response = client.chat.completions.create(
    model="Qwen/Qwen2.5-7B-Instruct",
    messages=[{"role": "user", "content": "推荐一部电影"}],
    extra_body={"session_id": life_session_id},
)
```

### 场景 3：使用 Anthropic SDK

```python
import anthropic

client = anthropic.Anthropic(
    base_url="http://localhost:8000",
    api_key="sk-relay-xxx",
)

# 不传 session_id，使用默认会话
message = client.messages.create(
    model="claude-sonnet-4-6",
    max_tokens=1024,
    messages=[{"role": "user", "content": "你好"}],
)

# 或指定会话 ID
message = client.messages.create(
    model="claude-sonnet-4-6",
    max_tokens=1024,
    messages=[{"role": "user", "content": "你好"}],
    session_id="your-session-id-here",
)
```

## 数据库变更

### 新增迁移文件

**migrations/0009_add_relay_default_session.sql**

```sql
INSERT INTO relay_settings (key, value) VALUES
    ('default_session_id', 'null')
ON CONFLICT (key) DO NOTHING;
```

### relay_settings 表新增字段

| Key | 类型 | 默认值 | 说明 |
|-----|------|--------|------|
| `default_session_id` | string/null | `null` | 客户端未传 session_id 时使用的默认会话 UUID |

## 代码变更

### 后端

1. **app/modules/relay/settings.py**
   - `get_settings()` 返回结果新增 `default_session_id` 字段
   - `update_settings()` 支持更新 `default_session_id`

2. **app/modules/relay/service.py**
   - 四个端点（`chat_completions`, `chat_completions_stream`, `messages`, `messages_stream`）都支持从设置中读取默认会话 ID
   - 配置无效时回退到自动创建固定默认会话 `[Relay Default]`

3. **app/modules/session/service.py**
   - 新增 `get_or_create_default_session()` 函数，用于创建/复用固定默认会话

### 前端

**admin-web/src/pages/RelaySettings/index.tsx**
- 新增"默认会话 ID"配置卡片
- 支持输入、保存、清空默认会话 ID
- 显示当前配置的会话 ID

## 测试脚本

运行以下脚本测试三种场景：

```bash
python test_relay_session_strategy.py
```

测试覆盖：
1. ✅ 未配置 default_session_id，客户端未传 session_id → 使用自动创建的固定默认会话
2. ✅ 配置了 default_session_id，客户端未传 session_id → 使用配置的会话
3. ✅ 客户端传入 session_id → 直接使用客户端传入的

## 注意事项

1. **配置的会话 ID 必须存在**：如果配置了一个不存在的会话 UUID，会回退到自动创建固定默认会话
2. **用户隔离**：每个用户都有独立的默认会话，配置的 `default_session_id` 对所有用户生效
3. **Redis 缓存**：设置变更后会自动清除缓存，60 秒内生效
4. **记忆归属**：所有通过中转接口产生的记忆都归属到 API Key 对应的用户
5. **原有 /chat 接口不受影响**：仍然保持每次创建新会话的行为

## 常见问题

### Q1: 如何查看当前使用的是哪个会话？

A: 在前端 **会话列表** 页面，标题为 `[Relay Default]` 的会话即为自动创建的固定默认会话。如果配置了自定义会话 ID，可以在中转设置页面查看。

### Q2: 可以为不同用户配置不同的默认会话吗？

A: 当前版本的 `default_session_id` 是全局配置，所有用户共享。如果需要用户级别的配置，建议客户端显式传入 `session_id`。

### Q3: 记忆会写入哪个会话？

A: 优先级同会话 ID 选择策略：
1. 客户端传入的 `session_id`
2. 配置的 `default_session_id`
3. 自动创建的固定默认会话 `[Relay Default]`

### Q4: 清空配置后，已存在的 `[Relay Default]` 会话会被删除吗？

A: 不会。已创建的会话会保留，只是不再作为默认会话使用（除非再次清空配置）。

## 版本历史

- **2026-06-12**: 初始实现，支持在中转设置中配置默认会话 ID
