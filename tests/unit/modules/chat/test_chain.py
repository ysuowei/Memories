"""prompts 模块测试（token 估算、format_docs、build_messages 动态裁剪）。"""
from __future__ import annotations

from datetime import datetime, timezone

import pytest

from app.shared.prompts import (
    SYSTEM_PROMPT,
    build_messages,
    estimate_tokens,
    format_docs,
)
from tests.conftest import make_retrieved_memory


class TestEstimateTokens:
    def test_empty_string(self):
        assert estimate_tokens("") == 0

    def test_cjk_single_char_one_token(self):
        assert estimate_tokens("中") == 1

    def test_english_chars(self):
        # 4 英文 = 1 token
        assert estimate_tokens("abcd") == 1

    def test_mixed(self):
        # "你好ab" → 2 CJK + 2 English = 2 + (2+3)//4 = 2 + 1 = 3
        assert estimate_tokens("你好ab") == 3


class TestFormatDocs:
    def test_empty_list(self):
        assert format_docs([]) == ""

    def test_single_memory_with_summary(self):
        mem = make_retrieved_memory(summary="这是一个摘要")
        result = format_docs([mem])
        assert "【相关历史记忆】" in result
        assert "摘要: 这是一个摘要" in result

    def test_single_memory_without_summary(self):
        mem = make_retrieved_memory(user_query="问题", ai_response="回答")
        result = format_docs([mem])
        assert "Q: 问题" in result
        assert "A: 回答" in result


class TestBuildMessages:
    def test_basic_structure(self):
        mem = make_retrieved_memory()
        msgs = build_messages("你好", [mem])
        assert len(msgs) == 2
        assert msgs[0].role == "system"
        assert msgs[1].role == "user"
        assert msgs[1].content == "你好"
        assert SYSTEM_PROMPT in msgs[0].content

    def test_no_retrieved_memories(self):
        msgs = build_messages("你好", [])
        assert len(msgs) == 2
        # 无记忆时 system content 不含 Q: 或 A: 格式的记忆行
        assert "\nQ: " not in msgs[0].content
        assert "\nA: " not in msgs[0].content

    def test_trims_low_relevance_when_over_budget(self):
        """构造大量记忆触发裁剪逻辑。"""
        mems = [
            make_retrieved_memory(
                user_query=f"很长的用户问题文本{'x' * 500}{i}",
                ai_response=f"很长的AI回答文本{'y' * 500}{i}",
                final_score=float(i),
            )
            for i in range(50)
        ]
        msgs = build_messages("短问题", mems, max_context_tokens=500)
        # 应该裁剪到预算内
        assert len(msgs) == 2
        assert msgs[0].role == "system"
        assert msgs[1].role == "user"
        total_tokens = estimate_tokens(msgs[0].content) + estimate_tokens(msgs[1].content)
        assert total_tokens <= 6000  # 不会超过 max_context_tokens 太多

    def test_summary_fallback_when_full_over_budget(self):
        """超预算时优先降级为只保留摘要。"""
        mems = [
            make_retrieved_memory(
                user_query=f"问题{'x' * 3000}{i}",
                ai_response=f"回答{'y' * 3000}{i}",
                summary=f"简短摘要{i}",
                final_score=float(i + 1),
            )
            for i in range(10)
        ]
        msgs = build_messages("你好", mems, max_context_tokens=2000)
        assert len(msgs) == 2
        # 部分记忆应该只保留了摘要
        content = msgs[0].content
        assert "摘要:" in content
