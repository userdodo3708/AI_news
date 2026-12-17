"""候选话题发现（TD-D21）：BERTopic/HDBSCAN 优先，缺依赖时回退为确定性 TF-IDF 聚类。

- `discover_topic_clusters(docs)` 输入 {article_id: 文本}，返回 (候选簇, 实际后端)。
- BERTopic 是可选依赖（pyproject `trend` extra）；未安装/初始化失败时自动回退，不阻断链路。
- 回退实现只依赖 jieba + 纯 Python：TF-IDF → 贪心余弦聚类 → 关键词生成标签；结果确定可回归。
- 簇只作为「候选主题」（topics.status=candidate），是否新兴由 `is_emerging` 结合时间窗口判定。
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Any, Literal

import jieba

from app.services.trends import is_emerging

_STOPWORDS = {
    "the", "a", "an", "and", "or", "of", "for", "to", "in", "on", "with", "is", "are", "was", "were",
    "this", "that", "these", "those", "from", "at", "by", "as", "its", "it", "be", "has", "have",
    "new", "how", "why", "what", "we", "you", "they", "their", "our", "can", "will", "not", "but",
    "的", "了", "是", "在", "和", "与", "及", "或", "对", "为", "中", "上", "下", "个", "种", "我们",
    "以及", "一个", "一种", "可以", "通过", "进行", "表示", "目前", "已经", "发布", "推出",
}


@dataclass
class TopicCluster:
    label: str
    article_ids: list[int]
    keywords: list[str] = field(default_factory=list)
    size: int = 0
    score: float = 0.0

    def as_dict(self) -> dict[str, Any]:
        return {
            "label": self.label,
            "article_ids": list(self.article_ids),
            "keywords": list(self.keywords),
            "size": self.size,
            "score": round(self.score, 4),
        }


def tokenize(text: str) -> list[str]:
    tokens = []
    for token in jieba.cut(text or ""):
        value = token.strip().lower()
        if len(value) < 2 or value in _STOPWORDS or not any(ch.isalnum() for ch in value):
            continue
        tokens.append(value)
    return tokens


def build_tfidf(docs: dict[int, str]) -> dict[int, dict[str, float]]:
    """纯 Python TF-IDF（L2 归一化），确定性输出。"""
    tokenized = {doc_id: tokenize(text) for doc_id, text in docs.items()}
    document_frequency: dict[str, int] = {}
    for tokens in tokenized.values():
        for token in set(tokens):
            document_frequency[token] = document_frequency.get(token, 0) + 1
    total = max(1, len(tokenized))
    vectors: dict[int, dict[str, float]] = {}
    for doc_id, tokens in tokenized.items():
        term_frequency: dict[str, int] = {}
        for token in tokens:
            term_frequency[token] = term_frequency.get(token, 0) + 1
        vector: dict[str, float] = {}
        for token, count in term_frequency.items():
            idf = math.log((1 + total) / (1 + document_frequency.get(token, 0))) + 1.0
            vector[token] = (1.0 + math.log(count)) * idf
        norm = math.sqrt(sum(value * value for value in vector.values()))
        if norm > 0:
            vector = {token: value / norm for token, value in vector.items()}
        vectors[doc_id] = vector
    return vectors


def sparse_cosine(left: dict[str, float], right: dict[str, float]) -> float:
    if not left or not right:
        return 0.0
    if len(left) > len(right):
        left, right = right, left
    dot = sum(value * right.get(token, 0.0) for token, value in left.items())
    norm_left = math.sqrt(sum(value * value for value in left.values()))
    norm_right = math.sqrt(sum(value * value for value in right.values()))
    if norm_left == 0 or norm_right == 0:
        return 0.0
    return dot / (norm_left * norm_right)


def _cluster_label(members: list[int], vectors: dict[int, dict[str, float]], doc_ids: list[int]) -> tuple[str, list[str]]:
    totals: dict[str, float] = {}
    for doc_id in members:
        for token, weight in vectors.get(doc_id, {}).items():
            totals[token] = totals.get(token, 0.0) + weight
    keywords = [token for token, _ in sorted(totals.items(), key=lambda item: (-item[1], item[0]))[:8]]
    if not keywords:
        return "", []
    return " / ".join(keywords[:2])[:200], keywords


def cluster_tfidf(
    docs: dict[int, str], *, threshold: float = 0.35, min_size: int = 3, max_topics: int = 20
) -> list[TopicCluster]:
    """TF-IDF + 贪心余弦聚类（确定性回退后端）。"""
    if not docs:
        return []
    vectors = build_tfidf(docs)
    doc_ids = sorted(docs)
    clusters: list[dict[str, Any]] = []
    for doc_id in doc_ids:
        vector = vectors[doc_id]
        best: dict[str, Any] | None = None
        best_similarity = threshold
        for cluster in clusters:
            similarity = sparse_cosine(vector, cluster["centroid"])
            if similarity >= best_similarity:
                best, best_similarity = cluster, similarity
        if best is None:
            clusters.append({"members": [doc_id], "vectors": [vector], "centroid": dict(vector)})
            continue
        best["members"].append(doc_id)
        best["vectors"].append(vector)
        count = len(best["members"])
        best["centroid"] = {
            token: (best["centroid"].get(token, 0.0) * (count - 1) + value) / count
            for token, value in vector.items()
        } | {token: value for token, value in best["centroid"].items() if token not in vector}
    results: list[TopicCluster] = []
    for cluster in clusters:
        members: list[int] = cluster["members"]
        if len(members) < min_size:
            continue
        label, keywords = _cluster_label(members, vectors, doc_ids)
        if not label:
            continue
        score = sum(sparse_cosine(vectors[doc_id], cluster["centroid"]) for doc_id in members) / len(members)
        results.append(
            TopicCluster(label=label, article_ids=members, keywords=keywords, size=len(members), score=round(score, 4))
        )
    results.sort(key=lambda item: (-item.size, -item.score, item.label))
    return results[:max_topics]


def cluster_bertopic(
    docs: dict[int, str], *, min_size: int = 3, max_topics: int = 20
) -> list[TopicCluster] | None:
    """BERTopic/HDBSCAN 后端；依赖或运行环境不可用时返回 None（调用方回退 TF-IDF）。"""
    if not docs:
        return []
    doc_ids = sorted(docs)
    texts = [docs[doc_id] for doc_id in doc_ids]
    try:
        from bertopic import BERTopic
        from sklearn.feature_extraction.text import TfidfVectorizer

        vectorizer = TfidfVectorizer(max_features=2000, lowercase=True, token_pattern=r"(?u)\b\w\w+\b")
        matrix = vectorizer.fit_transform(texts)
        model = BERTopic(
            embedding_model=None,
            min_topic_size=max(2, min_size),
            calculate_probabilities=False,
            verbose=False,
            nr_topics=max_topics,
        )
        topics, _ = model.fit_transform(texts, embeddings=matrix.toarray())
    except Exception:  # noqa: BLE001  可选依赖/模型下载/U MAP 环境问题统一回退
        return None
    grouped: dict[int, list[int]] = {}
    for index, topic_id in enumerate(topics):
        if int(topic_id) == -1:
            continue
        grouped.setdefault(int(topic_id), []).append(doc_ids[index])
    results: list[TopicCluster] = []
    for topic_id, members in grouped.items():
        if len(members) < min_size:
            continue
        words = []
        try:
            words = [str(word) for word, _ in model.get_topic(topic_id) or []][:8]
        except Exception:  # noqa: BLE001
            words = []
        label = " / ".join(words[:2])[:200] or f"topic-{topic_id}"
        results.append(
            TopicCluster(
                label=label,
                article_ids=members,
                keywords=words,
                size=len(members),
                score=round(len(members) / max(1, len(docs)), 4),
            )
        )
    results.sort(key=lambda item: (-item.size, item.label))
    return results[:max_topics]


def discover_topic_clusters(
    docs: dict[int, str],
    *,
    backend: Literal["auto", "bertopic", "tfidf"] = "auto",
    threshold: float = 0.35,
    min_size: int = 3,
    max_topics: int = 20,
) -> tuple[list[TopicCluster], str]:
    """返回 (候选簇, 实际后端)；backend 记录在 agent_steps 便于复现与回归。"""
    if len(docs) < max(2, min_size):
        return [], "skipped"
    if backend in ("auto", "bertopic"):
        clusters = cluster_bertopic(docs, min_size=min_size, max_topics=max_topics)
        if clusters is not None:
            return clusters, "bertopic"
        if backend == "bertopic":
            return [], "bertopic-unavailable"
    return cluster_tfidf(docs, threshold=threshold, min_size=min_size, max_topics=max_topics), "tfidf"


def emerging_from_windows(
    recent_article_ids: list[int],
    prior_article_ids: list[int],
    *,
    min_events: int,
) -> bool:
    """新兴判定：近窗口文章数达阈值且前一窗口几乎空白（复用趋势层的 is_emerging 口径）。"""
    return is_emerging(len(set(recent_article_ids)), len(set(prior_article_ids)), min_events)
