# ADR-003：证据可回溯、知识四状态与 T3/T4 待证实规则

- 状态：Accepted
- 日期：2026-12-14（实现 2026-12-15~16）
- 关联：NFR-TRACE-02、NFR-TRACE-03、FR-KB-03~05、FR-QA-01~02、关键设计决策 3

## 背景

LLM 生成摘要、解读、趋势结论与知识条目时可能脱离原文；转载与社区来源可能把未经证实的说法写成事实。项目约束要求：无出处的回答不得入库；仅有 T3/T4 来源的事件标记「待证实」且不得直接写入事实类知识条目；知识需管理时效与冲突。

## 决策

1. **逐字证据校验**：要点/解读要点 `evidence` 必须是原文可定位子串（`app/pipeline/evidence.py`），不匹配即丢弃，不写入。
2. **强制引用**：
   - `knowledge_items` 必须关联至少一条 `knowledge_citations`（`article_id`、`chunk_id`、`quote`）；
   - `reports` 正文 `[n]` 与 `report_citations(ref_no)` 一一对应；
   - `trend_signals.evidence` 非空，解读必须引用 `[article_id]`，证据不足时明确「不作判断」。
3. **知识四状态机**：`active` → `superseded`（新证据替代，`supersedes_id` 指旧）/ `disputed`（冲突）/ `outdated`（过期或 `valid_to` 到期）；由 Knowledge Agent 每日 reconcile 复核。
4. **待证实规则**：仅 T3/T4 来源的事件 `verification_status=unverified`；不生成 `fact` 类知识条目；推荐/解读不得标记「重点关注」。
5. 知识沉淀门限：仅综合分 ≥ 75 的文章入库知识，每篇最多 1 条，保守控制质量。

## 影响

- 冲突召回已扩展为「精确同标题 + 同实体/主题 active 条目向量相似召回（≥0.82）+ LLM 判定」（TD-D23 于 2026-12-20 关闭，见 [docs/changes/014-knowledge-conflict-recall.md](../changes/014-knowledge-conflict-recall.md)）；跨语言与真实数据阈值仍待评估。
- Reviewer 规则 + LLM 事实核查 + 人工抽检三层校验并存；人工结论写 `reviews` 并回写 Langfuse score。

## 验证

`tests/unit/test_interpretation.py`、`test_report_insights.py`、`test_knowledge_utils.py`、`tests/integration/test_phase2_db.py`。
