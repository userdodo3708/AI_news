# AI Radar：AI 资讯情报智能体

> 由原 LeadPilot（AI 销售与营销智能体）改造而来。项目名为暂定，可随时替换。
> 配套文件：`schema.sql`（数据库结构）、`sources.md`（信源清单与分级）。

【项目背景】
此项目是一个 AI 资讯情报智能体，自动抓取 AI 领域的最新资讯（论文、模型发布、开源项目、融资、政策、技术博客），经过去重、分类、摘要、实体抽取后沉淀为可检索的知识库，并持续产出趋势分析、日报与周报，实现一套完整的资讯采集、知识沉淀与趋势洞察系统。

最终实现：告诉 Agent [帮我抓取过去 7 天 AI Agent 方向的重要资讯，整理入库，分析本周趋势，并生成周报]，Agent 自动完成整个流程

【核心功能】

1. 资讯采集（Collector）
   - 按信源清单定时抓取 RSS、API 与网页，覆盖 arXiv、官方博客、GitHub、Hugging Face、Hacker News、科技媒体等。
   - 提取正文、标题、作者、发布时间等元数据。
   - 多级去重：URL 规范化、内容哈希、SimHash 近重复、向量相似度。
   - 遵守 robots.txt 与请求频率限制，记录每次抓取的状态与失败原因。
2. 内容理解与价值评分（Analysis & Scoring）
   - 自动分类（模型、论文、工具、开源、融资、政策、应用、基础设施等）。
   - 生成忠实摘要与要点，每个要点附原文证据。
   - 抽取实体与关系（公司、模型、人物、技术、仓库、论文、基准）。
   - 根据重要性、新颖度、来源可信度综合评分，低分内容不进入深度分析。
3. 知识沉淀（Knowledge Base）
   - 文章、实体、主题、事件、关系的结构化存储。
   - 同一事件的多篇报道合并为一个事件，以事件为单位统计热度。
   - 沉淀事实、定义、时间线等知识条目，带版本、有效期与可信度。
   - 新旧知识冲突时标记 superseded 或 disputed，过期知识标记 outdated。
   - 每条知识都可回溯到原文出处。
   - 支持语义加关键词的混合检索与带引用的问答。
4. 趋势分析（Trend Analysis）
   - 按主题与实体生成每日热度指标。
   - 热度综合事件数、来源权重、GitHub star 增速、社区讨论量。
   - 发现新兴话题、异常飙升与衰退，识别实体共现与技术演进脉络。
   - 趋势结论必须附证据文章，不允许无出处的判断。
5. 知识生成（Report Generation）
   - 单条资讯解读与重点推荐。
   - 每日简报、每周周报、专题综述。
   - 所有报告带编号引用，对外展示附原文链接。
6. 持续追踪（Subscription & Tracking）
   - 用户可订阅主题、实体、关键词或信源。
   - 有新进展且分数达标时按频率推送（站内、邮件、Webhook）。
   - 订阅对象出现重大变化时自动更新相关知识条目。

【技术栈】

| 层级     | 技术选型                         | 用途                                   |
| -------- | -------------------------------- | -------------------------------------- |
| 后端     | Python + FastAPI                 | API 服务                               |
| Agent    | 自定义 Agent Loop                | 核心执行循环                           |
| 编排     | LangGraph                        | 状态流转、断点恢复、人工抽检           |
| LLM      | GPT / Claude / DeepSeek          | 推理、摘要、抽取（按任务做模型路由）   |
| 数据库   | PostgreSQL                       | 元数据、实体、事件、时间序列、任务记录 |
| 向量检索 | pgvector（默认 1024 维）         | 文章分块、实体、知识条目的语义检索     |
| 抓取     | feedparser / trafilatura / Playwright | RSS 解析、正文提取、动态页面渲染  |
| 搜索     | 搜索 API                         | 补充发现新来源与热点                   |
| 趋势     | pandas + BERTopic / HDBSCAN      | 时间序列统计、话题聚类与新兴话题发现   |
| 对象存储 | S3 兼容存储                      | 原文快照（仅内部使用）                 |
| 工具协议 | MCP                              | 扩展外部工具                           |
| 异步任务 | Celery + Redis + Celery Beat     | 定时抓取、后台任务、延迟任务           |
| 前端     | React + Next.js                  | 资讯与知识库管理界面                   |
| 可观测性 | Langfuse                         | Trace、Token、成本、评估               |

Embedding 模型需支持中英文混合检索（建议 bge-m3 或同级模型），更换模型时必须同步修改所有 `vector(1024)` 字段并重建索引。

【项目约束】

- Orchestrator 使用模型驱动的 Agent Loop，外围由 Runtime 管理执行、状态、工具权限和恢复机制

- 统一的知识数据层管理资讯、实体、事件与知识状态，专业 Agent 通过工具读取和更新数据

- 状态流转由 LangGraph 负责，Agent Loop 只负责单个节点内的推理与工具调用，二者不重复管理同一份状态

- 摘要、要点、趋势结论和知识条目必须可回溯到原文，无出处的内容不得入库

- 默认只存摘要与元数据（`sources.store_full_text=false`），原文快照仅内部使用，对外展示附原文链接

- 抓取必须遵守 robots.txt、域名限速与明确的 User-Agent；连续失败的信源自动停用并告警

- 低价值内容走小模型粗筛，仅高分内容进入深度分析；每次任务设置 token 预算与最大步数

- 仅有 T3/T4 来源的事件标记为「待证实」，不得直接写入事实类知识条目

- 项目关键节点进行轨迹埋点，先列出符合langfus评估的轨迹位置信息进行人工审核，符合条件后并入项目规范

- 项目执行依据计划文档来生成，如果需要额外信息先进行人工审核，不得自行编造

  ​

【架构设计】

 **Research Orchestrator + 多个专业 Worker + 共享知识数据层** 的架构



**用户指令 / 定时任务 / 订阅触发**

抓取资讯、分析趋势、生成报告、追踪主题

**Research Orchestrator**

意图识别 · 任务规划 · 依赖分析 · 调度



**Collector Agent**

多源抓取、正文提取、去重

**Analyst Agent**

分类、摘要、实体与关系抽取、重要性评分

**Knowledge Agent**

入库、事件聚类、主题归并、知识更新与冲突处理

**Trend Agent**

热度计算、新兴话题发现、趋势解读

**Report Agent**

日报、周报、专题报告，带引用来源



**Review Layer**

事实校验 · 引用核查 · 去重校验 · 人工抽检

**Articles + Entities + Events + Topics + Knowledge + Task Database（PostgreSQL + pgvector + 对象存储）**

【数据模型】

完整建表脚本见 `schema.sql`，核心表分组如下：

| 分组     | 主要表                                                                 |
| -------- | ---------------------------------------------------------------------- |
| 信源采集 | sources、crawl_runs、raw_documents                                     |
| 内容     | articles、article_chunks、events                                       |
| 知识图谱 | entities、article_entities、entity_relations、topics、article_topics  |
| 趋势     | external_signals、topic_metrics_daily、entity_metrics_daily、trend_signals |
| 知识沉淀 | knowledge_items、knowledge_citations                                   |
| 产出订阅 | reports、report_citations、subscriptions、notifications               |
| 运行质量 | agent_runs、agent_steps、reviews、eval_cases、eval_results、users      |

资讯处理流水线：`raw_documents`（去重）→ `articles`（摘要、分类、评分）→ `article_chunks`（向量化）→ `events`（聚类）→ `entities` / `topics`（抽取与归类）→ `knowledge_items`（沉淀）→ 每日指标与趋势信号 → `reports`。

【信源策略】

完整清单见 `sources.md`，核心规则：

- 信源分四级：T1 一手来源（权重 1.0）、T2 权威媒体（0.7）、T3 社区讨论（0.5）、T4 个人博客与通讯（0.4）。
- 同一事件有 T1 来源时，以 T1 为事件主文章。
- T3 社区来源主要用于热度信号（`external_signals`），不单独作为事实来源。
- 一期接入 15 个信源：arXiv（cs.AI / cs.CL / cs.LG）、Hugging Face Daily Papers、OpenAI、Anthropic、Google DeepMind、Hugging Face Blog、GitHub Releases、GitHub Trending、机器之心、量子位、TechCrunch AI、Hacker News、Simon Willison。
- 暂不接入：X（Twitter）、微信公众号、付费墙正文。

【关键设计决策】

1. **以事件而非文章计数**：同一事件被大量转载，必须先合并为事件，趋势统计才不会失真。
2. **热度公式版本化**：热度 = a·ln(1+事件数) + b·Σ来源权重 + c·star 增速(7 天) + d·讨论量，系数放在配置中并记录版本。
3. **知识时效管理**：知识条目有 active / outdated / superseded / disputed 四种状态，新证据到来时由 Knowledge Agent 判定冲突与更新。
4. **模型路由与成本**：粗筛与摘要用小模型，深度分析、趋势解读与周报用强模型；任务级 token 预算写入 `agent_runs`。
5. **可重跑**：`articles.model_version` 与评估集支持更换模型或提示词后的批量重跑与对比。
6. **断点恢复**：`agent_runs.checkpoint` 保存 LangGraph 状态，Celery 任务保证幂等，失败后可从中断步骤继续。

【MVP 路线】

- **一期**：5 到 15 个稳定信源 → 采集去重 → 摘要、分类、实体抽取 → 入库 → 语义检索问答 → 每日简报
- **二期**：事件聚类、趋势看板、周报自动生成、评估集与回归测试
- **三期**：订阅追踪、知识图谱页面、政策类信源、更多信源与 MCP 扩展

【前端页面】

资讯流（可筛选）、文章详情、知识库检索与问答、实体与主题图谱页、趋势看板、报告列表、订阅管理、信源与采集任务管理、Agent 运行追踪。

【评估与质量】

- 评估指标：摘要忠实度（幻觉率）、分类准确率、实体抽取准确率、事件去重与聚类质量、重要性排序与人工标注的一致性、问答引用正确率。
- 评估数据：`eval_cases` / `eval_results`，每次更换模型或提示词必须跑回归。
- 在线质量：`reviews` 记录事实校验、引用核查与人工抽检结果，Langfuse 负责 Trace、Token 与成本监控。
- 测试策略：信源解析单元测试（每个信源配验收样本）、流水线集成测试、Agent 端到端回归。

【待补充】

以下内容尚未定义，开发前需要补全：

- 各 Agent 的输入输出 schema、可用工具清单、终止条件与系统提示词
- Orchestrator 的最大步数、失败重试、并行与汇总、上下文压缩策略
- 重要性、新颖度、可信度的打分量表与阈值，热度公式的具体系数
- FastAPI 接口清单（任务创建、状态查询、流式输出、检索问答、订阅回调）
- Celery 任务拆分、幂等设计、定时调度表
- 认证、多用户与角色权限（目前仅有最小化 `users` 表）
- 目录结构、部署方案（Docker Compose）、环境配置与密钥管理
- 成功指标（如摘要忠实度、检索命中率、每日处理量、单篇成本上限）
- 信源地址上线前的逐个验证脚本与页面结构变化的告警
