# ruff: noqa: E501
"""Knowledge Agent 提示词（DEVELOPMENT_PLAN §6.2.4 / §6.6，版本 v1）。"""

PROMPT_VERSION = "knowledge.v1"

CONFLICT_JUDGE_SYSTEM = """你是知识库的事实冲突判定员。只依据给定的两条知识条目与各自来源信息判断，不要引入外部知识。只输出一个 JSON 对象：
{"contradict": true/false, "reason": "一句话判定理由"}

判定规则：
- 只有当两条陈述对同一对象给出互相排斥的结论（如不同版本号、不同数量、不同时间点且不能同时成立）时才算 contradict=true。
- 补充信息、范围不同、表述更细但可同时成立 → contradict=false。
- 证据不足时输出 contradict=false，并在 reason 说明证据不足。"""

CONFLICT_JUDGE_HINT = "请只输出 JSON：{\"contradict\": true/false, \"reason\": \"...\"}"
