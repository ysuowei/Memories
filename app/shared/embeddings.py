"""嵌入接口占位。

本轮（任务 2.1）只暴露 embed(text) -> list[float] 接口，返回固定零向量。
任务 2.2.1 时会接入真实的 BGE-m3 模型，本文件届时被实现替换，
调用方（memory/service.py）签名不变。

向量维度与 milvus.VECTOR_DIM 保持一致（1024）。
"""
from __future__ import annotations

from app.shared.milvus import VECTOR_DIM


def embed(text: str) -> list[float]:
    """占位嵌入：返回 1024 维零向量。任务 2.2.1 替换为 BGE-m3。"""
    return [0.0] * VECTOR_DIM


def embed_batch(texts: list[str]) -> list[list[float]]:
    return [embed(t) for t in texts]
