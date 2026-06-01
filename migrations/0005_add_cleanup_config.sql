-- 用户记忆清理配置表
CREATE TABLE IF NOT EXISTS user_memory_config (
    user_id UUID PRIMARY KEY REFERENCES users(id) ON DELETE CASCADE,
    auto_archive_enabled BOOLEAN NOT NULL DEFAULT false,
    importance_threshold REAL NOT NULL DEFAULT 0.3,
    age_days INTEGER NOT NULL DEFAULT 365,
    updated_at TIMESTAMP NOT NULL DEFAULT now()
);
