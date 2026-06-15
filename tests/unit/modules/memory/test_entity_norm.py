"""entity_norm.norm_key 纯函数测试（实体归一化键）。"""
from __future__ import annotations

from app.modules.memory.entity_norm import norm_key


class TestNormKey:
    """归一化匹配键：保守策略，去空白/全角/大小写/装饰标点，不做语义截断。"""

    def test_empty(self):
        assert norm_key("") == ""
        assert norm_key("   ") == ""

    def test_trim_and_fold_whitespace(self):
        assert norm_key("  机器  学习  ") == "机器 学习"

    def test_english_lowercase(self):
        assert norm_key("Python") == "python"
        assert norm_key("FastAPI") == "fastapi"

    def test_fullwidth_to_halfwidth(self):
        # 全角字母数字经 NFKC 归一到半角
        assert norm_key("ＰｙｔｈｏＮ") == "python"

    def test_strip_edge_punctuation(self):
        assert norm_key("“北京”") == "北京"
        assert norm_key("机器学习。") == "机器学习"
        assert norm_key("(React)") == "react"

    def test_keep_internal_punctuation(self):
        # 术语字符（+ . - #）保留，避免破坏 C++ / .NET / Vue-3
        assert norm_key("C++") == "c++"
        assert norm_key(".NET") == ".net"
        assert norm_key("Vue-3") == "vue-3"

    def test_same_surface_variants_collapse(self):
        # 不同写法归一到同一键
        assert norm_key("北京 ") == norm_key("北京")
        assert norm_key("Vue.js") == norm_key("vue.js")

    def test_no_semantic_truncation(self):
        # 保守：不截断，“北京”与“北京市”是不同键（交给相似度建议）
        assert norm_key("北京") != norm_key("北京市")
