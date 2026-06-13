-- 为中转接口添加默认会话 ID 配置
-- 当客户端未传 session_id 时，使用此默认值（为空则每次创建新会话）

INSERT INTO relay_settings (key, value) VALUES
    ('default_session_id', 'null')
ON CONFLICT (key) DO NOTHING;
