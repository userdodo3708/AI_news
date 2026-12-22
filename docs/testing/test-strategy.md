# 测试策略（Test Strategy）

> 需求依据：NFR-TEST-01、NFR-QUAL-01、NFR-REL-01、FR-QA-01~04；计划基线：`plans/archive/development-plan-v0.5.md` §13。当前基线：**350 passed（322 单元 + 28 DB 集成）**，ruff、前端 typecheck/build 通过，CI 最新实跑 run `50632241676`（2026-12-20，350 passed）。

## 1. 测试金字塔

```text
         ┌─────────────────────────────┐
  L5     │ 真实模型 E2E / 评估回归（手工/可选CI）│  smoke_*.py, eval_regression.py --judge
         ├─────────────────────────────┤
  L4     │ 流水线集成（真实 PostgreSQL+pgvector）│  tests/integration/*_db.py（28 例）
         ├─────────────────────────────┤
  L3     │ 契约/解析样本（每信源 fixtures）     │  test_source_fixtures.py（25 源）
         ├─────────────────────────────┤
  L2     │ 单元测试（函数/权限/评分/指标）      │  tests/unit/*（322 例）
         └─────────────────────────────┘
```

## 2. 各层范围与通过标准

| 层 | 范围 | 工具/方式 | 通过标准 |
|---|---|---|---|
| 单元 | URL 规范化、SimHash/L4、证据校验、评分、热度、趋势规则、订阅匹配、评估指标、认证/RBAC、安全校验、定价、观测、MCP、健康检查 | pytest + fakes | 全绿；新增逻辑有对应断言 |
| 信源样本 | 18 个信源解析（RSS/Atom/GitHub JSON/HTML、GBK、分页、JS 壳页、元数据兜底） | fixtures + pytest | 每源至少 1 样本通过 |
| DB 集成 | 采集落库、分析流水线、混合检索/问答、事件/主题/知识、趋势、订阅通知、质量基线（多 chunk 判重/实体向量/话题） | pytest `-m db` + 本地/CI PostgreSQL(pgvector) | `RUN_DB_TESTS=1 pytest -q` 全绿 |
| 前端 | 类型与构建 | `npm run typecheck && npm run build` | 16 路由构建通过 |
| 评估回归 | qa/summary/classification/entity_extraction/dedup/importance_rank | `scripts/eval_regression.py` + `--judge`（可选） | 不劣于基线；CI `--compare` 回退 > 0.05 失败 |
| 真实 E2E | 完整验收语句链路、真实信源 + 真实模型 | `smoke_analyst.py`、手动 composite run | 产出文章/事件/知识/报告/引用齐全且可回溯 |
| 健康回归 | 信源 robots/可达/解析/结构指纹 | `scripts/source_healthcheck.py` | 启用信源无 broken；结构变化告警 |

## 3. CI 门禁（.github/workflows/ci.yml）

| Job | 内容 |
|---|---|
| `backend` | ruff + 单元 `pytest -q -m "not db"` |
| `backend-db` | pgvector:pg16 服务 + 执行 `schema.sql` + `pytest -q` + 评估门禁（无历史批次自动跳过） |
| `frontend` | `npm ci` + typecheck + build |
| `compose-config` | 默认与 `--profile frontend` 的 compose config 校验 |
| `llm-smoke`（可选） | `workflow_dispatch` 勾选且配置 `LLM_*` Secrets 时运行 `smoke_llm.py --skip-embedding` |

实测记录（2026-12-22）：仓库 Repository secrets 配置 `LLM_*` 后手动触发 run `50943342560`（`run_llm_smoke=true`），5 个 job 全部 success；`Optional real-LLM smoke` 未走跳过分支，三档模型均返回 `pong`（small 510ms / medium 467ms / strong 411ms），汇总 `{'ok': 3, 'fail': 0, 'skipped': 0}`。

## 4. 质量指标与评估机制

- 评估数据表：`eval_cases`（`label_source`: human / baseline / model）、`eval_results`（`model_version`、`prompt_version`）。
- 标注工作流：`eval_labels.py` 导出工作表（含预测）→ 人工复核 → 导入 → `--promote` 提升金标 → `--summary` 统计。
- 基线口径：未完成人工金标前，只报告产出基线；不得将 baseline/model 标签结果对外宣称准确率。
- 阈值校准：`calibrate_thresholds.py` 扫描 L4 与事件归并阈值；样本不足给 warning，调整默认值前人工确认。
- 性能：`perf_report.py`（端到端 P50/P95/P99、样本不足标记 `insufficient_samples`）。
- 在线质量：`reviews` 记录 citation_check / dedup_check / fact_check / human_review；人工审核回写 Langfuse score。

## 5. 缺陷与回归原则

1. 每个线上缺陷先补一个最小失败测试再修复；修复后回归清单（[regression.md](regression.md)）加上对应项。
2. 测试不得依赖真实网络、真实 LLM 或密钥；外部调用用 `tests/fakes.py`。
3. 评估/门禁失败不允许通过降低阈值或跳过测试「修复」；确需调整必须记录理由并走人工确认。
4. 测试结果与命令写入变更记录 `test-plan.md` 与 `docs/changes/`。

## 6. 子文档

- [regression.md](regression.md)：按改动类型的回归测试清单
- [test-cases/README.md](test-cases/README.md)：用例索引
- [test-cases/unit.md](test-cases/unit.md)、[integration.md](test-cases/integration.md)、[source-fixtures.md](test-cases/source-fixtures.md)、[eval.md](test-cases/eval.md)
