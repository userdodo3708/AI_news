"""Orchestrator Agent：意图识别与任务 DAG 规划（DEVELOPMENT_PLAN §6.1.2 / §6.2.1）。

策略：常见意图走确定性模板（LLM 只负责补齐参数或处理未命中情形），
未命中模板时由强模型通过 Agent Loop（带只读查询工具）做结构化规划。
"""

from __future__ import annotations

import re
from typing import Any

from pydantic import ValidationError

from app.agents.schemas import Intent, OrchestratorOutput, Plan, PlanNode
from app.core.config import Settings, get_settings
from app.core.llm import LLMClient
from app.runtime.context import AgentContext
from app.runtime.errors import PlanError
from app.runtime.loop import AgentLoop
from app.runtime.tools import ToolRegistry, default_registry

# 各 Agent 单节点默认最大步数（DEVELOPMENT_PLAN §6.1.2）
AGENT_MAX_STEPS: dict[str, int] = {
    "orchestrator": 6,
    "collector": 20,
    "analyst": 120,  # 批量分析：每篇约 5-7 步（粗筛/分析/证据/向量/抽取）
    "knowledge": 20,
    "trend": 15,
    "report": 10,
    "reviewer": 8,
}

_LIMIT_RE = re.compile(r"最多\s*(\d+)\s*条|max[_\s-]?(?:items?|docs?)\s*[=:：]?\s*(\d+)", re.I)

ORCHESTRATOR_SYSTEM_PROMPT = """你是 AI Radar 的任务规划器（Orchestrator）。根据用户目标输出一个 JSON 对象，不要输出任何其他文字。
输出格式：
{
  "intent": "collect|analyze|trend|report|qa|track|composite",
  "plan": {"nodes": [
    {"id": "n1", "agent": "collector|analyst|knowledge|trend|report|reviewer",
     "action": "...", "params": {}, "depends_on": []}
  ]},
  "token_budget": 60000,
  "max_steps": 60,
  "requires_human_review": false
}
规则：
- 只输出 JSON；节点 id 唯一，depends_on 只能引用已有节点且不能成环。
- 不得编造信源、主题或实体；需要确认时调用只读工具 get_sources / get_recent_stats。
- 可用动作：collector.collect；analyst.analyze_batch；knowledge.ingest；knowledge.reconcile；
  knowledge.discover_topics；trend.weekly_trends；report.generate_report；report.weekly_report；reviewer.review。
- 涉及报告发布或包含多个阶段的复合任务，requires_human_review 设为 true。"""


def detect_intent(goal: str) -> Intent | None:
    """基于关键词的确定性意图识别（覆盖常见中文/英文指令）。"""
    g = (goal or "").lower()

    def has(*words: str) -> bool:
        return any(w in g for w in words)

    collect = has("抓取", "采集", "爬取", "收集", "入库", "collect", "crawl", "fetch")
    trend = has("趋势", "trend")
    report = has("周报", "日报", "简报", "报告", "weekly", "daily", "report")
    if has("知识", "knowledge") and not (collect and (trend or report)) and not trend and not report:
        return "knowledge"
    if collect and (trend or report):
        return "composite"
    if report:
        return "report"
    if trend:
        return "trend"
    if has("话题聚类", "主题聚类", "话题", "topic cluster", "cluster topics"):
        return "knowledge"
    if collect:
        return "collect"
    if has("分析", "摘要", "分类", "抽取", "analyze", "summary"):
        return "analyze"
    if has("问答", "检索", "qa", "search", "查询"):
        return "qa"
    if has("订阅", "追踪", "track"):
        return "track"
    return None


def report_type_from_goal(goal: str) -> str:
    g = (goal or "").lower()
    if "专题" in g or "topic report" in g or "topic_report" in g:
        return "topic"
    return "weekly" if ("周报" in g or "weekly" in g) else "daily"


def extract_report_params(goal: str) -> dict[str, Any]:
    """解析报告目标中的可选参数：topic_id=N 与冒号后的 focus 文本。"""
    text = goal or ""
    params: dict[str, Any] = {}
    match = re.search(r"topic_id=(\d+)", text)
    if match:
        params["topic_id"] = int(match.group(1))
    for sep in ("：", ":"):
        if sep in text:
            focus = text.split(sep, 1)[1].strip()
            if focus:
                params["focus"] = focus[:200]
            break
    return params


def trend_action_from_goal(goal: str) -> str:
    """趋势类目标细分动作：外部信号采集 / 指标计算 / 信号检测 / 周度趋势（含解读）。"""
    g = (goal or "").lower()
    if "外部信号" in g or "github" in g or "hacker" in g or "hn " in g:
        return "capture_signals"
    if "指标" in g or "metric" in g:
        return "compute_metrics"
    if "检测" in g and "信号" in g:
        return "detect_signals"
    return "weekly_trends"


def build_plan(intent: Intent, goal: str, settings: Settings | None = None) -> OrchestratorOutput:
    """确定性模板：为常见意图生成合法 DAG。"""
    settings = settings or get_settings()
    base_budget = settings.default_token_budget
    if intent == "collect":
        return OrchestratorOutput(
            intent="collect",
            plan=Plan(nodes=[PlanNode(id="n1", agent="collector", action="collect", params={})]),
            token_budget=base_budget,
            max_steps=AGENT_MAX_STEPS["orchestrator"] + AGENT_MAX_STEPS["collector"] + 24,
            requires_human_review=False,
        )
    if intent == "analyze":
        return OrchestratorOutput(
            intent="analyze",
            plan=Plan(nodes=[PlanNode(id="n1", agent="analyst", action="analyze_batch", params={})]),
            token_budget=base_budget,
            max_steps=AGENT_MAX_STEPS["orchestrator"] + AGENT_MAX_STEPS["analyst"] + 20,
            requires_human_review=False,
        )
    if intent == "knowledge":
        g = (goal or "").lower()
        params: dict[str, Any] = {}
        if "过期" in g or "归一" in g or "reconcile" in g or "复核" in g:
            action = "reconcile"
            params = extract_reconcile_params(goal)
        elif "话题" in g or "topic" in g or "cluster" in g or ("聚类" in g and "入库" not in g and "ingest" not in g):
            action = "discover_topics"
        else:
            action = "ingest"
        targeted_extra = min(40, 2 * len(params.get("article_ids") or [])) if params else 0
        return OrchestratorOutput(
            intent="knowledge",
            plan=Plan(nodes=[PlanNode(id="n1", agent="knowledge", action=action, params=params)]),
            token_budget=base_budget,
            max_steps=AGENT_MAX_STEPS["orchestrator"] + AGENT_MAX_STEPS["knowledge"] + 10 + targeted_extra,
            requires_human_review=False,
        )
    if intent == "trend":
        action = trend_action_from_goal(goal)
        if action == "weekly_trends":
            nodes = [
                PlanNode(id="n1", agent="knowledge", action="ingest", params={}),
                PlanNode(
                    id="n2",
                    agent="trend",
                    action="weekly_trends",
                    params={"window_days": 7},
                    depends_on=["n1"],
                ),
            ]
            max_steps = (
                AGENT_MAX_STEPS["orchestrator"] + AGENT_MAX_STEPS["knowledge"] + AGENT_MAX_STEPS["trend"] + 20
            )
        else:
            nodes = [PlanNode(id="n1", agent="trend", action=action, params={"window_days": 7})]
            max_steps = AGENT_MAX_STEPS["orchestrator"] + AGENT_MAX_STEPS["trend"] + 20
        return OrchestratorOutput(
            intent="trend",
            plan=Plan(nodes=nodes),
            token_budget=base_budget * 2,
            max_steps=max_steps,
            requires_human_review=False,
        )
    if intent == "report":
        report_type = report_type_from_goal(goal)
        report_params = {"report_type": report_type, **extract_report_params(goal)}
        if report_type != "topic":
            report_params.pop("topic_id", None)
        return OrchestratorOutput(
            intent="report",
            plan=Plan(
                nodes=[
                    PlanNode(
                        id="n1",
                        agent="report",
                        action="generate_report",
                        params=report_params,
                    ),
                    PlanNode(
                        id="n2",
                        agent="reviewer",
                        action="review",
                        params={"target_type": "report", "check_types": ["citation_check", "dedup_check"]},
                        depends_on=["n1"],
                    ),
                ]
            ),
            token_budget=base_budget * 2,
            max_steps=AGENT_MAX_STEPS["orchestrator"] + AGENT_MAX_STEPS["report"] + AGENT_MAX_STEPS["reviewer"] + 10,
            requires_human_review=True,
        )
    if intent == "qa":
        return OrchestratorOutput(
            intent="qa",
            plan=Plan(
                nodes=[
                    PlanNode(
                        id="n1",
                        agent="report",
                        action="qa",
                        params={"question": goal, "top_k": 8},
                    )
                ]
            ),
            token_budget=base_budget,
            max_steps=AGENT_MAX_STEPS["orchestrator"] + AGENT_MAX_STEPS["report"] + 10,
            requires_human_review=False,
        )
    if intent == "track":
        return OrchestratorOutput(
            intent="track",
            plan=Plan(nodes=[PlanNode(id="n1", agent="knowledge", action="update_subscriptions", params={})]),
            token_budget=base_budget,
            max_steps=60,
            requires_human_review=False,
        )
    # composite：二期链路 = 抓取 → 分析 → 知识入库 →（趋势）→ 报告 → 审核
    report_type = report_type_from_goal(goal)
    nodes = [
        PlanNode(id="n1", agent="collector", action="collect", params={}),
        PlanNode(id="n2", agent="analyst", action="analyze_batch", params={}, depends_on=["n1"]),
        PlanNode(id="n3", agent="knowledge", action="ingest", params={}, depends_on=["n2"]),
    ]
    last = "n3"
    index = 4
    if "趋势" in (goal or "") or "trend" in (goal or "").lower():
        nodes.append(
            PlanNode(
                id=f"n{index}",
                agent="trend",
                action="weekly_trends",
                params={"window_days": 7},
                depends_on=[last],
            )
        )
        last = f"n{index}"
        index += 1
    report_id = f"n{index}"
    review_id = f"n{index + 1}"
    nodes.append(
        PlanNode(
            id=report_id,
            agent="report",
            action="generate_report",
            params={"report_type": report_type},
            depends_on=[last],
        )
    )
    nodes.append(
        PlanNode(
            id=review_id,
            agent="reviewer",
            action="review",
            params={"target_type": "report", "check_types": ["citation_check", "fact_check", "dedup_check"]},
            depends_on=[report_id],
        )
    )
    return OrchestratorOutput(
        intent="composite",
        plan=Plan(nodes=nodes),
        token_budget=base_budget * 3,
        max_steps=(
            AGENT_MAX_STEPS["orchestrator"]
            + AGENT_MAX_STEPS["collector"]
            + AGENT_MAX_STEPS["analyst"]
            + AGENT_MAX_STEPS["knowledge"]
            + AGENT_MAX_STEPS["report"]
            + AGENT_MAX_STEPS["reviewer"]
            + (AGENT_MAX_STEPS["trend"] if "趋势" in (goal or "") or "trend" in (goal or "").lower() else 0)
            + 30
        ),
        requires_human_review=True,
    )


def _normalize_text(text: str) -> str:
    return "".join(ch for ch in (text or "").lower() if ch.isalnum())


def extract_collect_params(goal: str, db: Any = None) -> dict[str, Any]:
    """从目标文本中提取采集参数（尽量少用 LLM）：
    - source_keys：目标中提到的信源 seed_key（归一化后做子串匹配）
    - max_items_per_source：形如「最多 5 条」「max_items=5」
    """
    params: dict[str, Any] = {}
    norm_goal = _normalize_text(goal)
    if norm_goal and db is not None:
        from sqlalchemy import select

        from app.db.models import Source

        keys: list[str] = []
        for source in db.scalars(select(Source).order_by(Source.id)).all():
            seed_key = (source.config or {}).get("seed_key") or ""
            normalized_key = _normalize_text(str(seed_key))
            if normalized_key and normalized_key in norm_goal:
                keys.append(str(seed_key))
        if keys:
            params["source_keys"] = keys
    count = extract_limit(goal)
    if count is not None:
        params["max_items_per_source"] = count
    return params


def extract_limit(goal: str) -> int | None:
    """从目标文本中提取条数限制（「最多 N 条」「max_items=N」）。"""
    m = _LIMIT_RE.search(goal or "")
    if not m:
        return None
    return int(m.group(1) or m.group(2))


# 订阅触发定向复核（TD-D24）：用确定性文本承载目标任务，经 Orchestrator 模板解析为 params
RECONCILE_TARGET_KEYS = ("article_ids", "entity_ids", "topic_ids")
_RECONCILE_TARGET_RES = {
    key: re.compile(rf"{key}=([0-9,]+)") for key in RECONCILE_TARGET_KEYS
}
MAX_RECONCILE_TARGETS = 20


def build_reconcile_goal(
    article_ids: list[int] | tuple[int, ...] = (),
    entity_ids: list[int] | tuple[int, ...] = (),
    topic_ids: list[int] | tuple[int, ...] = (),
) -> str:
    """生成定向复核目标文本；无有效目标时返回空串。"""
    parts: list[str] = []
    for key, values in zip(RECONCILE_TARGET_KEYS, (article_ids, entity_ids, topic_ids), strict=True):
        clean = sorted({int(value) for value in values if int(value) > 0})[:MAX_RECONCILE_TARGETS]
        if clean:
            parts.append(f"{key}=" + ",".join(str(value) for value in clean))
    if not parts:
        return ""
    return "知识定向复核 reconcile " + " ".join(parts)


def extract_reconcile_params(goal: str) -> dict[str, Any]:
    """从目标文本解析定向复核参数；无参数返回空 dict（保持全量 reconcile 语义）。"""
    g = goal or ""
    params: dict[str, Any] = {}
    for key in RECONCILE_TARGET_KEYS:
        match = _RECONCILE_TARGET_RES[key].search(g)
        if not match:
            continue
        ids = [int(part) for part in match.group(1).split(",") if part.strip().isdigit() and int(part) > 0]
        if ids:
            params[key] = sorted(set(ids))[:MAX_RECONCILE_TARGETS]
    if params:
        params["targeted"] = True
    return params


class OrchestratorAgent:
    name = "orchestrator"

    def __init__(
        self,
        *,
        settings: Settings | None = None,
        llm: LLMClient | None = None,
        tools: ToolRegistry | None = None,
    ) -> None:
        self.settings = settings or get_settings()
        self.llm = llm
        self.tools = tools or default_registry()

    def plan(self, ctx: AgentContext) -> OrchestratorOutput:
        intent = detect_intent(ctx.goal)
        if intent is not None:
            output = build_plan(intent, ctx.goal, self.settings)
            if intent in ("collect", "composite"):
                collect_params = extract_collect_params(ctx.goal, ctx.db)
                if collect_params:
                    nodes = [
                        n.model_copy(update={"params": {**(n.params or {}), **collect_params}})
                        if n.agent == "collector"
                        else n
                        for n in output.plan.nodes
                    ]
                    output = output.model_copy(update={"plan": Plan(nodes=nodes)})
            elif intent == "analyze":
                batch_limit = extract_limit(ctx.goal)
                if batch_limit is not None:
                    nodes = [
                        n.model_copy(update={"params": {**(n.params or {}), "limit": batch_limit}})
                        if n.agent == "analyst"
                        else n
                        for n in output.plan.nodes
                    ]
                    output = output.model_copy(update={"plan": Plan(nodes=nodes)})
            return output
        # 未命中模板：模型驱动规划（强模型 + 只读查询工具）
        if self.llm is None or not self.llm.available("strong"):
            raise PlanError("无法从目标中识别意图，且未配置可用的强模型（LLM_STRONG_*）")
        loop = AgentLoop(self.llm, self.tools, settings=self.settings, tier="strong")
        ctx.agent_name = "orchestrator"
        ctx.max_steps = min(ctx.max_steps, AGENT_MAX_STEPS["orchestrator"])
        result = loop.run(
            ctx,
            system_prompt=ORCHESTRATOR_SYSTEM_PROMPT,
            messages=[{"role": "user", "content": ctx.goal}],
            expect_json=True,
        )
        try:
            return OrchestratorOutput.model_validate(result.output)
        except ValidationError as exc:
            raise PlanError(f"Orchestrator 输出不符合 schema: {exc.errors()[:3]}") from None


def plan_to_dict(output: OrchestratorOutput) -> dict[str, Any]:
    return output.model_dump(mode="json")
