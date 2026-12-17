"""单条资讯解读（FR-RPT-01 / DEVELOPMENT_PLAN §6.2.6）：提示词构造、输出校验、模板降级与渲染。

纯函数，不依赖数据库与网络，便于单测；由 `ReportAgent._interpret` 调用。
约束：
- 只依据文章已入库信息（标题、摘要、要点证据与正文片段）生成，不得引入材料之外的事实。
- `key_points[].evidence` 必须是材料中的连续子串，否则丢弃；全部无效则判定输出不合格。
- 来源为 T3/T4 或事件待证实（unverified）时，推荐级别不得为「重点关注」，且可靠性提示注明「待证实」。
- 模型不可用或两次输出均未通过校验时，降级为确定性模板（仅复述已入库摘要与要点），标记 generation_method='template'。
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from typing import Any

from app.core.llm import extract_json
from app.pipeline.evidence import normalize_text, validate_key_points
from app.prompts.report import INTERPRET_SYSTEM, PROMPT_VERSION, RETRY_FEEDBACK_TEMPLATE
from app.services.scoring import THRESHOLD_FEATURED, THRESHOLD_REJECT, THRESHOLD_STANDARD

INTERPRET_REPORT_PREFIX = "单篇解读｜"
RECOMMENDATION_OPTIONS = ("重点关注", "值得关注", "一般了解", "可忽略")
TEMPLATE_METHOD_NOTE = "模型不可用或输出未通过校验，本解读由模板基于已入库摘要与要点生成。"

CATEGORY_LABELS = {
    "model": "模型发布",
    "paper": "论文研究",
    "tool": "工具与产品",
    "open_source": "开源项目",
    "funding": "融资动态",
    "policy": "政策法规",
    "application": "应用落地",
    "infra": "基础设施",
    "research": "研究进展",
    "other": "其他",
}

CATEGORY_AUDIENCE = {
    "model": ["AI 应用开发者", "产品与研发负责人"],
    "paper": ["研究人员与算法工程师", "关注前沿方法的从业者"],
    "tool": ["开发工程师", "技术选型负责人"],
    "open_source": ["开源社区与开发者", "技术选型负责人"],
    "funding": ["投资人与创业者", "行业观察者"],
    "policy": ["合规与法务人员", "政策与行业研究者"],
    "application": ["产品经理与业务负责人", "行业应用从业者"],
    "infra": ["基础设施与平台工程师", "技术决策者"],
    "research": ["研究人员与工程师"],
    "other": ["AI 行业从业者与观察者"],
}


@dataclass(frozen=True)
class ArticleMaterial:
    """单篇文章的解读材料（来自已入库字段，不包含外部信息）。"""

    article_id: int
    title: str
    url: str
    source_name: str
    credibility_tier: int
    category: str
    published_at: str | None
    summary: str
    summary_zh: str
    key_points: list[dict[str, str]] = field(default_factory=list)
    excerpt: str = ""
    entities: list[str] = field(default_factory=list)
    event_status: str | None = None
    event_article_count: int | None = None
    final_score: float | None = None
    importance_score: float | None = None
    novelty_score: float | None = None
    credibility_score: float | None = None


def source_corpus(material: ArticleMaterial) -> str:
    """用于校验证据可定位性的材料全文（空白归一化前的原始拼接）。"""
    parts: list[str] = [material.title, material.summary, material.summary_zh, material.excerpt]
    for point in material.key_points:
        parts.append(str(point.get("point") or ""))
        parts.append(str(point.get("evidence") or ""))
    return "\n".join(part for part in parts if part)


def is_unverified(material: ArticleMaterial) -> bool:
    return material.credibility_tier >= 3 or material.event_status == "unverified"


def recommendation_from_score(score: float | None) -> str:
    if score is None:
        return "一般了解"
    if score >= THRESHOLD_FEATURED:
        return "重点关注"
    if score >= THRESHOLD_STANDARD:
        return "值得关注"
    if score >= THRESHOLD_REJECT:
        return "一般了解"
    return "可忽略"


def default_reliability_note(material: ArticleMaterial) -> str:
    tier = material.credibility_tier
    if tier == 1:
        base = f"来源 {material.source_name} 为 T1 一手来源，可信度高。"
    elif tier == 2:
        base = f"来源 {material.source_name} 为 T2 权威媒体，建议结合原文核对细节。"
    else:
        base = f"来源 {material.source_name} 为 T{tier} 社区/个人来源，仅有 T3/T4 来源时属于待证实信息，请谨慎引用。"
    if material.event_status == "unverified":
        base += " 所属事件尚未获得一手来源佐证，待证实。"
    elif material.event_status == "corroborated":
        base += " 所属事件已获多源佐证。"
    elif material.event_status == "confirmed":
        base += " 所属事件已确认。"
    return base


def _enforce_verification_rule(recommendation: str, note: str, material: ArticleMaterial) -> tuple[str, str, bool]:
    """T3/T4 或待证实事件：不得为「重点关注」，并要求提示注明「待证实」。"""
    if not is_unverified(material):
        return recommendation, note, False
    adjusted = False
    if recommendation == "重点关注":
        recommendation = "一般了解"
        adjusted = True
    if "待证实" not in note:
        note = (note + " " if note else "") + "来源等级不足或事件待证实，请谨慎引用。"
    return recommendation, note, adjusted


def material_payload(material: ArticleMaterial) -> dict[str, Any]:
    return {
        "article": {
            "id": material.article_id,
            "title": material.title,
            "source": {"name": material.source_name, "credibility_tier": material.credibility_tier},
            "published_at": material.published_at,
            "category": material.category,
            "category_label": CATEGORY_LABELS.get(material.category, material.category),
            "scores": {
                "final_score": material.final_score,
                "importance_score": material.importance_score,
                "novelty_score": material.novelty_score,
                "credibility_score": material.credibility_score,
            },
            "event_status": material.event_status,
            "event_article_count": material.event_article_count,
        },
        "材料": {
            "summary_zh": material.summary_zh,
            "summary": material.summary,
            "key_points": material.key_points,
            "evidence_excerpt": material.excerpt,
            "entities": material.entities,
        },
    }


def build_interpret_messages(material: ArticleMaterial, *, feedback: str | None = None) -> list[dict[str, str]]:
    content = json.dumps(material_payload(material), ensure_ascii=False, default=str)
    user_text = "请基于以下材料生成单条资讯解读：\n" + content
    if feedback:
        user_text += "\n\n" + RETRY_FEEDBACK_TEMPLATE.format(error=feedback)
    return [
        {"role": "system", "content": INTERPRET_SYSTEM},
        {"role": "user", "content": user_text},
    ]


def _clean_str_list(value: Any, *, max_items: int = 5) -> list[str]:
    if isinstance(value, str):
        value = [value]
    if not isinstance(value, list):
        return []
    out: list[str] = []
    for item in value:
        text = str(item or "").strip()
        if text:
            out.append(text[:300])
        if len(out) >= max_items:
            break
    return out


def parse_interpretation(text: str, material: ArticleMaterial) -> dict[str, Any]:
    """校验并规范化模型输出；不合法时抛出 ValueError（由调用方重试或降级模板）。"""
    try:
        data = extract_json(text)
    except Exception as exc:  # noqa: BLE001
        raise ValueError(f"JSON 解析失败: {exc}") from exc

    headline = str(data.get("headline") or "").strip()[:200]
    if not headline:
        raise ValueError("缺少 headline")
    what_happened = str(data.get("what_happened") or "").strip()[:1000]
    if not what_happened:
        raise ValueError("缺少 what_happened")
    why = _clean_str_list(data.get("why_it_matters"), max_items=4)
    if not why:
        raise ValueError("why_it_matters 为空或格式不正确")

    raw_points = data.get("key_points")
    if not isinstance(raw_points, list):
        raise ValueError("key_points 必须是数组")
    valid, dropped = validate_key_points(raw_points, source_corpus(material))
    if not valid:
        raise ValueError("key_points 证据均无法在材料中定位")

    who = _clean_str_list(data.get("who_should_care"), max_items=3)
    if not who:
        who = list(CATEGORY_AUDIENCE.get(material.category, CATEGORY_AUDIENCE["other"]))
    note = str(data.get("reliability_note") or "").strip()[:500] or default_reliability_note(material)
    recommendation = str(data.get("recommendation") or "").strip()
    if recommendation not in RECOMMENDATION_OPTIONS:
        recommendation = recommendation_from_score(material.final_score)
    recommendation, note, adjusted = _enforce_verification_rule(recommendation, note, material)

    return {
        "headline": headline,
        "what_happened": what_happened,
        "why_it_matters": why,
        "key_points": valid,
        "who_should_care": who,
        "reliability_note": note,
        "recommendation": recommendation,
        "evidence_dropped": len(dropped),
        "downgraded_for_verification": adjusted,
        "prompt_version": PROMPT_VERSION,
    }


def fallback_interpretation(material: ArticleMaterial) -> dict[str, Any]:
    """确定性模板：只复述已入库摘要与要点（模型不可用或输出校验失败时使用）。"""
    corpus = source_corpus(material)
    valid, dropped = validate_key_points(material.key_points, corpus)
    if not valid:
        summary_text = (material.summary_zh or material.summary or material.title or "").strip()
        if len(normalize_text(summary_text)) >= 8:
            valid = [{"point": material.title[:120] or "核心信息", "evidence": summary_text[:240]}]
    headline = material.title[:120]
    what_happened = (material.summary_zh or material.summary or material.title).strip()[:1000]
    why = [item["point"] for item in valid[:3]] or [what_happened[:200]]
    recommendation = recommendation_from_score(material.final_score)
    note = default_reliability_note(material)
    recommendation, note, adjusted = _enforce_verification_rule(recommendation, note, material)
    return {
        "headline": headline,
        "what_happened": what_happened,
        "why_it_matters": why,
        "key_points": valid[:4],
        "who_should_care": list(CATEGORY_AUDIENCE.get(material.category, CATEGORY_AUDIENCE["other"])),
        "reliability_note": note,
        "recommendation": recommendation,
        "evidence_dropped": len(dropped),
        "downgraded_for_verification": adjusted,
        "prompt_version": PROMPT_VERSION,
    }


def render_interpretation_markdown(
    material: ArticleMaterial,
    interpretation: dict[str, Any],
    *,
    generation_method: str = "llm",
    degraded_reason: str | None = None,
) -> str:
    """渲染为 Markdown（引用编号 [1] 指向文章本身，写入 report_citations）。"""
    title = f"{INTERPRET_REPORT_PREFIX}{material.title}"
    lines = [f"# {title}", ""]
    if generation_method == "template":
        note = f"> 说明：{TEMPLATE_METHOD_NOTE}"
        if degraded_reason:
            note += f"（原因：{degraded_reason[:120]}）"
        lines.extend([note, ""])
    else:
        lines.extend([f"> 生成方式：强模型（{interpretation.get('prompt_version') or PROMPT_VERSION}），仅依据已入库材料生成。", ""])
    lines.extend(
        [
            f"> 核心判断：{interpretation['headline']} [1]",
            "",
            f"**推荐级别**：{interpretation['recommendation']}",
            "",
            "## 发生了什么",
            "",
            f"{interpretation['what_happened']} [1]",
            "",
            "## 为什么值得关注",
            "",
        ]
    )
    for item in interpretation.get("why_it_matters") or []:
        lines.append(f"- {item} [1]")
    lines.extend(["", "## 解读要点（附原文证据）", ""])
    for point in interpretation.get("key_points") or []:
        lines.append(f"- **{point['point']}**：{point['evidence']} [1]")
    lines.extend(["", "## 谁应该关注", ""])
    for item in interpretation.get("who_should_care") or []:
        lines.append(f"- {item}")
    lines.extend(
        [
            "",
            "## 可靠性提示",
            "",
            f"{interpretation['reliability_note']} [1]",
            "",
            "## 引用列表",
            "",
            (
                f"[1] [{material.title}]({material.url}) — {material.source_name}"
                f"（T{material.credibility_tier}）— {material.published_at or '日期未知'}"
            ),
            "",
        ]
    )
    return "\n".join(lines)


_SECTION_HEADINGS = ("发生了什么", "为什么值得关注", "解读要点（附原文证据）", "谁应该关注", "可靠性提示", "引用列表")


def _strip_ref(text: str) -> str:
    return re.sub(r"\s*\[1\]\s*$", "", text.strip()).strip()


def parse_interpretation_markdown(content_md: str) -> dict[str, Any] | None:
    """从渲染后的 Markdown 还原结构化解读（供 GET 缓存读取）；无法解析返回 None。"""
    if not content_md or INTERPRET_REPORT_PREFIX not in content_md:
        return None
    sections: dict[str, list[str]] = {}
    current: str | None = None
    headline = ""
    recommendation = ""
    for raw_line in content_md.splitlines():
        line = raw_line.strip()
        if line.startswith("> 核心判断："):
            headline = _strip_ref(line.split("：", 1)[1].strip())
            continue
        if line.startswith("**推荐级别**："):
            recommendation = line.split("：", 1)[1].strip()
            continue
        if line.startswith("## "):
            name = line[3:].strip()
            current = name if name in _SECTION_HEADINGS else None
            if current:
                sections.setdefault(current, [])
            continue
        if current is not None and line:
            sections[current].append(line)
    if not headline:
        return None
    why = [_strip_ref(line[2:]) for line in sections.get("为什么值得关注", []) if line.startswith("- ")]
    points: list[dict[str, str]] = []
    for line in sections.get("解读要点（附原文证据）", []):
        if not line.startswith("- "):
            continue
        match = re.match(r"^\*\*(.+?)\*\*：(.*)$", line[2:].strip())
        if not match:
            continue
        points.append({"point": match.group(1).strip(), "evidence": _strip_ref(match.group(2))})
    who = [line[2:].strip() for line in sections.get("谁应该关注", []) if line.startswith("- ")]
    note_lines = sections.get("可靠性提示", [])
    reliability_note = _strip_ref(" ".join(note_lines)) if note_lines else ""
    what_lines = sections.get("发生了什么", [])
    what_happened = _strip_ref(" ".join(what_lines)) if what_lines else ""
    generation_method = "template" if TEMPLATE_METHOD_NOTE in content_md else "llm"
    return {
        "headline": headline,
        "what_happened": what_happened,
        "why_it_matters": why,
        "key_points": points,
        "who_should_care": who,
        "reliability_note": reliability_note,
        "recommendation": recommendation,
        "generation_method": generation_method,
    }
