"""报告周报增强与 Reviewer 事实核查抽样单测。"""

from datetime import date

from app.agents.report import ReportArticle, _rewrite_article_refs, render_report
from app.agents.reviewer import report_fact_sentences


def _item(article_id: int, title: str, *, score: float = 80.0, tier: int = 1) -> ReportArticle:
    return ReportArticle(
        article_id=article_id,
        title=title,
        url=f"https://example.com/{article_id}",
        summary="摘要",
        category="model",
        final_score=score,
        published_at=date(2026, 12, 15),
        source_name="Source",
        credibility_tier=tier,
    )


def test_rewrite_article_refs_maps_and_drops_unknown():
    text = "热度上升 [28]，另见 [999]。"
    assert _rewrite_article_refs(text, {28: 1}) == "热度上升 [1]，另见 。"


def test_weekly_report_includes_trends_and_knowledge_with_rewritten_citations():
    items = [_item(28, "Beyond Recall"), _item(31, "LangGraph 新版本", score=85.0)]
    trends = [
        {
            "trend_type": "emerging",
            "name": "agent-memory",
            "explanation": "该主题 7 天事件 3 个，热度上升 [28]。",
            "evidence": [28],
        }
    ]
    knowledge = [{"title": "Beyond Recall 基准", "content": "多模态长期记忆评测 [31]。", "refs": [31]}]
    title, content, cited = render_report(
        "weekly", date(2026, 12, 9), date(2026, 12, 15), items, trends=trends, knowledge=knowledge
    )
    assert "趋势信号" in content and "新兴话题｜agent-memory" in content
    assert "热度上升 [1]" in content
    assert "知识沉淀" in content and "多模态长期记忆评测 [2]" in content
    assert "[999]" not in content
    assert title.startswith("AI Radar 周报") and len(cited) == 2


def test_daily_report_unaffected_by_insight_sections():
    title, content, _ = render_report("daily", date(2026, 12, 15), date(2026, 12, 15), [_item(28, "Beyond Recall")])
    assert "趋势信号" not in content and "知识沉淀" not in content
    assert title.startswith("AI Radar 每日简报")


def test_report_fact_sentences_only_cited_long_sentences():
    content = "这是一句带有引用的结论，长度足够长且应被抽取[1]。短[2]。\n没有引用的句子也不应被抽取，即使它足够长。"
    sentences = report_fact_sentences(content, max_sentences=3)
    assert len(sentences) == 1
    assert sentences[0]["refs"] == [1]
    assert report_fact_sentences("没有引用[1]。" * 5, max_sentences=2) == []
