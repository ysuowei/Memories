-- 模型配置增加协议类型字段（openai-兼容 / anthropic-原生）
-- 用途：同一表里同时支持 OpenAI Chat Completions 与 Anthropic Messages API。
--
-- 约束：
-- 1. provider_type='embedding' / 'reranker' 仅允许 api_type='openai'
--    （Anthropic 不提供原生 embeddings / rerank 端点）
-- 2. provider_type='llm' 可选 'openai' | 'anthropic'

ALTER TABLE model_configs
    ADD COLUMN IF NOT EXISTS api_type TEXT NOT NULL DEFAULT 'openai'
        CHECK (api_type IN ('openai', 'anthropic'));

-- 嵌入 / 重排不允许走 anthropic（Anthropic 无原生端点）
DO $$
BEGIN
    IF NOT EXISTS (
        SELECT 1 FROM pg_constraint WHERE conname = 'model_configs_api_type_provider_check'
    ) THEN
        ALTER TABLE model_configs
            ADD CONSTRAINT model_configs_api_type_provider_check
            CHECK (
                provider_type = 'llm'
                OR (provider_type IN ('embedding', 'reranker') AND api_type = 'openai')
            );
    END IF;
END$$;
