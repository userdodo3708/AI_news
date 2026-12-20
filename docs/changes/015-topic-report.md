# 015 专题报告模板与 LLM 编辑摘要（TD-04）

- 关联：`/changes/completed/014-topic-report/`；阶段 4 任务 #10（P2）；FR-RPT-03/04、TD-04；ADR-003
- 时间：2026-12-20

## 背景与目标

补齐「专题综述」与编辑视角：新增专题报告类型，支持按主题或关键词组织近期资讯，输出编辑摘要、时间线、对比表与编号引用；LLM 只依据编号材料写摘要并校验引用，失败降级模板。

## 技术方案

1. 提示词：`app/prompts/report.py` 新增 `TOPIC_EDITOR_SYSTEM` / `TOPIC_EDITOR_PROMPT_VERSION = "report.topic_editor.v1"`（只依据编号材料、每个结论带 `[n]`、不引入外部事实、中文纯文本）。
2. `app/agents/report.py`：
   - `resolve_period("topic")` 默认最近 14 天；
   - `_render_topic_report`：编辑摘要、时间线（发布日期升序）、对比与观察表（引用/标题/来源/分类/评分/要点）、待证实、引用列表；
   - `_topic_editorial`：强模型按编号材料生成摘要，校验 `[n]` 非空且全部 ≤ 材料数；失败/不可用/非法引用降级确定性模板（最高分文章 `[1]`）；记录 `agent_steps(tool_name=topic_editorial)`、tokens/cost；复用 T-18 span metadata `generation_method=llm_editorial|template`、`model_version`、`prompt_version`；
   - `_select_articles` 支持 `focus` 关键词过滤（仅 topic 且无 `topic_id` 时生效；有 `topic_id` 时 focus 仅作标题标签）；`topic_id` 优先。
3. 编排：`report_type_from_goal` 识别「专题」；`extract_report_params` 解析 `topic_id=N` 与冒号后的 focus；`build_plan("report")` 传入 params（非专题移除 topic_id）。
4. API：`POST /api/v1/reports` 支持 `report_type="topic"`、`topic_id`、`focus`；生成 goal 形如 `生成专题报告 topic_id=5：focus`。
5. 前端：`createReport` 支持 `topic` 与 `topicId`；报告页新增「生成专题报告」按钮与 `topic` 标签颜色。

## 影响分析

- 数据库：无 schema 变更；`reports(report_type="topic")` + `report_citations` + 可选 `topic_id`。
- 成本：专题报告额外一次强模型编辑摘要调用（max_tokens=400），失败/不可用不阻断。
- 兼容：daily/weekly 行为不变；API 新增可选字段向后兼容。

## 验证证据

- 单元 `test_report_insights.py` 新增 2 例（专题渲染/编辑摘要/时间线顺序/空报告/默认周期）；`test_orchestrator.py` 新增 1 例（专题 goal 识别与 params）。
- 集成 `test_topic_report_db.py`（2 例）：
  - FakeLLM 返回合法 `[1][2]` 摘要 → `editorial_method=llm`，正文含编辑摘要/时间线/对比，`report_citations` = 1..2，`agent_steps` 含 `topic_editorial` 与 `generate_report`；
  - LLM 不可用 → `editorial_method=template`，摘要含 `[1]`，引用 2 条。
- 前端 `npm run typecheck` 与 `npm run build` 通过。
- 全量：**350 passed**（322 单元 + 28 DB 集成），ruff 通过。

## 遗留

- 日报/周报的 LLM 编辑视角未启用（仍为确定性模板）；专题报告暂未做跨专题对比或自动导出。
