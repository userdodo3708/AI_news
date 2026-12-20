"""报告周报增强与 Reviewer 事实核查抽样单测。"""

from datetime import date

from app.agents.report import ReportArticle, _rewrite_article_refs, render_report, resolve_period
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


def test_topic_report_renders_timeline_comparison_and_editorial():
    items = [_item(2, "Second Report", score=78.0, tier=2), _item(1, "First Report", score=90.0, tier=1)]
    items[0] = ReportArticle(**{**items[0].__dict__, "published_at": date(2026, 12, 14), "summary": "后续进展摘要"})
    items[1] = ReportArticle(**{**items[1].__dict__, "published_at": date(2026, 12, 10), "summary": "首发摘要"})
    title, content, cited = render_report(
        "topic",
        date(2026, 12, 7),
        date(2026, 12, 20),
        items,
        focus="AI Agent 记忆",
        editorial="编辑摘要：事件持续升温[1]，后续进展值得关注[2]。",
    )
    assert title.startswith("AI Radar 专题报告｜AI Agent 记忆")
    assert "## 编辑摘要" in content and "事件持续升温[1]" in content
    assert "## 时间线" in content
    # 时间线按发布日期升序：First(12-10) 在 Second(12-14) 之前
    assert content.index("**2026-12-10**") < content.index("**2026-12-14**")
    assert "## 对比与观察" in content and "| [1] |" in content and "| [2] |" in content
    assert "## 引用列表" in content and len(cited) == 2


def test_topic_report_empty_and_resolve_period_default():
    title, content, cited = render_report("topic", date(2026, 12, 1), date(2026, 12, 14), [], focus="空专题")
    assert title.startswith("AI Radar 专题报告｜空专题") and "没有达到分数阈值" in content and cited == []
    start, end = resolve_period("topic", {}, "Asia/Shanghai")
    assert (end - start).days == 13
