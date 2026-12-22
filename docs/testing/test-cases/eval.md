# 评估回归用例与流程（eval_cases / eval_results）

> 脚本：`backend/scripts/eval_regression.py`、`eval_labels.py`、`calibrate_thresholds.py`、`perf_report.py`；指标函数：`backend/app/services/evaluation.py`。

## 1. 六类评估任务

| task_type | 指标 | 目标值（建议） | 说明 |
|---|---|---|---|
| `qa` | Recall@K（引用命中文章） | Recall@10 ≥ 85% | 问题 + 标准引用文章 |
| `summary` | 要点证据可定位率；`--judge` 追加 LLM 忠实度 | 可定位 100%；忠实度 ≥ 95% | 证据逐字校验 + LLM 判定 |
| `classification` | accuracy / macro-F1（`--judge` 重跑比对） | 准确率 ≥ 90% | 覆盖 9 类 + other |
| `entity_extraction` | 实体落地率、关系合法率（/ P/R/F1） | 实体 F1 ≥ 85% | 文本落地与合法谓词 |
| `dedup` | 精确率、召回率 | P ≥ 95%，R ≥ 90% | 文章对标签；当前多为负例 |
| `importance_rank` | NDCG@10 / Spearman | Spearman ≥ 0.7 | 排序与人工/基线标注一致性 |

历史实测（2026-12-16，基线段，`label_source=baseline/model`，不构成金标结论）：
- qa Recall@5 = 100%（本地向量通道）
- summary 证据可定位 100%，LLM 忠实度 91.9%
- classification accuracy 77.8% / macro-F1 0.698
- entity 落地率 92.7%，关系合法率 100%
- dedup 20 负例全对（无正例，P/R 不适用）
- importance_rank NDCG@10 = 0.9176

**人工金标 v1（2026-12-22，标注人 userdodo3708，AI 辅助逐条原文核对）**：

- 规模：64 条 `label_source=human`（dedup 30 / qa 9 / summary 9 / classification 9 / entity_extraction 6 / importance_rank 1），覆盖本地 9 篇真实文章；每条附核对依据于 `notes`。
- 标注修正：classification 2 条（article 23 `research→paper`、article 29 `tool→application`）；entity 3 条（删非实体论文标题、删正文外作者名、`Gemma-2-9B`/`GPT-4o-mini` 按原文归一）；summary 9 条升级为 point+evidence 富格式（45 条证据全部经程序校验为原文逐字片段）；importance_rank 以编辑判断替换自洽基线排序。
- 同批全量评估（140 例含 baseline 与合成夹具，`--task all --judge`，deepseek 系列真实模型）：qa Recall@5=0.4667；summary 证据可定位 100%、LLM 忠实度 87.8%；classification accuracy 53.3%（受 6 条合成夹具 baseline 误标拖累）；entity 落地率 92.7%；dedup 20 负例全对；importance_rank Spearman=-0.01（NDCG@10=0.88）。
- `--compare --label-source human --json` 已可输出人工金标维度报告（qa/summary/classification/entity 四维对比，dedup/importance 尚不足两批次）。
- 已知限制：dedup 金标暂无正例（唯一正例对来自合成夹具已剔除，待真实转载补充）；qa case 5/6 召回失败为检索问题而非标注问题；合成夹具文章（id 506-511）衍生的 76 条用例保留为 baseline 不进金标。

> NFR-QUAL-03 目标值仍未全部达成（分类准确率、Spearman 等低于目标，且样本量小），状态保持 ⬜，以上为首批金标实测基线。

## 2. 运行与批次对比

```bash
cd backend
# 生成/扩量用例（按信源轮转；有金标优先 human）
python scripts/eval_regression.py --seed --seed-limit 50 --label-source auto

# 单类任务
python scripts/eval_regression.py --task qa --limit 20 --top-k 5
python scripts/eval_regression.py --task summary --judge

# 与上一批次对比并设置门禁（回退 > 0.05 退出码 2）
python scripts/eval_regression.py --compare --fail-on-regression --max-regression 0.05
```

- 每次运行使用 `model_version + prompt_version` 标识批次，结果追加写入 `eval_results`。
- CI `backend-db` 自动执行门禁；无历史批次时跳过（`insufficient_batches`）。

## 3. 标注工作流（人工金标）

```bash
python scripts/eval_labels.py --export eval-worksheet.jsonl --with-predictions
# 人工复核 worksheet 中的 expected/labels
python scripts/eval_labels.py --import eval-worksheet.jsonl
python scripts/eval_labels.py --promote --task classification   # 提升为 human 金标
python scripts/eval_labels.py --summary
```

- `eval_cases.label_source`：`human` / `baseline` / `model`（迁移 0003）；索引 `(task_type, label_source)`。
- 2026-12-22 已完成首批人工金标 64 条（见 §1「人工金标 v1」）；CI 门禁切换为 `--label-source human` 待团队确认最小规模后执行。

## 4. 阈值校准与性能

- `scripts/calibrate_thresholds.py --dry-run`：扫描 L4 判重阈值与事件归并阈值；样本不足输出 warning；调整默认值前必须人工确认。
- `scripts/perf_report.py --days 14`：端到端 `analyzed_at − fetched_at` 的 P50/P95/P99、按日聚合、目标判定（样本不足 100 条标记 `insufficient_samples`）。

## 5. 触发回归的时机（强制）

- 更换 LLM 模型或 Embedding 模型；
- 修改任何提示词版本；
- 修改评分权重/阈值、热度系数、判重/事件阈值、检索策略；
- 准备发布/上线前。
