# 信源验收样本（backend/tests/fixtures/sources）

> 规则：每个启用信源至少一份最小样本，站点改版时先更新样本再改解析器。测试入口：`backend/tests/unit/test_source_fixtures.py`（TD-17/TD-D07 关闭项）。

## 样本清单（25 个）

| 信源 | 文件 | 格式/覆盖点 |
|---|---|---|
| arXiv cs.AI | `arxiv_cs_ai.xml` | RSS/Atom 论文条目、标题/链接/发布时间 |
| arXiv cs.CL | `arxiv_cs_cl.xml` | RSS/Atom |
| arXiv cs.LG | `arxiv_cs_lg.xml` | RSS/Atom |
| Hugging Face Daily Papers | `hf_daily_papers.html` | HTML + 站点选择器 |
| OpenAI News | `openai_news.xml` | RSS |
| Anthropic News | `anthropic_news.html` | HTML + 站点选择器 |
| Google DeepMind Blog | `deepmind_blog.xml` | RSS/Atom |
| Hugging Face Blog | `hf_blog.xml` | RSS |
| GitHub Releases | `github_releases.json` | GitHub REST API 响应 |
| GitHub Trending | `github_trending.html` | HTML 仓库趋势解析 |
| 机器之心 | `jiqizhixin.html`、`jiqizhixin_rendered.html` | HTML、JS 壳页 Playwright 渲染分支 |
| 量子位 | `qbitai.xml` | RSS/Atom |
| TechCrunch AI | `techcrunch_ai.xml` | RSS |
| Hacker News | `hacker_news.json` | Firebase API item（signals_only） |
| Simon Willison | `simonwillison.xml` | RSS |
| EU AI Act | `eu_ai_act.html` | 政策源 HTML |
| NIST AI | `nist_ai.html` | 政策源 HTML |
| 国家网信办 | `cac_gov_cn.html`、`cac_gov_cn_index2.html` | 政策源 HTML、GBK 编码、分页 |
| Google Research Blog | `google_research_blog.xml` | 第四批 RSS/Atom |
| Microsoft Research Blog | `microsoft_research_blog.xml` | 第四批 RSS/Atom |
| Qwen Blog | `qwen_blog.xml` | 第四批 RSS/Atom |
| The Verge AI | `the_verge_ai.xml` | 第四批 RSS/Atom |
| MIT Technology Review AI | `mit_tech_review_ai.xml` | 第四批 RSS/Atom |
| Latent Space | `latent_space.xml` | 第四批 RSS/Atom |
| Lil'Log | `lilianweng_blog.xml` | 第四批 RSS/Atom |

## 覆盖点

- 格式：RSS、Atom、GitHub JSON、HTML、HN JSON。
- 编码：GBK 兜底（网信办）。
- 分页：query/path 分页（`pagination_urls`）。
- 动态页：JS 壳页渲染与缺浏览器 HTTP 降级（`render.py` / `fetch_playwright`）。
- 元数据：站点选择器 CSS→XPath、OG/JSON-LD 标题/作者/发布时间兜底。
- 健康检查：`scripts/source_healthcheck.py` 输出结构指纹与 `structure_changed`。

## 维护流程

1. 站点改版 → 抓取真实页面/响应，裁剪为最小可解析样本（去除敏感/超长内容）。
2. 更新/替换 fixtures 中对应文件，保持命名 `<seed_key>.<ext>`。
3. 调整 `backend/app/collectors/html_extract.py` 的站点选择器或 `adapters.py` 解析逻辑。
4. `pytest tests/unit/test_source_fixtures.py` 全绿；运行 `source_healthcheck.py` 确认线上可达与结构指纹。
5. 变更记录到 `docs/changes/` 与 `/changes/`。
