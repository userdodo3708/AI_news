"""单条资讯解读与重点推荐纯函数测试（无数据库/网络）。"""

from __future__ import annotations

import json

import pytest

from app.services.interpretation import (
    ArticleMaterial,
    build_interpret_messages,
    fallback_interpretation,
    parse_interpretation,
    parse_interpretation_markdown,
    render_interpretation_markdown,
    source_corpus,
)
from app.services.recommendations import (
    LEVEL_FEATURED,
    LEVEL_GENERAL,
    LEVEL_WATCH,
    build_recommendation,
    recommendation_level,
)

SUMMARY_ZH = "OpenAI 发布新模型，推理能力提升并支持工具调用。"
EVIDENCE = "模型发布：OpenAI 发布新模型，推理能力提升，支持工具调用。"


def _material(**overrides) -> ArticleMaterial:
    base = {
        "article_id": 28,
        "title": "模型发布：OpenAI 新模型",
        "url": "https://example.com/28",
        "source_name": "OpenAI News",
        "credibility_tier": 1,
        "category": "model",
        "published_at": "2026-12-15T00:00:00+00:00",
        "summary": "OpenAI released a new model with stronger reasoning and tool calling.",
        "summary_zh": SUMMARY_ZH,
        "key_points": [{"point": "推理能力提升", "evidence": EVIDENCE}],
        "excerpt": EVIDENCE + " 官方博客称开发者可通过 API 试用。",
        "entities": ["OpenAI", "GPT-X"],
        "event_status": "corroborated",
        "event_article_count": 2,
        "final_score": 82.0,
        "importance_score": 80.0,
        "novelty_score": 70.0,
        "credibility_score": 95.0,
    }
    base.update(overrides)
    return ArticleMaterial(**base)


def _llm_json(**overrides) -> str:
    payload = {
        "headline": "OpenAI 发布推理与工具调用更强的新模型",
        "what_happened": "OpenAI 发布新模型，推理能力提升并支持工具调用。",
        "why_it_matters": ["推理能力提升，有利于智能体应用", "支持工具调用，扩展应用场景"],
        "key_points": [
            {"point": "推理能力提升", "evidence": EVIDENCE},
            {"point": "编造要点", "evidence": "材料中并不存在的证据片段内容"},
        ],
        "who_should_care": ["AI 应用开发者"],
        "reliability_note": "来源为 T1 一手来源。",
        "recommendation": "重点关注",
    }
    payload.update(overrides)
    return json.dumps(payload, ensure_ascii=False)


def test_parse_interpretation_drops_unlocatable_evidence():
    material = _material()
    result = parse_interpretation(_llm_json(), material)
    assert result["headline"].startswith("OpenAI 发布")
    assert result["recommendation"] == "重点关注"
    assert len(result["key_points"]) == 1 and result["key_points"][0]["evidence"] == EVIDENCE
    assert result["evidence_dropped"] == 1
    assert result["downgraded_for_verification"] is False
    assert result["prompt_version"] == "report.interpret.v1"


def test_parse_interpretation_rejects_invalid_outputs():
    material = _material()
    with pytest.raises(ValueError):
        parse_interpretation("不是 JSON", material)
    with pytest.raises(ValueError):
        parse_interpretation(_llm_json(headline=""), material)
    with pytest.raises(ValueError):
        parse_interpretation(_llm_json(what_happened=""), material)
    with pytest.raises(ValueError):
        parse_interpretation(_llm_json(why_it_matters=[]), material)
    with pytest.raises(ValueError):
        parse_interpretation(_llm_json(key_points=[{"point": "x", "evidence": "不在材料里的证据片段"}]), material)


def test_unverified_source_cannot_be_featured():
    material = _material(credibility_tier=3, event_status="unverified", source_name="社区", final_score=80.0)
    result = parse_interpretation(_llm_json(headline="传闻发布", recommendation="重点关注", reliability_note="来源有限"), material)
    assert result["recommendation"] == "一般了解"
    assert result["downgraded_for_verification"] is True
    assert "待证实" in result["reliability_note"]


def test_invalid_recommendation_falls_back_to_score_level():
    material = _material(final_score=65.0)
    result = parse_interpretation(_llm_json(recommendation="非常推荐"), material)
    assert result["recommendation"] == "值得关注"


def test_fallback_interpretation_is_grounded_and_template_method():
    material = _material(credibility_tier=1)
    result = fallback_interpretation(material)
    assert result["headline"] == material.title
    assert result["what_happened"] == SUMMARY_ZH
    assert result["key_points"] == material.key_points
    assert result["recommendation"] == "重点关注"
    assert result["evidence_dropped"] == 0
    # 低分 T3 文章降级为一般了解/可忽略且提示待证实
    low = fallback_interpretation(_material(credibility_tier=3, event_status="unverified", final_score=38.0))
    assert low["recommendation"] == "可忽略"
    assert "待证实" in low["reliability_note"]


def test_render_and_parse_markdown_roundtrip():
    material = _material()
    interpretation = parse_interpretation(_llm_json(), material)
    content = render_interpretation_markdown(material, interpretation, generation_method="llm")
    assert content.startswith("# 单篇解读｜")
    assert "> 核心判断：" in content and "[1]" in content
    assert "## 解读要点（附原文证据）" in content and EVIDENCE in content
    assert "## 引用列表" in content and "T1" in content
    parsed = parse_interpretation_markdown(content)
    assert parsed is not None
    assert parsed["headline"] == interpretation["headline"]
    assert parsed["recommendation"] == "重点关注"
    assert parsed["what_happened"] == interpretation["what_happened"]
    assert parsed["why_it_matters"] == interpretation["why_it_matters"]
    assert parsed["key_points"] == interpretation["key_points"]
    assert parsed["who_should_care"] == interpretation["who_should_care"]
    assert parsed["reliability_note"] == interpretation["reliability_note"]
    assert parsed["generation_method"] == "llm"

    template_content = render_interpretation_markdown(
        material, fallback_interpretation(material), generation_method="template", degraded_reason="未配置"
    )
    assert "由模板基于已入库摘要与要点生成" in template_content
    parsed_template = parse_interpretation_markdown(template_content)
    assert parsed_template is not None and parsed_template["generation_method"] == "template"
    assert parse_interpretation_markdown("普通日报内容") is None


def test_build_interpret_messages_includes_material_and_feedback():
    material = _material()
    messages = build_interpret_messages(material, feedback="evidence 不合法")
    assert messages[0]["role"] == "system" and "只依据给定" in messages[0]["content"]
    user = messages[1]["content"]
    assert material.title in user and "evidence 不合法" in user
    assert source_corpus(material)


def test_recommendation_levels_and_reasons():
    assert recommendation_level(75.0) == LEVEL_FEATURED
    assert recommendation_level(60.0) == LEVEL_WATCH
    assert recommendation_level(59.99) == LEVEL_GENERAL
    assert recommendation_level(None) == LEVEL_GENERAL

    rec = build_recommendation(
        final_score=82.0,
        importance_score=85.0,
        novelty_score=66.0,
        source_name="OpenAI News",
        credibility_tier=1,
        event_status="corroborated",
        event_article_count=2,
    )
    assert rec["level"] == LEVEL_FEATURED and rec["is_featured"] is True
    text = "；".join(rec["reasons"])
    assert "82.00" in text and "T1" in text and "重要进展" not in text
    assert "行业级重大事件" in text and "多源佐证" in text and "2 篇报道" in text

    low = build_recommendation(final_score=55.0, source_name="社区", credibility_tier=3, event_status="unverified")
    assert low["level"] == LEVEL_GENERAL and low["is_featured"] is False
    assert any("T3" in r for r in low["reasons"]) and any("待证实" in r for r in low["reasons"])
