"""retrieval.filters 纯函数测试（相似度过滤、时间过滤、去重、冲突解决）。"""
from __future__ import annotations

from datetime import datetime, timezone
from uuid import uuid4

import pytest

from app.modules.retrieval import filters
from tests.conftest import make_memory_dict


def _cand(mem_id, score, query="测试问题", response="测试回答", created=None):
    mem = make_memory_dict(
        memory_id=mem_id,
        user_query=query,
        ai_response=response,
        created_at=created or datetime.now(timezone.utc),
    )
    return (mem, score)


class TestFilterByRelevance:
    def test_keeps_high_score(self):
        c = _cand(uuid4(), 0.85)
        result = filters._filter_by_relevance([c], threshold=0.6)
        assert len(result) == 1

    def test_drops_low_score(self):
        c = _cand(uuid4(), 0.5)
        result = filters._filter_by_relevance([c], threshold=0.6)
        assert len(result) == 0

    def test_boundary_at_threshold(self):
        c = _cand(uuid4(), 0.6)
        result = filters._filter_by_relevance([c], threshold=0.6)
        assert len(result) == 1


class TestFilterByTime:
    def test_old_low_relevance_dropped(self):
        old = datetime(2024, 1, 1, tzinfo=timezone.utc)
        c = _cand(uuid4(), 0.7, created=old)
        result = filters._filter_by_time([c], max_age_days=365, old_memory_threshold=0.85)
        assert len(result) == 0

    def test_old_high_relevance_kept(self):
        old = datetime(2024, 1, 1, tzinfo=timezone.utc)
        c = _cand(uuid4(), 0.9, created=old)
        result = filters._filter_by_time([c], max_age_days=365, old_memory_threshold=0.85)
        assert len(result) == 1

    def test_recent_memory_always_kept(self):
        recent = datetime.now(timezone.utc)
        c = _cand(uuid4(), 0.5, created=recent)
        result = filters._filter_by_time([c], max_age_days=365, old_memory_threshold=0.85)
        assert len(result) == 1


class TestExcludeIds:
    def test_excludes_specified_ids(self):
        mid = uuid4()
        c = _cand(mid, 0.9)
        result = filters._filter_exclude_ids([c], exclude_ids={mid})
        assert len(result) == 0

    def test_keeps_other_ids(self):
        mid1, mid2 = uuid4(), uuid4()
        c1 = _cand(mid1, 0.9)
        c2 = _cand(mid2, 0.8)
        result = filters._filter_exclude_ids([c1, c2], exclude_ids={mid1})
        assert len(result) == 1
        assert result[0][0]["id"] == mid2


class TestDeduplicate:
    def test_identical_content_deduped(self):
        mid1, mid2 = uuid4(), uuid4()
        old = datetime(2026, 1, 1, tzinfo=timezone.utc)
        new = datetime(2026, 5, 1, tzinfo=timezone.utc)
        c1 = _cand(mid1, 0.8, query="同样的问题", response="同样的回答", created=old)
        c2 = _cand(mid2, 0.7, query="同样的问题", response="同样的回答", created=new)
        result = filters._deduplicate([c1, c2], threshold=0.9)
        assert len(result) == 1
        assert result[0][0]["id"] == mid2  # 保留较新的

    def test_different_content_kept(self):
        c1 = _cand(uuid4(), 0.8, query="问题A", response="回答A")
        c2 = _cand(uuid4(), 0.7, query="问题B", response="回答B")
        result = filters._deduplicate([c1, c2], threshold=0.9)
        assert len(result) == 2


class TestConflictResolution:
    def test_contradictory_answers_keep_newest(self):
        old = datetime(2026, 1, 1, tzinfo=timezone.utc)
        new = datetime(2026, 5, 1, tzinfo=timezone.utc)
        c1 = _cand(uuid4(), 0.8, query="Python好吗", response="Python很好用", created=old)
        c2 = _cand(uuid4(), 0.7, query="Python好吗", response="Python不是很好用", created=new)
        result = filters._resolve_conflicts([c1, c2])
        assert len(result) == 1
        assert result[0][0]["created_at"] == new

    def test_non_contradictory_kept_both(self):
        c1 = _cand(uuid4(), 0.8, query="Python好吗", response="Python很好用")
        c2 = _cand(uuid4(), 0.7, query="Python好吗", response="Python确实很好用")
        result = filters._resolve_conflicts([c1, c2])
        assert len(result) == 2

    def test_different_questions_kept_all(self):
        c1 = _cand(uuid4(), 0.8, query="Python好吗", response="是的")
        c2 = _cand(uuid4(), 0.7, query="Java好吗", response="不是")
        result = filters._resolve_conflicts([c1, c2])
        assert len(result) == 2
