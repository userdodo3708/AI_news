# 014 Design

- 报告类型：`REPORT_TYPE_LABELS["topic"]` 启用；`resolve_period("topic")` 默认近 14 天。
- 渲染 `_render_topic_report`：标题 `AI Radar 专题报告｜{focus}｜{start} ~ {end}`；章节：编辑摘要、时间线（按发布日期升序）、对比与观察（引用/标题/来源/分类/评分/要点表）、待证实（T3/T4）、引用列表；`items` 顺序即引用编号 `[n]`，与 `report_citations` 一一对应。
- 编辑摘要 `_topic_editorial`：强模型（`TOPIC_EDITOR_SYSTEM`，`report.topic_editor.v1`）输入编号材料，输出纯文本；校验 `[n]` 非空且全部在 1..len(items) 内；非法/失败/不可用降级确定性模板（最高分文章 `[1]`）；记录 `agent_steps(tool_name=topic_editorial)` 与 tokens/cost，复用 T-18 span metadata（`generation_method=llm_editorial|template`、`model_version`、`prompt_version`）。
- 编排：`report_type_from_goal` 识别「专题」；`extract_report_params` 解析 `topic_id=N` 与冒号后的 focus；`build_plan("report")` 将 params 传入 Report Agent。
- API：`POST /api/v1/reports` 支持 `report_type="topic"`、`topic_id`、`focus`；前端报告页新增「生成专题报告」按钮与类型标签。
- 选取：`topic_id` 优先；无 topic_id 时 focus 作为关键词过滤标题/摘要；`min_score` 默认 40，最多 30 篇。
