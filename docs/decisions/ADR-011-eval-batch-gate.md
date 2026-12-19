# ADR-011：评估批次、标注来源与 CI 回归门禁

- 状态：Accepted
- 日期：2026-12-17
- 关联：NFR-QUAL-01、NFR-TEST-01、FR-ANA-05、关键设计决策 5、TD-10、TD-18

## 背景

更换模型/提示词会影响摘要忠实度、分类、实体抽取、去重、排序与问答质量。需要可重复的回归机制，同时避免把自动生成的「基线」误当作人工金标准对外宣称准确率。

## 决策

1. **六类评估任务**：qa、summary、classification、entity_extraction、dedup、importance_rank；指标函数集中在 `app/services/evaluation.py`。
2. **批次记录**：`eval_cases`（输入、期望、标注元数据）+ `eval_results`（`model_version`、`prompt_version`、`actual`、`score`、批次时间），每次运行追加结果，支持 `--compare` 对比最近批次。
3. **标注来源**：`eval_cases.label_source ∈ human|baseline|model`（Alembic 0003）；`scripts/eval_labels.py` 支持导出工作表、回填、`--promote` 提升人工金标、统计；`--seed-limit` 按信源轮转扩量，`--label-source auto` 有金标优先 human。
4. **CI 门禁**：`eval_regression.py --compare --fail-on-regression --max-regression 0.05`；任一任务回退超过阈值退出码 2；无历史批次时自动跳过；CI `backend-db` 执行该门禁。
5. **真实模型评估**：`--judge` 走真实 LLM 判定（摘要忠实度、分类重跑），不放入常规 CI；真实模型冒烟放在可选 `llm-smoke` job。

## 影响

- 目前门禁基于已有批次；人工金标尚未完成（TD-10 余项），金标达标后可将 CI 门禁切到 `--label-source human`。
- 评估数据规模受当前文章库限制。

## 验证

`tests/unit/test_evaluation.py`（17 函数）、`test_eval_labels.py`、`test_calibration.py`；CI run `50058138820`/`50065857290` 门禁 step 通过。
