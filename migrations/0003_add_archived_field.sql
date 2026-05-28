-- 任务 3.1.2：为 memories 表添加归档字段
-- 执行时机：启动时由 app/shared/migrations.py 自动执行

-- 1. 添加归档字段
ALTER TABLE memories ADD COLUMN IF NOT EXISTS is_archived BOOLEAN DEFAULT FALSE;

-- 2. 设置 NOT NULL 约束
ALTER TABLE memories ALTER COLUMN is_archived SET NOT NULL;

-- 3. 创建索引（加速归档查询）
CREATE INDEX IF NOT EXISTS idx_memories_archived_created
ON memories(is_archived, created_at, importance_score);
