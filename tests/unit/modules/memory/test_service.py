"""memory.service 纯函数测试（重要性评分 + 时间衰减）。"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone

import pytest

from app.modules.memory.service import decayed_importance, score_importance


class TestScoreImportance:
    """重要性评分测试（CLAUDE.md §7.2）。"""

    def test_base_score(self):
        score = score_importance("普通问题", "普通回答", [])
        assert score == 0.5

    def test_directive_phrase_plus_one(self):
        for phrase in ("请记住", "请记下", "牢记", "务必记住", "一定要记住", "帮我记住"):
            score = score_importance(f"{phrase}这个信息", "好的", [])
            assert score >= 1.0, f"phrase={phrase}"

    def test_weak_keyword_plus_point_two(self):
        score = score_importance("记住这个", "好的", [])
        assert score == 0.7  # 0.5 + 0.2

    def test_directive_overrides_weak(self):
        """明确指令命中后不再累加弱关键词。"""
        score = score_importance("请记住这个重要信息", "好的", [])
        assert score == 1.0  # 0.5 + 1.0，不再 +0.2

    def test_entities_gte_three_plus_point_three(self):
        score = score_importance("普通问题", "普通回答", ["张三", "李四", "王五"])
        assert score == 0.8  # 0.5 + 0.3

    def test_strong_emotion_plus_point_two(self):
        score = score_importance("太棒了!!太开心了!", "是的", [])
        assert score == 0.7  # 0.5 + 0.2

    def test_emotion_without_exclamation_not_triggered(self):
        """感叹号不足 2 个不触发情感加分。"""
        score = score_importance("太棒了!", "好的", [])
        assert score == 0.5

    def test_is_pinned_plus_point_five(self):
        score = score_importance("普通问题", "普通回答", [], is_pinned=True)
        assert score == 1.0  # 0.5 + 0.5

    def test_clamped_to_one(self):
        score = score_importance("请记住", "好的", ["A", "B", "C"], is_pinned=True)
        assert score == 1.0  # 0.5 + 1.0 + 0.3 + 0.5 = 2.3 → clamp to 1.0

    def test_clamped_to_zero(self):
        """score_importance 不会产生负分。"""
        score = score_importance("", "", [])
        assert score >= 0.0


class TestDecayedImportance:
    """时间衰减测试（任务 3.4.1）。"""

    def test_no_decay_within_30_days(self):
        now = datetime(2026, 6, 1, tzinfo=timezone.utc)
        created = datetime(2026, 5, 15, tzinfo=timezone.utc)  # 17 days
        assert decayed_importance(0.8, created, now=now) == 0.8

    def test_decay_after_30_days(self):
        now = datetime(2026, 6, 1, tzinfo=timezone.utc)
        created = datetime(2026, 4, 1, tzinfo=timezone.utc)  # 61 days, 31 beyond
        # 0.8 - (61-30)*0.01 = 0.8 - 0.31 = 0.49
        assert decayed_importance(0.8, created, now=now) == 0.49

    def test_decay_floor_zero(self):
        now = datetime(2026, 6, 1, tzinfo=timezone.utc)
        created = datetime(2025, 1, 1, tzinfo=timezone.utc)  # ~516 days
        assert decayed_importance(0.2, created, now=now) == 0.0

    def test_naive_datetime_treated_as_utc(self):
        now = datetime(2026, 6, 1, tzinfo=timezone.utc)
        created = datetime(2026, 4, 1)  # naive, should be treated as UTC
        # 61 days, 31 beyond: 0.8 - 0.31 = 0.49
        assert decayed_importance(0.8, created, now=now) == 0.49
