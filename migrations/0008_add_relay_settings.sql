-- 中转接口设置 + API Key 管理
-- API Key 关联 user_id，确保中转产生的记忆归属明确用户

CREATE TABLE IF NOT EXISTS relay_settings (
    key TEXT PRIMARY KEY,
    value JSONB NOT NULL,
    updated_at TIMESTAMP NOT NULL DEFAULT now()
);

INSERT INTO relay_settings (key, value) VALUES
    ('auth_enabled', 'false'),
    ('rag_enabled', 'false'),
    ('ip_whitelist', '[]')
ON CONFLICT (key) DO NOTHING;

CREATE TABLE IF NOT EXISTS relay_api_keys (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    key_hash TEXT NOT NULL UNIQUE,
    key_prefix VARCHAR(12) NOT NULL,
    name VARCHAR(100) NOT NULL DEFAULT '',
    created_at TIMESTAMP NOT NULL DEFAULT now(),
    last_used_at TIMESTAMP,
    enabled BOOLEAN NOT NULL DEFAULT true
);

CREATE INDEX IF NOT EXISTS idx_relay_api_keys_user ON relay_api_keys (user_id);
CREATE INDEX IF NOT EXISTS idx_relay_api_keys_hash ON relay_api_keys (key_hash) WHERE enabled = true;
