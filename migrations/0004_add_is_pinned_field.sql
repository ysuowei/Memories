-- 任务 3.2.1：为 memories 表添加 is_pinned 字段（原为 API 层虚拟字段，现落地到 DB）
-- 执行时机：启动时由 app/shared/migrations.py 自动执行

ALTER TABLE memories ADD COLUMN IF NOT EXISTS is_pinned BOOLEAN DEFAULT FALSE;
ALTER TABLE memories ALTER COLUMN is_pinned SET NOT NULL;
