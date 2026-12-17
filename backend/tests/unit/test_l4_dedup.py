"""L4 多 chunk 判重与实体合并工具纯函数测试（TD-D01）。"""

from __future__ import annotations

import math

from app.pipeline.dedup import (
    centroid_vector,
    cosine_similarity,
    max_pairwise_similarity,
    multi_chunk_similarity,
)


def _unit(vector: list[float]) -> list[float]:
    norm = math.sqrt(sum(value * value for value in vector))
    return [value / norm for value in vector]


def test_max_pairwise_similarity_finds_best_chunk_pair():
    left = [_unit([1.0, 0.0, 0.0]), _unit([0.0, 1.0, 0.0])]
    right = [_unit([0.0, 1.0, 0.0]), _unit([1.0, 0.0, 0.0])]
    similarity, left_index, right_index = max_pairwise_similarity(left, right)
    assert round(similarity, 4) == 1.0
    assert (left_index, right_index) == (0, 1)


def test_multi_chunk_similarity_beats_first_chunk_only():
    # 首段模板化（相似度低），正文段落几乎一致：只看首 chunk 会漏判
    left = [_unit([1.0, 0.0, 0.0]), _unit([0.1, 1.0, 0.0])]
    right = [_unit([0.2, 1.0, 0.0]), _unit([0.0, 1.0, 0.05])]
    assert cosine_similarity(left[0], right[0]) < 0.5
    result = multi_chunk_similarity(left, right)
    assert result["max_chunk_similarity"] >= 0.99
    assert result["similarity"] >= 0.95
    assert result["best_left_chunk"] == 1


def test_multi_chunk_similarity_uses_centroid_for_rewrites():
    left = [_unit([1.0, 0.2, 0.0]), _unit([0.2, 1.0, 0.0])]
    right = [_unit([0.9, 0.25, 0.1]), _unit([0.25, 0.95, 0.05])]
    result = multi_chunk_similarity(left, right)
    assert result["centroid_similarity"] > 0.95
    assert result["similarity"] >= result["centroid_similarity"] - 1e-9


def test_centroid_and_empty_inputs():
    assert centroid_vector([]) is None
    assert centroid_vector([[1.0, 0.0], [0.0, 1.0]]) == [0.5, 0.5]
    assert centroid_vector([[1.0, 0.0], [0.0, 1.0, 2.0]]) is None
    assert max_pairwise_similarity([], [[1.0]]) == (0.0, -1, -1)
    result = multi_chunk_similarity([], [])
    assert result["similarity"] == 0.0 and result["best_left_chunk"] == -1
