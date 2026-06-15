-- migrations/0010_add_canonical_entities.sql
-- 知识图谱深化（实体消歧归一）：在 memories.entities/topics（surface 字符串）之上
-- 叠加“规范实体层”，不改动 memories 表本身，零数据迁移风险。
-- 幂等：全部 IF NOT EXISTS；lifespan 启动时自动执行。

-- 规范实体（用户隔离）：归并后的唯一实体
CREATE TABLE IF NOT EXISTS canonical_entities (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    canonical_name TEXT NOT NULL,                       -- 规范显示名（取首个/最高频 surface）
    norm_key TEXT NOT NULL,                             -- 归一化匹配键（保守规则产出）
    entity_type TEXT NOT NULL DEFAULT 'unknown',        -- person/place/org/product/term/topic/unknown
    aliases TEXT[] NOT NULL DEFAULT '{}',               -- 已归并的别名（surface 集合）
    mention_count INTEGER NOT NULL DEFAULT 0,           -- 累计提及次数
    created_at TIMESTAMP NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMP NOT NULL DEFAULT NOW(),
    UNIQUE (user_id, norm_key)
);

CREATE INDEX IF NOT EXISTS idx_canon_user
    ON canonical_entities (user_id);

CREATE INDEX IF NOT EXISTS idx_canon_user_count
    ON canonical_entities (user_id, mention_count DESC);

-- surface → canonical 映射：O(1) 查找 + 别名溯源
CREATE TABLE IF NOT EXISTS entity_surface_map (
    user_id UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    surface TEXT NOT NULL,                              -- 原始字符串（memories 里的 entity/topic）
    canonical_id UUID NOT NULL REFERENCES canonical_entities(id) ON DELETE CASCADE,
    PRIMARY KEY (user_id, surface)
);

CREATE INDEX IF NOT EXISTS idx_surface_map_canonical
    ON entity_surface_map (canonical_id);

-- 合并建议（离线相似度扫描产出，需人工确认才执行合并）
CREATE TABLE IF NOT EXISTS entity_merge_suggestions (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    left_id UUID NOT NULL REFERENCES canonical_entities(id) ON DELETE CASCADE,
    right_id UUID NOT NULL REFERENCES canonical_entities(id) ON DELETE CASCADE,
    reason TEXT NOT NULL DEFAULT 'similarity',          -- substring / similarity
    score REAL NOT NULL DEFAULT 0.0,                    -- 相似度分数 [0,1]
    status TEXT NOT NULL DEFAULT 'pending',             -- pending / accepted / rejected
    created_at TIMESTAMP NOT NULL DEFAULT NOW(),
    UNIQUE (user_id, left_id, right_id)
);

CREATE INDEX IF NOT EXISTS idx_merge_sug_user_status
    ON entity_merge_suggestions (user_id, status);
