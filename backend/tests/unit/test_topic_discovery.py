"""候选话题发现纯函数测试（TD-D21）：TF-IDF 回退聚类、新兴判定、后端探测。"""

from __future__ import annotations

import importlib.util

import pytest

from app.services.topic_discovery import (
    build_tfidf,
    cluster_tfidf,
    discover_topic_clusters,
    emerging_from_windows,
    sparse_cosine,
    tokenize,
)

AGENT_DOCS = {
    1: "智能体 框架 工具调用 多智能体 协作 agent framework tool calling",
    2: "agent 框架 支持 工具调用 与 多智能体 协作",
    3: "多智能体 agent 工具调用 框架 发布",
    4: "大模型 推理 加速 量化 推理 性能",
    5: "量化 推理 加速 大模型 部署 性能",
    6: "医疗 影像 多模态 诊断 模型",
}


def test_tokenize_filters_stopwords_and_short_tokens():
    tokens = tokenize("The new agent 框架 的 工具调用")
    assert "agent" in tokens and "框架" in tokens and "工具" in tokens and "调用" in tokens
    assert "the" not in tokens and "的" not in tokens and "new" not in tokens


def test_tfidf_and_cosine_are_deterministic():
    first = build_tfidf(AGENT_DOCS)
    second = build_tfidf(AGENT_DOCS)
    assert first == second
    assert sparse_cosine(first[1], first[1]) == pytest.approx(1.0)
    assert sparse_cosine(first[1], first[4]) < sparse_cosine(first[1], first[2])


def test_cluster_tfidf_groups_similar_documents():
    clusters = cluster_tfidf(AGENT_DOCS, threshold=0.3, min_size=2, max_topics=5)
    assert clusters, "应至少形成一个候选簇"
    by_ids = {frozenset(cluster.article_ids) for cluster in clusters}
    assert frozenset({1, 2, 3}) in by_ids or frozenset({1, 2}) in by_ids
    assert frozenset({4, 5}) in by_ids
    for cluster in clusters:
        assert cluster.size == len(cluster.article_ids)
        assert cluster.label and cluster.keywords
        assert 0 < cluster.score <= 1


def test_cluster_tfidf_respects_min_size_and_max_topics():
    assert cluster_tfidf(AGENT_DOCS, threshold=0.3, min_size=4) == []
    clusters = cluster_tfidf(AGENT_DOCS, threshold=0.3, min_size=2, max_topics=1)
    assert len(clusters) == 1


def test_discover_topic_clusters_records_backend():
    clusters, backend = discover_topic_clusters(AGENT_DOCS, backend="tfidf", threshold=0.3, min_size=2)
    assert backend == "tfidf" and clusters
    empty, skipped = discover_topic_clusters({1: "only one"}, backend="auto", min_size=3)
    assert empty == [] and skipped == "skipped"


@pytest.mark.skipif(importlib.util.find_spec("bertopic") is not None, reason="安装了 bertopic 时不测试缺失降级")
def test_bertopic_missing_falls_back_or_reports_unavailable():
    clusters, backend = discover_topic_clusters(AGENT_DOCS, backend="auto", threshold=0.3, min_size=2)
    assert backend == "tfidf" and clusters
    empty, backend = discover_topic_clusters(AGENT_DOCS, backend="bertopic", min_size=2)
    assert empty == [] and backend == "bertopic-unavailable"


def test_emerging_from_windows_uses_threshold_and_prior_window():
    assert emerging_from_windows([1, 2, 3], [], min_events=3) is True
    assert emerging_from_windows([1, 2], [], min_events=3) is False
    assert emerging_from_windows([1, 2, 3], [9, 10], min_events=3) is False
