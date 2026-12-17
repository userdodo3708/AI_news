"""去重工具：SimHash 近重复（L3）与多 chunk 向量相似度（L4）。

- SimHash：小写英文/数字词 + 单个汉字（对中文按字切分，避免依赖分词器）；
  blake2b(8 字节) 保证跨进程稳定，海明距离阈值默认 ≤ 3（见 settings.simhash_max_distance）。
- L4：`multi_chunk_similarity` 同时给出「所有 chunk 两两最大相似度」与「文章质心相似度」，
  供 Analyst 判重与评估/阈值校准共用（TD-D01）。
"""

from __future__ import annotations

import hashlib
import math
import re
from collections.abc import Sequence

TOKEN_RE = re.compile(r"[a-z0-9]+|[一-鿿]")
MASK64 = (1 << 64) - 1
SIGN64 = 1 << 63


def _token_hash(token: str) -> int:
    return int.from_bytes(hashlib.blake2b(token.encode("utf-8"), digest_size=8).digest(), "big")


def simhash64(text: str) -> int:
    """返回无符号 64 位 SimHash；空文本返回 0。"""
    tokens = TOKEN_RE.findall((text or "").lower())
    if not tokens:
        return 0
    vector = [0] * 64
    for token in tokens:
        h = _token_hash(token)
        for bit in range(64):
            vector[bit] += 1 if (h >> bit) & 1 else -1
    result = 0
    for bit in range(64):
        if vector[bit] > 0:
            result |= 1 << bit
    return result


def hamming_distance(a: int, b: int) -> int:
    return (a ^ b).bit_count()


def to_signed_64(value: int) -> int:
    """无符号 64 位 → PostgreSQL bigint（有符号）存储值。"""
    value &= MASK64
    return value - (1 << 64) if value >= SIGN64 else value


def from_signed_64(value: int) -> int:
    """PostgreSQL bigint → 无符号 64 位。"""
    return value & MASK64


# ------------------------------------------------------------------ L4 向量
def cosine_similarity(left: Sequence[float], right: Sequence[float]) -> float:
    """与 pgvector `<=>`（1 - 余弦距离）口径一致的余弦相似度。"""
    if not left or not right or len(left) != len(right):
        return 0.0
    dot = sum(a * b for a, b in zip(left, right, strict=False))
    norm_left = math.sqrt(sum(a * a for a in left))
    norm_right = math.sqrt(sum(b * b for b in right))
    if norm_left == 0 or norm_right == 0:
        return 0.0
    return dot / (norm_left * norm_right)


def centroid_vector(vectors: Sequence[Sequence[float]]) -> list[float] | None:
    """文章级质心（按维度求均值）；维度不一致或为空时返回 None。"""
    items = [list(vec) for vec in vectors if vec]
    if not items:
        return None
    dim = len(items[0])
    if dim == 0 or any(len(vec) != dim for vec in items):
        return None
    totals = [0.0] * dim
    for vec in items:
        for index, value in enumerate(vec):
            totals[index] += float(value)
    return [value / len(items) for value in totals]


def max_pairwise_similarity(
    left_vectors: Sequence[Sequence[float]], right_vectors: Sequence[Sequence[float]]
) -> tuple[float, int, int]:
    """两组 chunk 向量两两余弦相似度的最大值及对应下标；空输入返回 (0, -1, -1)。"""
    best, best_left, best_right = 0.0, -1, -1
    for left_index, left in enumerate(left_vectors):
        for right_index, right in enumerate(right_vectors):
            similarity = cosine_similarity(left, right)
            if similarity > best:
                best, best_left, best_right = similarity, left_index, right_index
    return best, best_left, best_right


def multi_chunk_similarity(
    left_vectors: Sequence[Sequence[float]], right_vectors: Sequence[Sequence[float]]
) -> dict[str, float | int]:
    """TD-D01：同时返回 chunk 最大相似度与质心相似度，判重取两者较大值。"""
    max_similarity, left_index, right_index = max_pairwise_similarity(left_vectors, right_vectors)
    left_centroid = centroid_vector(left_vectors)
    right_centroid = centroid_vector(right_vectors)
    centroid_similarity = (
        cosine_similarity(left_centroid, right_centroid)
        if left_centroid is not None and right_centroid is not None
        else 0.0
    )
    return {
        "max_chunk_similarity": round(max_similarity, 4),
        "centroid_similarity": round(centroid_similarity, 4),
        "similarity": round(max(max_similarity, centroid_similarity), 4),
        "best_left_chunk": left_index,
        "best_right_chunk": right_index,
    }
