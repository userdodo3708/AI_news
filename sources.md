# AI 资讯信源清单

> 说明：下列地址根据常见公开入口整理，上线前必须用健康检查脚本逐个验证（RSS 是否仍可用、页面结构是否变化、robots.txt 是否允许抓取）。标记「MVP」的为一期必接信源。

## 一、可信度分级与权重

| 等级 | 定义 | source_weight | 说明 |
|---|---|---|---|
| T1 | 一手来源 | 1.0 | 论文、官方博客、官方仓库发布，事实以此为准 |
| T2 | 权威媒体 | 0.7 | 专业科技媒体，有编辑与核查，适合补充背景 |
| T3 | 社区讨论 | 0.5 | 反映热度与舆论，事实需交叉验证 |
| T4 | 个人博客与通讯 | 0.4 | 观点与解读价值高，但需标注为观点 |

规则：同一事件出现 T1 来源时，以 T1 为事件主文章（canonical_article）；仅有 T3/T4 来源的事件，在知识库中标记为「待证实」，不直接写入事实类知识条目。

## 二、T1 一手来源

| 名称 | 类型 | 入口 | 抓取方式 | 频率 | 语言 | MVP |
|---|---|---|---|---|---|---|
| arXiv cs.AI | 论文 | https://rss.arxiv.org/rss/cs.AI | rss | 每天 1 次 | en | 是 |
| arXiv cs.CL | 论文 | https://rss.arxiv.org/rss/cs.CL | rss | 每天 1 次 | en | 是 |
| arXiv cs.LG | 论文 | https://rss.arxiv.org/rss/cs.LG | rss | 每天 1 次 | en | 是 |
| arXiv cs.CV | 论文 | https://rss.arxiv.org/rss/cs.CV | rss | 每天 1 次 | en | 否 |
| Hugging Face Daily Papers | 论文精选 | https://huggingface.co/papers | api / html | 每天 2 次 | en | 是 |
| OpenAI News | 官方博客 | https://openai.com/news/ | rss / html | 30 分钟 | en | 是 |
| Anthropic News | 官方博客 | https://www.anthropic.com/news | html | 30 分钟 | en | 是 |
| Google DeepMind Blog | 官方博客 | https://deepmind.google/discover/blog/ | rss / html | 1 小时 | en | 是 |
| Google Research Blog | 官方博客 | https://research.google/blog/ | rss | 1 小时 | en | 否 |
| Meta AI Blog | 官方博客 | https://ai.meta.com/blog/ | html | 1 小时 | en | 否 |
| Microsoft Research Blog | 官方博客 | https://www.microsoft.com/en-us/research/blog/ | rss | 2 小时 | en | 否 |
| NVIDIA Technical Blog | 官方博客 | https://developer.nvidia.com/blog/ | rss | 2 小时 | en | 否 |
| Hugging Face Blog | 官方博客 | https://huggingface.co/blog | rss | 2 小时 | en | 是 |
| Mistral AI News | 官方博客 | https://mistral.ai/news | html | 2 小时 | en | 否 |
| DeepSeek 更新日志 | 官方文档 | https://api-docs.deepseek.com/news/ | html | 2 小时 | en/zh | 否 |
| Qwen Blog | 官方博客 | https://qwenlm.github.io/blog/ | rss | 2 小时 | en/zh | 否 |
| GitHub Releases（重点仓库） | 开源发布 | 各仓库 releases.atom | rss | 2 小时 | en | 是 |
| GitHub Trending | 开源热度 | https://github.com/trending | html / github_api | 每天 2 次 | en | 是 |

重点仓库建议初始集合：langchain-ai/langchain、langchain-ai/langgraph、run-llama/llama_index、huggingface/transformers、vllm-project/vllm、ggml-org/llama.cpp、ollama/ollama、modelcontextprotocol/servers，后续按实体表中 `repo` 类型自动扩展。

## 三、T2 权威媒体

| 名称 | 入口 | 抓取方式 | 频率 | 语言 | MVP |
|---|---|---|---|---|---|
| 机器之心 | https://www.jiqizhixin.com/ | html | 1 小时 | zh | 是 |
| 量子位 | https://www.qbitai.com/ | rss / html | 1 小时 | zh | 是 |
| 新智元 | 公众号或官网镜像（需评估合规） | html | 2 小时 | zh | 否 |
| TechCrunch AI | https://techcrunch.com/category/artificial-intelligence/ | rss | 1 小时 | en | 是 |
| The Verge AI | https://www.theverge.com/ai-artificial-intelligence | rss | 1 小时 | en | 否 |
| MIT Technology Review AI | https://www.technologyreview.com/topic/artificial-intelligence/ | rss | 2 小时 | en | 否 |
| VentureBeat AI | https://venturebeat.com/category/ai/ | rss | 2 小时 | en | 否 |
| Ars Technica AI | https://arstechnica.com/ai/ | rss | 2 小时 | en | 否 |
| 36氪（融资动态） | https://36kr.com/ | html | 2 小时 | zh | 否 |

## 四、T3 社区讨论

| 名称 | 入口 | 抓取方式 | 频率 | 用途 | MVP |
|---|---|---|---|---|---|
| Hacker News | https://hacker-news.firebaseio.com/v0/ | api | 30 分钟 | 热度信号（分数、评论数） | 是 |
| r/MachineLearning | https://www.reddit.com/r/MachineLearning/ | rss | 1 小时 | 论文讨论 | 否 |
| r/LocalLLaMA | https://www.reddit.com/r/LocalLLaMA/ | rss | 1 小时 | 开源模型与本地部署动态 | 否 |
| Lobsters AI 标签 | https://lobste.rs/t/ai | rss | 2 小时 | 技术向讨论 | 否 |

说明：社区来源主要用于写入 `external_signals` 作为热度信号，一般不单独入库为事实性文章。

## 五、T4 个人博客与通讯

| 名称 | 入口 | 抓取方式 | 频率 | 价值 | MVP |
|---|---|---|---|---|---|
| Simon Willison's Weblog | https://simonwillison.net/ | rss | 2 小时 | 工具与实践解读 | 是 |
| Latent Space | https://www.latent.space/ | rss | 每天 | 行业深度访谈与分析 | 否 |
| Import AI | https://jack-clark.net/ | rss | 每周 | 研究与政策周评 | 否 |
| The Batch（DeepLearning.AI） | https://www.deeplearning.ai/the-batch/ | rss / html | 每周 | 周度综述 | 否 |
| Lil'Log | https://lilianweng.github.io/ | rss | 每周 | 技术综述 | 否 |
| Interconnects | https://www.interconnects.ai/ | rss | 每周 | 模型与训练趋势 | 否 |

## 六、政策与监管（三期）

> 状态：**已接入（2026-12-16）**——3 个政策源已做健康检查（3/3 ok，报告 `docs/source-health-report-policy.json`）并经 `seed_sources.py --include-policy` 写入并启用；当前使用通用 HTML 启发式解析，标题粒度/编码/分页待逐源校准（见 `docs/TECHNICAL-DEBT.md` TD-D25）。

| 名称 | 入口 | 说明 |
|---|---|---|
| 欧盟 AI Act 官方信息 | https://artificialintelligenceact.eu/ | 法规进展 |
| NIST AI | https://www.nist.gov/artificial-intelligence | 标准与框架 |
| 国家网信办 | http://www.cac.gov.cn/ | 国内监管动态 |


## 六·五、第四批扩展信源（已接入 2026-12-20）

> 状态：**已接入 7 个**（T1 3 / T2 2 / T4 2），健康检查 7/7 ok，报告 `docs/source-health-report-batch2.json`；`seed_sources.py --include-batch2` 写入，每源已有最小解析样本。VentureBeat AI 因健康检查返回 HTTP 429 暂缓，后续重试评估。

| 名称 | 等级 | 入口 | 抓取方式 | 频率 | 语言 |
|---|---|---|---|---|---|
| Google Research Blog | T1 | https://research.google/blog/ | rss（自动发现 `/rss/`） | 1 小时 | en |
| Microsoft Research Blog | T1 | https://www.microsoft.com/en-us/research/blog/ | rss | 2 小时 | en |
| Qwen Blog | T1 | https://qwenlm.github.io/blog/ | rss | 2 小时 | en |
| The Verge AI | T2 | https://www.theverge.com/ai-artificial-intelligence | rss | 1 小时 | en |
| MIT Technology Review AI | T2 | https://www.technologyreview.com/topic/artificial-intelligence/ | rss | 2 小时 | en |
| Latent Space | T4 | https://www.latent.space/ | rss | 每天 | en |
| Lil'Log | T4 | https://lilianweng.github.io/ | rss | 每周 | en |

## 七、暂不接入

- X（Twitter）：官方 API 成本高且条款限制多，三期再评估。
- 微信公众号：无稳定公开接口，合规风险较高，优先通过 T2 媒体官网覆盖。
- 付费墙内容：只存标题、链接与元数据，不抓正文。

## 八、MVP 信源汇总

共 15 个：arXiv（cs.AI / cs.CL / cs.LG）、Hugging Face Daily Papers、OpenAI、Anthropic、Google DeepMind、Hugging Face Blog、GitHub Releases、GitHub Trending、机器之心、量子位、TechCrunch AI、Hacker News、Simon Willison。

覆盖结构：论文 4、官方动态 4、开源 2、中文媒体 2、英文媒体 1、社区信号 1、个人博客 1，足以支撑每日简报与语义问答。

## 九、抓取合规与稳定性约定

1. 抓取前读取并缓存 robots.txt，被禁止的路径写入 `sources.robots_allowed=false` 并停用。
2. 每个域名设置请求间隔与并发上限，使用明确的 User-Agent。
3. 默认 `store_full_text=false`：入库摘要、要点、元数据与原文链接，正文快照只存内部对象存储。
4. 连续失败达到阈值（如 5 次）自动停用信源并告警，记录到 `sources.consecutive_failures`。
5. 每个信源至少配一个验收样本，页面结构变化时能被回归测试发现。
