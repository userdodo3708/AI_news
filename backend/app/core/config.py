# ruff: noqa: E501
"""应用配置。

全部配置来自环境变量（或本地 .env），密钥不落库、不入库仓库。
模型名、Embedding、评分与热度版本均在此集中声明，参见 docs/review-decisions.md。
"""

from __future__ import annotations

from functools import lru_cache
from typing import Literal

from pydantic import BaseModel
from pydantic_settings import BaseSettings, SettingsConfigDict

LLMTier = Literal["small", "medium", "strong"]


class LLMConfig(BaseModel):
    """单个模型档位的连接配置（来自 LLM_<TIER>_* 环境变量）。"""

    provider: str = ""
    model: str = ""
    api_key: str | None = None
    base_url: str | None = None

    @property
    def configured(self) -> bool:
        return bool(self.provider and self.model)


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=(".env", "../.env", "../../.env"),
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    # ---- 基础 ----
    app_name: str = "AI Radar"
    app_env: Literal["development", "test", "production"] = "development"
    app_timezone: str = "Asia/Shanghai"  # Q15
    log_level: str = "INFO"
    # 前端跨域来源（逗号分隔）；生产按实际域名收紧
    cors_origins: str = "http://localhost:3000,http://127.0.0.1:3000"

    # ---- 数据库 / Redis ----
    database_url: str = "postgresql+psycopg://airadar@localhost:5432/airadar"
    redis_url: str = "redis://localhost:6379/0"

    # ---- 对象存储（Q7 / Q16）----
    s3_endpoint_url: str | None = None  # 开发环境为 http://localhost:9000（MinIO）
    s3_access_key: str | None = None
    s3_secret_key: str | None = None
    s3_bucket: str = "ai-radar-snapshots"
    s3_region: str = "us-east-1"
    s3_snapshot_retention_days: int = 180

    # ---- Embedding（Q3：自托管 bge-m3，1024 维）----
    embedding_provider: str = "tei"
    embedding_model: str = "BAAI/bge-m3"
    embedding_dim: int = 1024
    embedding_base_url: str | None = None
    embedding_api_key: str | None = None
    # local_onnx：直接加载本地 ModelScope/HuggingFace 目录（含 onnx/model.onnx + tokenizer.json）
    embedding_model_path: str | None = None
    embedding_max_length: int = 8192
    embedding_onnx_threads: int = 0  # 0 = onnxruntime 默认

    # ---- LLM 三档路由（Q2）----
    llm_small_provider: str = ""
    llm_small_model: str = ""
    llm_small_api_key: str | None = None
    llm_small_base_url: str | None = None

    llm_medium_provider: str = ""
    llm_medium_model: str = ""
    llm_medium_api_key: str | None = None
    llm_medium_base_url: str | None = None

    llm_strong_provider: str = ""
    llm_strong_model: str = ""
    llm_strong_api_key: str | None = None
    llm_strong_base_url: str | None = None

    # ---- 认证（Q6 / NFR-SEC-01）----
    jwt_secret: str = "change-me-in-production"
    jwt_algorithm: str = "HS256"
    jwt_access_ttl_minutes: int = 30
    jwt_refresh_ttl_days: int = 7
    # 登录名省略域名时自动补全的邮箱域（如 admin → admin@ai-radar.local）
    auth_email_domain: str = "ai-radar.local"
    # 初始账号密码（TD-D26）：生产环境必须显式提供强密码或由脚本随机生成，不提供则拒绝创建默认账号
    bootstrap_admin_password: str | None = None
    bootstrap_user_password: str | None = None
    password_min_length: int = 10

    # ---- 成本核算（TD-09：单价表，USD / 1K tokens；0 表示未配置，cost_usd 记为 0）----
    pricing_version: str = "pricing_v2"
    llm_small_input_price_per_1k: float = 0.0
    llm_small_output_price_per_1k: float = 0.0
    llm_medium_input_price_per_1k: float = 0.0
    llm_medium_output_price_per_1k: float = 0.0
    llm_strong_input_price_per_1k: float = 0.0
    llm_strong_output_price_per_1k: float = 0.0

    # ---- 可观测性（Q8）----
    langfuse_host: str | None = None
    langfuse_public_key: str | None = None
    langfuse_secret_key: str | None = None

    # ---- 告警（Q10）----
    alert_webhook_url: str | None = None

    # ---- 外部 API 凭据（Q20：GitHub Releases 走 REST API）----
    github_token: str | None = None  # 只读细粒度 Token 即可；匿名仅 60 次/小时/IP，认证后 5000 次/小时

    # ---- 采集合规 ----
    user_agent: str = "AIRadarBot/0.1 (+contact-pending)"  # 上线前替换为真实联系方式（见 Q10 的地址提供方式）
    robots_cache_hours: int = 24
    default_domain_concurrency: int = 1
    default_request_interval_seconds: float = 1.0
    source_max_consecutive_failures: int = 5

    # ---- 版本化配置（Q5）----
    scoring_version: str = "scoring_v1"
    heat_formula_version: str = "heat_v1"
    detector_version: str = "detector_v1"

    # ---- Agent 默认预算（见 DEVELOPMENT_PLAN §6.1）----
    orchestrator_max_steps: int = 6
    worker_max_steps: int = 12
    collector_max_steps: int = 20
    default_token_budget: int = 60_000
    llm_max_retries: int = 3

    # ---- LangGraph 检查点（postgres = agent_runs.checkpoint + checkpointer 表；memory 仅测试）----
    checkpoint_backend: Literal["postgres", "memory"] = "postgres"

    # ---- Collector 默认值 ----
    collector_max_items_per_source: int = 50
    simhash_max_distance: int = 3
    simhash_window_days: int = 7
    html_max_article_links: int = 10

    # ---- Analyst 默认值（DEVELOPMENT_PLAN §6.2.3 / §6.4 / §6.5）----
    analyst_batch_limit: int = 20
    analyst_screen_max_chars: int = 1500
    analyst_max_content_chars: int = 12000
    analyst_screen_min_quality: int = 30
    chunk_size_chars: int = 800
    chunk_overlap_chars: int = 100
    l4_duplicate_threshold: float = 0.95
    l4_max_chunks: int = 12  # L4 判重时参与比较的 chunk 数上限（TD-D01 多 chunk 最大相似度）

    # ---- 质量流程（Q17）----
    human_spot_check_daily: int = 10
    report_auto_publish: bool = False

    # ---- Knowledge Agent（DEVELOPMENT_PLAN §6.2.4 / §6.3 / §6.6）----
    event_merge_similarity: float = 0.85  # 事件归并：文章向量与事件质心余弦
    event_title_overlap_min: float = 0.3  # 标题 jieba 词集合 Jaccard 下限
    event_entity_overlap_min: float = 0.5  # 实体重叠下限（与标题条件二选一）
    event_active_window_days: int = 7  # 只与最近 N 天活跃事件比较
    knowledge_min_score: float = 75.0  # ≥ 该分数才做知识沉淀
    knowledge_max_items_per_article: int = 1
    # 知识冲突向量召回（TD-D23）：同实体/主题 active 条目中按标题+内容向量相似召回候选，再由 LLM 判定是否矛盾
    knowledge_conflict_recall_enabled: bool = True
    knowledge_conflict_similarity: float = 0.82
    knowledge_conflict_max_candidates: int = 3
    knowledge_conflict_candidate_limit: int = 30
    topic_max_tags_per_article: int = 5
    # 实体归一（TD-D03）：向量相似候选 + LLM 确认；LLM 不可用时仅接受 ≥ auto 阈值的高置信合并
    entity_merge_similarity: float = 0.92
    entity_merge_auto_similarity: float = 0.97
    entity_merge_llm_confirm: bool = True
    entity_merge_max_entities: int = 120
    # 候选话题发现（TD-D21）：backend=auto 优先 BERTopic，缺依赖时回退 TF-IDF 确定性聚类
    topic_cluster_backend: Literal["auto", "bertopic", "tfidf"] = "auto"
    topic_cluster_similarity: float = 0.35
    topic_cluster_min_size: int = 3
    topic_cluster_max_topics: int = 20
    topic_cluster_window_days: int = 14

    # ---- Trend Agent（DEVELOPMENT_PLAN §6.2.5）----
    trend_window_days: int = 7
    trend_recompute_days: int = 14
    trend_emerging_min_events: int = 3
    trend_emerging_prior_days: int = 30
    trend_surge_growth: float = 1.0  # 7 日增长率阈值（100%）
    trend_decline_growth: float = -0.4  # 连续 3 天 ≤ -40%
    trend_cooccurrence_min_events: int = 3
    trend_cooccurrence_lift: float = 1.5
    external_signal_min_interval_hours: int = 24
    external_signal_timeout_seconds: float = 10.0

    # ---- 报告事实核查（§6.2.7，LLM 通道）----
    report_fact_check_sentences: int = 6  # 每份报告抽样核查的句子数上限

    # ---- 订阅与通知（§6.2.8 / §8.3，三期）----
    default_user_email: str = "system@ai-radar.local"
    subscription_scan_days: int = 2  # 每轮匹配回看天数
    notification_max_attempts: int = 3
    notification_retry_backoff_seconds: float = 5.0
    webhook_url: str = ""  # 全局 Webhook 接收地址（Q10 待提供）
    webhook_signing_secret: str = ""
    smtp_host: str = ""
    smtp_port: int = 587
    smtp_user: str = ""
    smtp_password: str = ""
    smtp_from: str = ""
    smtp_use_tls: bool = True

    def llm(self, tier: LLMTier) -> LLMConfig:
        return LLMConfig(
            provider=getattr(self, f"llm_{tier}_provider"),
            model=getattr(self, f"llm_{tier}_model"),
            api_key=getattr(self, f"llm_{tier}_api_key"),
            base_url=getattr(self, f"llm_{tier}_base_url"),
        )

    @property
    def cors_origin_list(self) -> list[str]:
        return [item.strip() for item in self.cors_origins.split(",") if item.strip()]


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()
