-- 模型提供方配置表（任务：模型配置入库）
-- 用途：将 LLM / 嵌入 / 重排 三类服务的连接参数（base_url / api_key / model_name）
-- 从 .env 迁移至数据库，支持多配置切换激活；api_key 以 Fernet 对称加密存储。
--
-- 关键约束：
-- 1. (provider_type, name) 唯一，便于按业务命名（如 "硅基流动-生产"）
-- 2. 每个 provider_type 下至多一条 is_active=true（部分唯一索引）
-- 3. enabled=true 的所有记录构成「白名单」（前端可选模型）

CREATE TABLE IF NOT EXISTS model_configs (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    provider_type TEXT NOT NULL CHECK (provider_type IN ('llm', 'embedding', 'reranker')),
    name TEXT NOT NULL,
    base_url TEXT NOT NULL,
    api_key_encrypted TEXT NOT NULL,
    model_name TEXT NOT NULL,
    is_active BOOLEAN NOT NULL DEFAULT false,
    enabled BOOLEAN NOT NULL DEFAULT true,
    remark TEXT,
    created_at TIMESTAMP NOT NULL DEFAULT now(),
    updated_at TIMESTAMP NOT NULL DEFAULT now(),
    UNIQUE (provider_type, name)
);

-- 同 provider_type 下仅允许一条激活记录
CREATE UNIQUE INDEX IF NOT EXISTS idx_model_configs_active_unique
    ON model_configs (provider_type)
    WHERE is_active = true;

CREATE INDEX IF NOT EXISTS idx_model_configs_provider_enabled
    ON model_configs (provider_type, enabled);
