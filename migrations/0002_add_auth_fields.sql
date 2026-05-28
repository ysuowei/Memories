-- 任务 3.3.1：为 users 表添加认证字段
-- 执行时机：启动时由 app/shared/migrations.py 自动执行

-- 1. 添加认证字段
ALTER TABLE users ADD COLUMN IF NOT EXISTS password_hash VARCHAR(255);
ALTER TABLE users ADD COLUMN IF NOT EXISTS is_admin BOOLEAN DEFAULT FALSE;

-- 2. 为现有用户生成默认密码（password123）
-- bcrypt hash of "password123": $2b$12$LQv3c1yqBWVHxkd0LHAkCOYz6TtxMQJqhN8/LewY5GyYqVr/qvriu
UPDATE users
SET password_hash = '$2b$12$LQv3c1yqBWVHxkd0LHAkCOYz6TtxMQJqhN8/LewY5GyYqVr/qvriu',
    is_admin = FALSE
WHERE password_hash IS NULL;

-- 3. 设置 NOT NULL 约束
ALTER TABLE users ALTER COLUMN password_hash SET NOT NULL;
ALTER TABLE users ALTER COLUMN is_admin SET NOT NULL;

-- 4. 创建第一个管理员用户（username: admin, password: admin123）
-- bcrypt hash of "admin123": $2b$12$EixZaYVK1fsbw1ZfbX3OXePaWxn96p36WQoeG6Lruj3vjPGga31lW
INSERT INTO users (id, username, password_hash, is_admin, created_at, updated_at)
VALUES (
    gen_random_uuid(),
    'admin',
    '$2b$12$EixZaYVK1fsbw1ZfbX3OXePaWxn96p36WQoeG6Lruj3vjPGga31lW',
    TRUE,
    NOW(),
    NOW()
)
ON CONFLICT (username) DO NOTHING;
