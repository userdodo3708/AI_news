"""检索/报告/审核纯函数单元测试。"""

from datetime import date

from app.agents.report import ReportArticle, render_report, resolve_period
from app.agents.reviewer import worst_verdict
from app.services.search import build_tsquery, dedupe_by_article, extract_citation_refs, rrf_fuse


def _row(cid: int, article_id: int, title: str = "t") -> dict:
    return {"chunk_id": cid, "article_id": article_id, "title": title, "content": "正文内容" * 20}


def test_rrf_fuse_prefers_dual_channel_and_orders():
    keyword = [_row(1, 10), _row(2, 11)]
    vector = [_row(2, 11), _row(3, 12)]
    fused = rrf_fuse(keyword, vector, limit=3)
    assert [r["chunk_id"] for r in fused][0] == 2  # 同时命中两路
    top = fused[0]
    assert top["keyword_rank"] == 2 and top["vector_rank"] == 1
    assert top["rrf_score"] > fused[1]["rrf_score"]
    assert "snippet" in top and "content" not in top


def test_rrf_fuse_keyword_only_when_vector_missing():
    fused = rrf_fuse([_row(5, 20)], [], limit=3)
    assert len(fused) == 1 and fused[0]["vector_rank"] is None


def test_dedupe_by_article_keeps_best_chunk_per_article():
    rows = [_row(1, 10), _row(2, 10), _row(3, 11), _row(4, 12)]
    out = dedupe_by_article(rows, limit=2)
    assert [r["chunk_id"] for r in out] == [1, 3]


def test_extract_citation_refs_dedup_and_sort():
    assert extract_citation_refs("结论[3]，补充[1][3]；无引用") == [1, 3]
    assert extract_citation_refs("") == []


def test_build_tsquery_drops_question_stopwords_and_uses_or():
    assert build_tsquery("What is the Beyond Recall benchmark about?") == "beyond | recall | benchmark"
    assert build_tsquery("多模态智能体的记忆评测").count("|") >= 1
    assert build_tsquery("the is a") == ""


def test_parse_period_daily_and_weekly():
    params: dict = {}
    start, end = resolve_period("weekly", params, "Asia/Shanghai")
    assert (end - start).days == 6
    start, end = resolve_period("daily", {}, "Asia/Shanghai")
    assert start == end


def _item(aid: int, title: str, tier: int, category: str = "model", score: float = 80.0) -> ReportArticle:
    return ReportArticle(
        article_id=aid,
        title=title,
        url=f"https://example.com/{aid}",
        summary=f"{title} 摘要",
        category=category,
        final_score=score,
        published_at=date(2026, 12, 15),
        source_name=f"src{tier}",
        credibility_tier=tier,
    )


def test_render_report_has_citations_and_unverified_section():
    items = [_item(1, "模型发布", 1), _item(2, "社区传闻", 3), _item(3, "论文进展", 1, "paper")]
    title, content, cited = render_report("daily", date(2026, 12, 15), date(2026, 12, 15), items)
    assert "每日简报" in title and len(cited) == 3
    assert "[1]" in content and "[2]" in content and "[3]" in content
    assert "待证实" in content and "社区传闻" in content
    assert "## 引用列表" in content
    assert extract_citation_refs(content) == [1, 2, 3]


def test_render_empty_report():
    _, content, cited = render_report("daily", date(2026, 12, 15), date(2026, 12, 15), [])
    assert cited == [] and "没有达到分数阈值" in content


def test_worst_verdict_order():
    assert worst_verdict(["pass", "needs_revision"]) == "needs_revision"
    assert worst_verdict(["needs_revision", "fail", "pass"]) == "fail"
    assert worst_verdict([]) == "pass"
