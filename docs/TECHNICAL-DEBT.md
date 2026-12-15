# AI Radar 技术债与遗留问题（TECHNICAL-DEBT）

> 最后更新：2026-12-15
> 范围：未实现功能、已知缺陷/遗留问题、规划级风险、后续补全计划。
> 关联：需求级状态见 `REQUIREMENT_TRACEABILITY_MATRIX.md`；排期与风险原始登记见 `IMPLEMENTATION-PLAN.md`；当前进度见 `PROGRESS.md`。
> 维护方式：新增技术债时分配 `TD-*` 编号并写清「现状 / 影响 / 优先级 / 补全计划 / 验收」；关闭时标注日期与验证证据，不直接删除记录。

## 0. 优先级定义

| 优先级 | 含义 |
|---|---|
| **P0** | 阻塞一期 MVP 验收或存在数据正确性/合规风险，优先处理 |
| **P1** | 一期收尾或上线前必须补齐，影响质量、可观测性或运维 |
| **P2** | 二期/三期范围，或可用人工流程临时替代 |
| **P3** | 体验优化、扩展能力，可延后 |

## 1. 未实现功能（按模块）

| 编号 | 功能 | 现状 | 影响 | 优先级 | 后续补全计划 / 验收 | 关联需求 |
|---|---|---|---|---|---|---|
| TD-01 | Knowledge Agent：事件聚类/归并、`article_topics`、实体归一强化、`knowledge_items` 四状态与「待证实」 | `PendingAgent` 占位；Analyst 已写 `articles`/`chunks`/实体关系 | 趋势无法按事件计数；知识无法沉淀与检索；复合任务在 knowledge 节点失败 | **P2（二期）** | 实现事件向量 + 标题/实体重叠归并（阈值样本校准）；补 `article_topics`；实体归一走 canonical + 别名 + 向量/LLM 合并；知识条目必须带 `knowledge_citations`；T3/T4 仅事件 `unverified`。验收：同事件多篇合并、每条知识可回溯 | FR-KB-01~05、FR-KB-07、NFR-TRACE-02/03 |
| TD-02 | 混合检索（关键词 + 向量 RRF）与 `/search` 接口 | **✅ 已关闭（2026-12-15）**：`app/services/search.py` + `/api/v1/search`，tsquery OR + 停用词 + 按文章去重，向量失败自动降级 | — | ✅ 关闭 | 已验收：`test_phase1_utils.py`、`test_phase1_db.py`、评估 Recall@5 100%（关键词通道） | FR-KB-06、FR-API-03 |
| TD-03 | 带引用问答 `/qa`（含流式） | **✅ 已关闭（2026-12-15）**：强模型 + 引用校验 + 无证据拒答；`/qa` 支持 SSE 事件（整段 delta） | 非 token 级流式（见 TD-D17） | ✅ 关闭 | 已验收：真实 LLM run 60 返回 2 条引用；集成测试覆盖 qa | FR-KB-07、FR-QA-02 |
| TD-04 | Report Agent：每日简报、周报、专题报告与 `report_citations` | 日报/周报模板已实现并进入 `reviewing`；专题与趋势解读未实现 | 强模型撰写的编辑视角待补 | **P1（部分）** | 专题报告、周报趋势解读与 LLM 编辑摘要；正文 `[n]` 对应 `report_citations` | FR-RPT-01~04 |
| TD-05 | Reviewer：事实校验、引用核查、去重校验、人工抽检 | **✅ 规则通道已实现（2026-12-15）**：引用/证据/去重校验 + 人工审核 API/前端 | LLM 语义事实核查仍缺 | **P1（部分）** | 补 LLM `fact_check`（基于证据片段逐条判定），保留规则通道 | FR-QA-01~04 |
| TD-06 | 资讯/文章/信源/报告/审核 API | **✅ 一期范围已实现**：articles/sources/reports/reviews/search/qa | knowledge/entities/topics/graph/evals API 未实现 | **P1（部分）** | 按 §7.3/§7.6 补知识库、实体、主题、图谱与评估 API | FR-API-02~07 |
| TD-07 | 前端业务页面 | **✅ 一期核心页面已实现**：资讯流/详情/检索问答/报告/信源/运行/审核 | 趋势、图谱、订阅仍为占位 | **P2（部分）** | 二期趋势看板、三期图谱与订阅页 | FR-FE-01~10 |
| TD-08 | 认证与 RBAC（JWT、`/auth/*`、`/me`） | `users` 表与配置就绪；接口与密码哈希未接 | API 无鉴权，不能多用户/上线 | **P1** | 邮箱密码 + JWT（access/refresh）、argon2 哈希、admin/editor/viewer 依赖；不开放注册 | NFR-SEC-01、FR-API-08 |
| TD-09 | Langfuse 轨迹埋点 T-01~T-24 | 清单已审核；代码未接入 | 无 trace/token/成本面板与评估联动 | **P1** | 按 `langfuse-trace-points.md` 先落必填项（Runtime/Collector/Analyst/Reviewer），`agent_steps` 与 generation 可互定位；token/成本口径一致 | NFR-OBS-01/03 |
| TD-10 | 评估集与回归（`eval_cases`/`eval_results`） | **✅ 检索评估 v1（2026-12-15）**：标题→原文 Recall@K + `eval_results` 落库；其他任务类型未建 | 模型/提示词回归门禁未覆盖摘要/分类/实体/问答 | **P1（部分）** | 扩充 summary/classification/entity/importance/qa 用例；接入 CI 门禁与对比报告 | NFR-QUAL-01/03 |
| TD-11 | Trend Agent 与外部信号（GitHub stars/forks、HN、指标与信号） | 仅有 `heat.py` 公式与表结构 | 二期的趋势、周报无数据来源 | P2 | 实现 `external_signals` 采集、每日指标幂等写入、`emerging/surging/declining/co_occurrence` 检测；结论必须带 evidence | FR-TRD-01~04 |
| TD-12 | 订阅与通知（站内/邮件/Webhook） | 表已建；无匹配/推送 | 三期能力缺失 | P2 | 订阅 CRUD、匹配打分、频率控制、签名与重试、去重；重大变化触发知识更新 | FR-SUB-01~03 |
| TD-13 | 实体/主题图谱页与图谱 API | 无 | 三期可视化缺失 | P2 | 实体详情、关系子图、共现查询；前端 ECharts graph | FR-API-04、FR-FE-04 |
| TD-14 | 政策类信源与更多信源 | 一期 15 源之外的未接入 | 三期覆盖不足 | P2 | 按 `sources.md` 逐批健康检查 + 合规评审后再启用；不通过不接入 | FR-COL-01、NFR-REL-01 |
| TD-15 | MCP Server 封装内部工具 | 未实现 | 外部 Agent 无法调用检索/查询能力 | P2 | 只读工具优先（search/get_article/get_trends），统一鉴权与限流 | 技术栈 MCP |
| TD-16 | Embedding 重建索引脚本 `reindex_embeddings.py` | 未实现；当前固定 1024 维 | 换模型时需手工改 `vector(1024)` 并重建，易出错 | **P1** | 按 `embedding_model` 重算 chunks/实体/知识向量；支持 dry-run、分批、断点；换维度时给出迁移步骤 | NFR-MODEL-01 |
| TD-17 | 每信源验收样本与 Playwright 适配器 | 无 `tests/fixtures/sources/`；HTML 为通用启发式 | 源改版时回归不足；JS 壳页（机器之心）无正文 | **P1** | 每源保存最小 HTML/XML/JSON 样本并单测解析；为机器之心等配置选择器或 Playwright；结构变化告警 | FR-COL-02、NFR-REL-01、NFR-TEST-01 |
| TD-18 | CI 实跑与真实模型 E2E 纳入流水线 | 工作流已就绪但未在托管平台运行；真实模型冒烟为手工 | 合并前缺少统一门禁 | **P1** | 在 git 远端启用 backend（ruff+pytest）/frontend/compose job；真实模型 E2E 用受控密钥按需触发，不阻塞常规 CI | DEV-08、NFR-TEST-01 |

## 2. 已知缺陷与遗留问题

| 编号 | 问题 | 现状与影响 | 优先级 | 处理计划 / 临时缓解 |
|---|---|---|---|---|
| TD-D01 | L4 去重只比较首 chunk 最近邻 | 长文或首段模板化时可能漏判/误判；跨语言改写召回不足 | P1 | 改为多 chunk 最大相似度/质心比较；用真实转载样本校准阈值（当前 0.95）；保留 `duplicate_of` 审计 |
| TD-D02 | Analyst 未写 `article_topics` | 主题维度缺失，趋势只能依赖实体/分类 | P1 | 随 Knowledge Agent 实现主题归并；Analyst 输出候选标签作为输入，不重复落库 |
| TD-D03 | 实体归一仅 canonical + 别名精确匹配 | 同一实体不同写法可能重复建档 | P1 | Knowledge Agent 增加向量相似 + 强模型判定合并；保留 `merged_into`；补人工合并入口 |
| TD-D04 | token 预算按「篇」检查，不在单篇中途强制 | 单篇多阶段调用可能小幅超出批次预算 | P2 | 在 `_llm_json` 每次累计后检查并抛 `BudgetExceeded`；或按阶段预留预算 |
| TD-D05 | 真实模型 JSON 截断 | 已在重试时放宽 `max_tokens`（上限 6000）并提示压缩结构，但超长输出仍可能失败 | P1 | 控制输入正文与抽取数量；监控 `agent_steps` 错误率；必要时拆分抽取调用或使用更稳的 JSON 模式 |
| TD-D06 | 失败节点恢复为「新线程重跑」 | 不是从失败节点精确续跑，可能重复已完成节点 | P2 | 细化 LangGraph 检查点与节点幂等；对写库节点使用唯一键/幂等 upsert |
| TD-D07 | HTML 采集为通用启发式 | GitHub Trending 混入非仓库链接；机器之心为 JS 壳页；作者/发布时间常缺失 | P1 | 站点级选择器配置；Playwright 渲染；元数据兜底与缺失告警 |
| TD-D08 | 本地 LLM 请求未绕系统代理 | 仅 Embedding 客户端对 localhost/host.docker.internal 关闭 `trust_env`；本机代理开启时，本地 Ollama LLM 仍可能 502 | P2 | 将 `app/core/http.py` 的本地地址判断复用到 `LLMClient`（按 URL 选择 client）；文档标注代理注意事项 |
| TD-D09 | 中文关键词检索依赖应用层 jieba + `simple` 配置 | 已改为 tsquery OR + 停用词过滤，提升问句召回；仍无词干/同义词 | P2 | 评估 jieba 自定义词典与同义词；中文样本评测；必要时考虑 `zhparser`/`pg_jieba` |
| TD-D17 | 问答 SSE 为整段 delta | `/qa?stream=true` 先完成生成再一次性推送 answer，不是逐 token 流式 | P2 | LLM 客户端增加流式接口，按 token 转发 SSE；前端逐字渲染 |
| TD-D16 | 复合任务的 trend/knowledge 节点失败 | report/reviewer 已实现；复合计划涉及趋势或 knowledge 时仍因占位 Agent 失败 | P2（随 TD-01/TD-11） | 实现 Knowledge/Trend 后替换 `PendingAgent`；计划阶段对未实现节点返回可读错误 |
| TD-D10 | 长文只分析/索引前 12000 字 | 超长文章尾部事实与检索内容缺失 | P2 | 分块阶段可超过分析上限：摘要用截断正文，向量化覆盖全文（需评估成本）；或分段摘要 |
| TD-D11 | 快照保留 180 天仅配置 | 无清理任务，MinIO 可能持续增长 | P2 | 增加 Celery maintenance 任务按 `s3_snapshot_retention_days` 清理，并记录审计 |
| TD-D12 | 本地 PostgreSQL trust 认证 | 仅适用于本机；端口已绑定 127.0.0.1，但上线前必须改密码 | P1（上线前） | 生产启用 `scram-sha-256` + 密码/密钥管理；更新 `DATABASE_URL` |
| TD-D13 | 环境相关未验证项 | 前端 Docker 镜像因 node 镜像拉取超时未构建；MinIO 使用替代镜像；CI 未实跑 | P2 | 网络可用时补构建；确认生产镜像来源；启用 CI |
| TD-D14 | 真实模型冒烟未自动化 | `smoke_analyst.py` 手工执行，消耗费用 | P2 | 定时/按需在隔离环境运行，记录 run_id 与结果；不纳入每次 PR 阻塞门禁 |
| TD-D15 | `agent_runs.checkpoint` 与 PostgresSaver 双份状态 | 以 checkpointer 为恢复依据，摘要字段用于 API 展示，存在口径不一致风险 | P2 | 明确唯一事实源；finalize 时只写摘要并校验一致性 |
| TD-D16 | 复合任务的 trend/knowledge 节点失败 | report/reviewer 已实现；复合计划涉及趋势或 knowledge 时仍因占位 Agent 失败 | P2（随 TD-01/TD-11） | 实现 Knowledge/Trend 后替换 `PendingAgent`；计划阶段对未实现节点返回可读错误 |

## 3. 规划级风险跟踪

| 风险 | 影响 | 可能性 | 现有缓解 | 残余风险 / 后续动作 |
|---|---|---|---|---|
| 信源改版 / RSS 失效 | 采集中断、漏资讯 | 高 | robots/限速/失败停用；健康检查脚本；通用适配器 | 缺每源验收样本与结构变化告警（TD-17） |
| 抓取合规（robots/版权/限速） | 法律与封禁 | 中 | robots 强制校验、UA、默认不存全文、付费墙不接入 | 需在上线前做合规复核；快照清理（TD-D11） |
| LLM 幻觉 | 摘要/知识/报告不忠实 | 中 | 要点证据逐字校验；低分不深度分析；Reviewer 设计 | Reviewer 未实现（TD-05）；趋势/知识证据链未覆盖 |
| 成本超预算 | 运营成本失控 | 中 | 小模型粗筛、模型路由、token/步数预算、`agent_runs` 计量 | 无 Langfuse 成本面板（TD-09）；单篇预算非硬中断（TD-D04） |
| 中文检索效果 | 关键词召回低 | 高 | jieba 写入 `tsv`；tsquery OR + 停用词；RRF 融合与检索评估 v1 已上线 | 同义词/词干与中文评测样本不足（TD-D09） |
| 更换 Embedding 模型 | 停机/数据不一致 | 低 | 1024 维统一、`embedding_model` 字段 | 无重建脚本（TD-16） |
| 外部 API 限速/不可用 | 信号缺失 | 中 | GitHub Token、退避重试 | 趋势信号采集未实现（TD-11） |
| 事件聚类阈值不准 | 趋势失真 | 中 | 阈值配置化、保留人工合并设计 | 未实现，需真实样本校准（TD-01） |
| 政策/更多信源合规不确定 | 三期范围波动 | 中 | 分批健康检查 + 合规评审后再接入 | 未开始（TD-14） |
| 小团队排期风险 | 延期 | 中 | 分期交付、非核心后移 | 以 `PROGRESS.md` 与 RMT 跟踪，避免跨期堆积 |
| 本机代理 / 网络环境 | 本地模型调用 502 | 中 | Embedding 本地地址绕代理；冒烟脚本 | 本地 LLM 未覆盖（TD-D08） |
| CI 未实跑 | 合并质量无统一门禁 | 中 | 本地等价命令通过 | 启用托管 CI（TD-18） |

## 4. 后续补全计划（按优先级）

### P0：一期 MVP 收尾（已完成）

- 混合检索/问答（TD-02/03）、日报/周报与引用（TD-04）、Reviewer 规则与人工审核（TD-05）、业务 API（TD-06）、前端核心页面（TD-07）均已完成，验收证据见 `PROGRESS.md` §3.1。
- 一期验收链路「采集 → 分析 → 入库 → 检索问答 → 每日简报」可跑通；引用可回溯；报告进入人工审核。

### P1：上线前质量与运维

1. 认证与 RBAC（TD-08）、Langfuse 埋点（TD-09）。
2. 评估集扩充到 summary/classification/entity/qa（TD-10）、每信源验收样本与 Playwright（TD-17）。
3. `reindex_embeddings.py`（TD-16）、L4 多 chunk 判重（TD-D01）、实体归一强化（TD-D03）。
4. LLM 语义事实核查（TD-05）、token 级 SSE（TD-D17）。
5. CI 实跑与真实模型按需回归（TD-18）。
6. 生产数据库认证与快照清理（TD-D12、TD-D11）。

### P2/P3：二期与三期

1. Knowledge Agent（TD-01）：事件聚类、主题、知识条目与待证实规则。
2. Trend Agent 与外部信号（TD-11）→ 趋势看板与周报深化。
3. 订阅通知（TD-12）、图谱页与 API（TD-13）。
4. 政策/更多信源（TD-14）、MCP Server（TD-15）。
5. 检索分词优化、长文索引、代理与恢复机制细化（TD-D08/09/10、TD-D06）。

## 5. 关闭标准

- 功能类技术债：有可执行测试（单元/集成/真实模型冒烟之一或组合）+ 文档状态同步（`PROGRESS.md`、RMT）后关闭。
- 缺陷类技术债：注明复现条件、修复提交/文件位置、回归测试与验证命令。
- 风险类：风险消除或降至可接受，并在 `IMPLEMENTATION-PLAN.md` 更新应对措施。
- 不在本文件删除历史记录；关闭项保留编号与结论，便于追溯。
