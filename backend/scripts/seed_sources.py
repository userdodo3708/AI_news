"""写入 sources.md 中列为一期（MVP）的 15 个信源。

用法：
    python scripts/seed_sources.py --dry-run
    python scripts/seed_sources.py [--enable-from-report ../../docs/source-health-report.json]

规则：
- 地址与抓取方式均取自 sources.md，不额外编造入口；feed_url 留空的由健康检查脚本自动发现。
- 新写入的信源默认 enabled=false（未验证不上线）；可用 --enable-from-report 按健康检查结果启用
  status 为 ok / degraded 的信源。
- 已存在的同名信源跳过，不覆盖人工调整过的配置。
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

GITHUB_RELEASE_REPOS = [  # 来源：sources.md 第二节「重点仓库建议初始集合」
    "langchain-ai/langchain",
    "langchain-ai/langgraph",
    "run-llama/llama_index",
    "huggingface/transformers",
    "vllm-project/vllm",
    "ggml-org/llama.cpp",
    "ollama/ollama",
    "modelcontextprotocol/servers",
]

# source_type 取值见 schema.sql：paper / official_blog / github / media / community /
# newsletter / policy / funding / social
MVP_SOURCES: list[dict] = [
    # ---- T1 一手来源 ----
    {
        "key": "arxiv_cs_ai",
        "name": "arXiv cs.AI",
        "source_type": "paper",
        "homepage_url": "https://rss.arxiv.org/rss/cs.AI",
        "feed_url": "https://rss.arxiv.org/rss/cs.AI",
        "fetch_method": "rss",
        "language": "en",
        "credibility_tier": 1,
        "source_weight": 1.0,
        "fetch_interval_minutes": 1440,
        "store_full_text": False,
        "config": {"feed_is_entry": True, "category_hint": "paper"},
    },
    {
        "key": "arxiv_cs_cl",
        "name": "arXiv cs.CL",
        "source_type": "paper",
        "homepage_url": "https://rss.arxiv.org/rss/cs.CL",
        "feed_url": "https://rss.arxiv.org/rss/cs.CL",
        "fetch_method": "rss",
        "language": "en",
        "credibility_tier": 1,
        "source_weight": 1.0,
        "fetch_interval_minutes": 1440,
        "store_full_text": False,
        "config": {"feed_is_entry": True, "category_hint": "paper"},
    },
    {
        "key": "arxiv_cs_lg",
        "name": "arXiv cs.LG",
        "source_type": "paper",
        "homepage_url": "https://rss.arxiv.org/rss/cs.LG",
        "feed_url": "https://rss.arxiv.org/rss/cs.LG",
        "fetch_method": "rss",
        "language": "en",
        "credibility_tier": 1,
        "source_weight": 1.0,
        "fetch_interval_minutes": 1440,
        "store_full_text": False,
        "config": {"feed_is_entry": True, "category_hint": "paper"},
    },
    {
        "key": "hf_daily_papers",
        "name": "Hugging Face Daily Papers",
        "source_type": "paper",
        "homepage_url": "https://huggingface.co/papers",
        "feed_url": None,
        "fetch_method": "html",
        "language": "en",
        "credibility_tier": 1,
        "source_weight": 1.0,
        "fetch_interval_minutes": 720,
        "store_full_text": False,
        "config": {"note": "sources.md 标注 api / html；具体接口上线前用健康检查确认", "category_hint": "paper"},
    },
    {
        "key": "openai_news",
        "name": "OpenAI News",
        "source_type": "official_blog",
        "homepage_url": "https://openai.com/news/",
        "feed_url": None,
        "fetch_method": "rss",
        "language": "en",
        "credibility_tier": 1,
        "source_weight": 1.0,
        "fetch_interval_minutes": 30,
        "store_full_text": False,
        "config": {"fallback_fetch_method": "html"},
    },
    {
        "key": "anthropic_news",
        "name": "Anthropic News",
        "source_type": "official_blog",
        "homepage_url": "https://www.anthropic.com/news",
        "feed_url": None,
        "fetch_method": "html",
        "language": "en",
        "credibility_tier": 1,
        "source_weight": 1.0,
        "fetch_interval_minutes": 30,
        "store_full_text": False,
        "config": {},
    },
    {
        "key": "deepmind_blog",
        "name": "Google DeepMind Blog",
        "source_type": "official_blog",
        "homepage_url": "https://deepmind.google/discover/blog/",
        "feed_url": None,
        "fetch_method": "rss",
        "language": "en",
        "credibility_tier": 1,
        "source_weight": 1.0,
        "fetch_interval_minutes": 60,
        "store_full_text": False,
        "config": {"fallback_fetch_method": "html"},
    },
    {
        "key": "hf_blog",
        "name": "Hugging Face Blog",
        "source_type": "official_blog",
        "homepage_url": "https://huggingface.co/blog",
        "feed_url": None,
        "fetch_method": "rss",
        "language": "en",
        "credibility_tier": 1,
        "source_weight": 1.0,
        "fetch_interval_minutes": 120,
        "store_full_text": False,
        "config": {"fallback_fetch_method": "html"},
    },
    {
        "key": "github_releases",
        "name": "GitHub Releases（重点仓库）",
        "source_type": "github",
        "homepage_url": "https://github.com",
        "feed_url": None,
        "fetch_method": "github_api",
        "language": "en",
        "credibility_tier": 1,
        "source_weight": 1.0,
        "fetch_interval_minutes": 120,
        "store_full_text": False,
        "config": {
            "repos": GITHUB_RELEASE_REPOS,
            "api": "releases",
            "api_base": "https://api.github.com",
            "api_version": "2022-11-28",
            "per_page": 10,
            "auth_env": "GITHUB_TOKEN",
            "note": "github.com/robots.txt Disallow: /*.atom$ 禁止 releases.atom，改用 GitHub REST API（Q20）",
        },
    },
    {
        "key": "github_trending",
        "name": "GitHub Trending",
        "source_type": "github",
        "homepage_url": "https://github.com/trending",
        "feed_url": None,
        "fetch_method": "html",
        "language": "en",
        "credibility_tier": 1,
        "source_weight": 1.0,
        "fetch_interval_minutes": 720,
        "store_full_text": False,
        "config": {
            "note": "sources.md 标注 html / github_api",
            "selectors": {
                "article_links": "article h2 a[href] || .Box-row h2 a[href]",
                "link_include": r"^/[^/]+/[^/]+/?$",
                "link_exclude": r"/(topics|login|signup|sponsors|features|collections|marketplace)/",
            },
        },
    },
    # ---- T2 权威媒体 ----
    {
        "key": "jiqizhixin",
        "name": "机器之心",
        "source_type": "media",
        "homepage_url": "https://www.jiqizhixin.com/",
        "feed_url": None,
        "fetch_method": "html",
        "language": "zh",
        "credibility_tier": 2,
        "source_weight": 0.7,
        "fetch_interval_minutes": 60,
        "store_full_text": False,
        "config": {
            "selectors": {
                "article_links": "a[href*='/articles/']",
                "link_include": r"^/articles/[0-9a-zA-Z_-]+",
                "render": "auto",
                "render_wait": "article, .article-content",
            },
            "note": "静态 HTML 为 JS 壳页：render=auto 时用 Playwright；浏览器缺失降级 HTTP 并由健康检查告警",
        },
    },
    {
        "key": "qbitai",
        "name": "量子位",
        "source_type": "media",
        "homepage_url": "https://www.qbitai.com/",
        "feed_url": None,
        "fetch_method": "rss",
        "language": "zh",
        "credibility_tier": 2,
        "source_weight": 0.7,
        "fetch_interval_minutes": 60,
        "store_full_text": False,
        "config": {"fallback_fetch_method": "html", "note": "sources.md 标注 rss / html"},
    },
    {
        "key": "techcrunch_ai",
        "name": "TechCrunch AI",
        "source_type": "media",
        "homepage_url": "https://techcrunch.com/category/artificial-intelligence/",
        "feed_url": None,
        "fetch_method": "rss",
        "language": "en",
        "credibility_tier": 2,
        "source_weight": 0.7,
        "fetch_interval_minutes": 60,
        "store_full_text": False,
        "config": {"fallback_fetch_method": "html"},
    },
    # ---- T3 社区讨论（仅作热度信号）----
    {
        "key": "hacker_news",
        "name": "Hacker News",
        "source_type": "community",
        "homepage_url": "https://hacker-news.firebaseio.com/v0/",
        "feed_url": None,
        "fetch_method": "api",
        "language": "en",
        "credibility_tier": 3,
        "source_weight": 0.5,
        "fetch_interval_minutes": 30,
        "store_full_text": False,
        "config": {"signals_only": True, "api": "firebase_topstories"},
    },
    # ---- T4 个人博客与通讯 ----
    {
        "key": "simonwillison",
        "name": "Simon Willison's Weblog",
        "source_type": "newsletter",
        "homepage_url": "https://simonwillison.net/",
        "feed_url": None,
        "fetch_method": "rss",
        "language": "en",
        "credibility_tier": 4,
        "source_weight": 0.4,
        "fetch_interval_minutes": 120,
        "store_full_text": False,
        "config": {"fallback_fetch_method": "html"},
    },
]


# 第四批扩展信源（sources.md 非 MVP 条目，T1/T2/T4 各取一批）；默认不写入，需 --include-batch2
# 规则：入口与抓取方式均取自 sources.md；未通过健康检查保持停用。
BATCH2_SOURCES: list[dict] = [
    {
        "key": "google_research_blog",
        "name": "Google Research Blog",
        "source_type": "official_blog",
        "homepage_url": "https://research.google/blog/",
        "feed_url": None,
        "fetch_method": "rss",
        "language": "en",
        "credibility_tier": 1,
        "source_weight": 1.0,
        "fetch_interval_minutes": 60,
        "store_full_text": False,
        "config": {"fallback_fetch_method": "html"},
    },
    {
        "key": "microsoft_research_blog",
        "name": "Microsoft Research Blog",
        "source_type": "official_blog",
        "homepage_url": "https://www.microsoft.com/en-us/research/blog/",
        "feed_url": None,
        "fetch_method": "rss",
        "language": "en",
        "credibility_tier": 1,
        "source_weight": 1.0,
        "fetch_interval_minutes": 120,
        "store_full_text": False,
        "config": {"fallback_fetch_method": "html"},
    },
    {
        "key": "qwen_blog",
        "name": "Qwen Blog",
        "source_type": "official_blog",
        "homepage_url": "https://qwenlm.github.io/blog/",
        "feed_url": None,
        "fetch_method": "rss",
        "language": "en",
        "credibility_tier": 1,
        "source_weight": 1.0,
        "fetch_interval_minutes": 120,
        "store_full_text": False,
        "config": {"fallback_fetch_method": "html"},
    },
    {
        "key": "the_verge_ai",
        "name": "The Verge AI",
        "source_type": "media",
        "homepage_url": "https://www.theverge.com/ai-artificial-intelligence",
        "feed_url": None,
        "fetch_method": "rss",
        "language": "en",
        "credibility_tier": 2,
        "source_weight": 0.7,
        "fetch_interval_minutes": 60,
        "store_full_text": False,
        "config": {"fallback_fetch_method": "html"},
    },
    {
        "key": "mit_tech_review_ai",
        "name": "MIT Technology Review AI",
        "source_type": "media",
        "homepage_url": "https://www.technologyreview.com/topic/artificial-intelligence/",
        "feed_url": None,
        "fetch_method": "rss",
        "language": "en",
        "credibility_tier": 2,
        "source_weight": 0.7,
        "fetch_interval_minutes": 120,
        "store_full_text": False,
        "config": {"fallback_fetch_method": "html"},
    },
    {
        "key": "latent_space",
        "name": "Latent Space",
        "source_type": "newsletter",
        "homepage_url": "https://www.latent.space/",
        "feed_url": None,
        "fetch_method": "rss",
        "language": "en",
        "credibility_tier": 4,
        "source_weight": 0.4,
        "fetch_interval_minutes": 1440,
        "store_full_text": False,
        "config": {"fallback_fetch_method": "html"},
    },
    {
        "key": "lilianweng_blog",
        "name": "Lil'Log",
        "source_type": "newsletter",
        "homepage_url": "https://lilianweng.github.io/",
        "feed_url": None,
        "fetch_method": "rss",
        "language": "en",
        "credibility_tier": 4,
        "source_weight": 0.4,
        "fetch_interval_minutes": 10080,
        "store_full_text": False,
        "config": {"fallback_fetch_method": "html"},
    },
]


# 三期政策与监管信源（sources.md 第六节）；默认不写入，需 --include-policy
POLICY_SOURCES: list[dict] = [
    {
        "key": "eu_ai_act",
        "name": "欧盟 AI Act 官方信息",
        "source_type": "policy",
        "homepage_url": "https://artificialintelligenceact.eu/",
        "feed_url": None,
        "fetch_method": "html",
        "language": "en",
        "credibility_tier": 1,
        "source_weight": 1.0,
        "fetch_interval_minutes": 720,
        "store_full_text": False,
        "config": {
            "category_hint": "policy",
            "region": "EU",
            "selectors": {
                "article_links": "main a[href] || article a[href]",
                "link_include": r"^/(the-act|news|resources|analysis)/",
                "link_exclude": r"^/(the-act/?$|news/?$|resources/?$)",
                "render": "auto",
            },
            "pagination": {"mode": "query", "param": "paged", "start": 1, "max_pages": 2},
        },
    },
    {
        "key": "nist_ai",
        "name": "NIST AI",
        "source_type": "policy",
        "homepage_url": "https://www.nist.gov/artificial-intelligence",
        "feed_url": None,
        "fetch_method": "html",
        "language": "en",
        "credibility_tier": 1,
        "source_weight": 1.0,
        "fetch_interval_minutes": 720,
        "store_full_text": False,
        "config": {
            "category_hint": "policy",
            "region": "US",
            "selectors": {
                "article_links": "a[href^='/news-events/news/'] || a[href*='/news-events/']",
                "link_include": r"^/news-events/(news|updates|media-advisories)/",
                "title_strip": r"\s*\|\s*NIST\s*$",
            },
            "pagination": {"mode": "query", "param": "page", "start": 1, "max_pages": 2},
        },
    },
    {
        "key": "cac_gov_cn",
        "name": "国家网信办",
        "source_type": "policy",
        "homepage_url": "http://www.cac.gov.cn/",
        "feed_url": None,
        "fetch_method": "html",
        "language": "zh",
        "credibility_tier": 1,
        "source_weight": 1.0,
        "fetch_interval_minutes": 720,
        "store_full_text": False,
        "config": {
            "category_hint": "policy",
            "region": "CN",
            "selectors": {
                "article_links": "a[href$='.htm']",
                "link_include": r"^/\d{4}-\d{2}/\d{2}/c_\d+\.htm$",
                "title": ".article-title || .title || h1",
                "content": ".article || .content || #content || article",
                "title_strip": r"\s*[-_—]\s*(国家互联网信息办公室|中国网信网)\s*$",
                "min_content_chars": 150,
            },
            "pagination": {"mode": "path", "pattern": "index_{page}.htm", "start": 1, "max_pages": 2},
        },
    },
]


def main() -> int:
    parser = argparse.ArgumentParser(description="Seed MVP sources into PostgreSQL")
    parser.add_argument("--dry-run", action="store_true", help="只打印，不写数据库")
    parser.add_argument(
        "--include-policy",
        action="store_true",
        help="同时写入三期政策/监管信源（sources.md 第六节）",
    )
    parser.add_argument(
        "--include-batch2",
        action="store_true",
        help="同时写入第四批扩展信源（sources.md 非 MVP 条目，BATCH2_SOURCES）",
    )
    parser.add_argument(
        "--update-existing",
        action="store_true",
        help="已存在的同名信源按种子定义更新（含配置/抓取方式；enabled 按健康报告重算）",
    )
    parser.add_argument(
        "--enable-from-report",
        default=None,
        help="健康检查报告 JSON 路径；报告中 status 为 ok/degraded 的信源启用，其余保持停用",
    )
    args = parser.parse_args()

    if len(MVP_SOURCES) != 15:
        print(f"ERROR: MVP 信源数量应为 15，当前 {len(MVP_SOURCES)}", file=sys.stderr)
        return 1
    seed_list = [
        *MVP_SOURCES,
        *(POLICY_SOURCES if args.include_policy else []),
        *(BATCH2_SOURCES if args.include_batch2 else []),
    ]

    enabled_keys: set[str] | None = None
    reported_keys: set[str] = set()
    if args.enable_from_report:
        report = json.loads(Path(args.enable_from_report).read_text(encoding="utf-8"))
        results = report.get("results", [])
        reported_keys = {item["key"] for item in results if item.get("key")}
        enabled_keys = {
            item["key"] for item in results if item.get("status") in ("ok", "degraded")
        }

    if args.dry_run:
        for s in seed_list:
            flag = "enabled" if enabled_keys and s["key"] in enabled_keys else "disabled"
            line = (
                f"[dry-run] {s['key']:<18} T{s['credibility_tier']} w={s['source_weight']} "
                f"{flag} {s['homepage_url']}"
            )
            print(line)
        print(f"[dry-run] 共 {len(seed_list)} 个信源")
        return 0

    from sqlalchemy import select
    from sqlalchemy.exc import SQLAlchemyError

    from app.db.models import Source
    from app.db.session import SessionLocal

    inserted = 0
    updated = 0
    skipped = 0
    try:
        with SessionLocal() as db:
            for s in seed_list:
                existing = db.scalar(select(Source).where(Source.name == s["name"]).limit(1))
                enabled = s.get("enabled", False)
                if enabled_keys is not None:
                    enabled = s["key"] in enabled_keys
                if existing is not None:
                    if not args.update_existing:
                        skipped += 1
                        continue
                    existing.homepage_url = s["homepage_url"]
                    existing.feed_url = s["feed_url"]
                    existing.fetch_method = s["fetch_method"]
                    existing.language = s["language"]
                    existing.credibility_tier = s["credibility_tier"]
                    existing.source_weight = s["source_weight"]
                    existing.fetch_interval_minutes = s["fetch_interval_minutes"]
                    existing.store_full_text = s.get("store_full_text", False)
                    existing.config = {**s.get("config", {}), "seed_key": s["key"]}
                    # 部分报告（如 --only 单源检查）未包含的信源保持原有启停状态，避免被误停用
                    if enabled_keys is None or s["key"] in reported_keys:
                        existing.enabled = enabled
                    updated += 1
                    continue
                db.add(
                    Source(
                        name=s["name"],
                        source_type=s["source_type"],
                        homepage_url=s["homepage_url"],
                        feed_url=s["feed_url"],
                        fetch_method=s["fetch_method"],
                        language=s["language"],
                        credibility_tier=s["credibility_tier"],
                        source_weight=s["source_weight"],
                        fetch_interval_minutes=s["fetch_interval_minutes"],
                        store_full_text=s.get("store_full_text", False),
                        enabled=enabled,
                        config={**s.get("config", {}), "seed_key": s["key"]},
                    )
                )
                inserted += 1
            db.commit()
    except SQLAlchemyError as exc:
        print(f"ERROR: 写入数据库失败: {exc}", file=sys.stderr)
        return 1

    print(
        f"完成：新增 {inserted} 个，更新 {updated} 个，跳过已存在 {skipped} 个。"
        "未通过健康检查的信源保持停用，通过后用 --enable-from-report 启用。"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
