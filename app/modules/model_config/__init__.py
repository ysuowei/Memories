"""模型配置模块：将 LLM / 嵌入 / 重排 三类服务的连接参数从 .env 迁移至数据库。

- 多配置：每个 provider_type 可有多条记录，通过 is_active 切换
- api_key 加密：Fernet 对称加密，密钥来源 .env MODEL_CONFIG_SECRET_KEY
- enabled 白名单：列表中 enabled=true 的所有记录构成前端可选模型
- Redis 缓存激活配置：TTL 60s，写后立即失效
"""
