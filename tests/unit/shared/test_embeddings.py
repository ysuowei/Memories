"""embeddings 缓存与批量去重测试（任务 4.1.2）。"""
from __future__ import annotations

from unittest.mock import patch

import pytest

from app.shared import embeddings


@pytest.fixture(autouse=True)
def reset_cache():
    """每个测试用例前清空内存 LRU 与统计。"""
    embeddings._lru.clear()
    embeddings._stats.update({"lru_hit": 0, "redis_hit": 0, "miss": 0})
    yield
    embeddings._lru.clear()


@pytest.fixture
def mock_redis_off():
    """禁用 Redis 缓存（测试纯内存路径）。"""
    with patch.object(embeddings, "_redis_get", return_value=None), \
         patch.object(embeddings, "_redis_put", return_value=None):
        yield


def _fake_post(inputs):
    """模拟远端：返回每条 input 的固定向量（dim 与配置一致）。"""
    return [[float(i) / 1000.0] * embeddings.config.EMBEDDING_DIM for i in range(len(inputs))]


class TestCacheKey:
    def test_same_text_same_key(self):
        k1 = embeddings._cache_key("hello")
        k2 = embeddings._cache_key("hello")
        assert k1 == k2

    def test_different_text_different_key(self):
        assert embeddings._cache_key("a") != embeddings._cache_key("b")

    def test_includes_model(self):
        # 模型变更会导致 key 变化（缓存自动失效）
        key = embeddings._cache_key("hello")
        assert embeddings.config.EMBEDDING_MODEL in key


class TestEmbedCaching:
    def test_cache_hit_skips_remote(self, mock_redis_off):
        with patch.object(embeddings, "_post_embeddings", side_effect=_fake_post) as mock:
            embeddings.embed("hello")
            embeddings.embed("hello")  # 第二次应命中缓存
            assert mock.call_count == 1
        stats = embeddings.get_cache_stats()
        assert stats["lru_hit"] == 1
        assert stats["miss"] == 1

    def test_different_texts_remote_called_each(self, mock_redis_off):
        with patch.object(embeddings, "_post_embeddings", side_effect=_fake_post) as mock:
            embeddings.embed("hello")
            embeddings.embed("world")
            assert mock.call_count == 2


class TestBatchDedup:
    def test_duplicate_inputs_single_call(self, mock_redis_off):
        with patch.object(embeddings, "_post_embeddings", side_effect=_fake_post) as mock:
            results = embeddings.embed_batch(["a", "b", "a", "c", "b"])
            # 5 条输入但只有 3 条 unique
            assert len(results) == 5
            assert mock.call_count == 1
            # 单次调用只发 3 条
            args = mock.call_args[0][0]
            assert sorted(args) == ["a", "b", "c"]

    def test_results_aligned_with_input_order(self, mock_redis_off):
        with patch.object(embeddings, "_post_embeddings", side_effect=_fake_post):
            results = embeddings.embed_batch(["a", "b", "a"])
            # results[0] 与 results[2] 都是 "a" 的向量，应相同
            assert results[0] == results[2]
            assert results[0] != results[1]

    def test_full_cache_hit_no_remote(self, mock_redis_off):
        with patch.object(embeddings, "_post_embeddings", side_effect=_fake_post) as mock:
            embeddings.embed_batch(["a", "b"])
            mock.reset_mock()
            embeddings.embed_batch(["a", "b", "a"])  # 全部命中
            assert mock.call_count == 0


class TestLRUEviction:
    def test_lru_evicts_oldest(self, mock_redis_off):
        original = embeddings._LRU_MAX
        embeddings._LRU_MAX = 3
        try:
            with patch.object(embeddings, "_post_embeddings", side_effect=_fake_post):
                embeddings.embed("a")
                embeddings.embed("b")
                embeddings.embed("c")
                embeddings.embed("d")  # 应淘汰 "a"
                assert len(embeddings._lru) == 3
                # "a" 被淘汰，再次 embed 会 miss
                miss_before = embeddings._stats["miss"]
                embeddings.embed("a")
                assert embeddings._stats["miss"] == miss_before + 1
        finally:
            embeddings._LRU_MAX = original


class TestEmptyInputs:
    def test_empty_string_raises(self):
        with pytest.raises(ValueError):
            embeddings.embed("")

    def test_empty_batch_returns_empty(self):
        assert embeddings.embed_batch([]) == []

    def test_empty_in_batch_raises(self):
        with pytest.raises(ValueError):
            embeddings.embed_batch(["a", "", "c"])
