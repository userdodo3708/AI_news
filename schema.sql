-- =====================================================================
-- AI 资讯情报智能体（原 LeadPilot 改造）数据库结构
-- 目标库：PostgreSQL 15+，扩展：pgvector、pg_trgm
-- 向量维度默认 1024（如 bge-m3，中英文混合检索）；更换模型时需统一修改
-- 约定：主键使用 BIGINT 自增；时间字段统一 timestamptz；枚举用 text + CHECK，便于迁移
-- =====================================================================

CREATE EXTENSION IF NOT EXISTS vector;
CREATE EXTENSION IF NOT EXISTS pg_trgm;

-- ---------------------------------------------------------------------
-- 0. 用户（内置邮箱密码认证 + RBAC：admin / editor / viewer，NFR-SEC-01）
-- ---------------------------------------------------------------------
CREATE TABLE users (
    id            BIGSERIAL PRIMARY KEY,
    email         text UNIQUE NOT NULL,
    display_name  text,
    role          text NOT NULL DEFAULT 'viewer' CHECK (role IN ('admin','editor','viewer')),
    password_hash text,                                    -- 邮箱密码登录（Argon2/bcrypt 哈希）；外部 IdP 时为空
    is_active     boolean NOT NULL DEFAULT true,
    created_at    timestamptz NOT NULL DEFAULT now()
);

-- ---------------------------------------------------------------------
-- 1. 信源与采集
-- ---------------------------------------------------------------------
CREATE TABLE sources (
    id                      BIGSERIAL PRIMARY KEY,
    name                    text NOT NULL,
    source_type             text NOT NULL CHECK (source_type IN
                              ('paper','official_blog','github','media','community','newsletter','policy','funding','social')),
    homepage_url            text NOT NULL,
    feed_url                text,                         -- RSS/Atom/API 地址
    fetch_method            text NOT NULL CHECK (fetch_method IN ('rss','api','html','playwright','github_api')),
    language                text NOT NULL DEFAULT 'en',   -- en / zh
    credibility_tier        smallint NOT NULL CHECK (credibility_tier BETWEEN 1 AND 4), -- 1 一手 … 4 自媒体
    source_weight           numeric(4,3) NOT NULL DEFAULT 0.5,                          -- 参与评分与热度计算
    fetch_interval_minutes  integer NOT NULL DEFAULT 60,
    robots_allowed          boolean NOT NULL DEFAULT true,
    store_full_text         boolean NOT NULL DEFAULT false, -- 版权：默认只存摘要与元数据
    enabled                 boolean NOT NULL DEFAULT true,
    config                  jsonb NOT NULL DEFAULT '{}',    -- CSS 选择器、分页、鉴权等
    last_fetched_at         timestamptz,
    last_status             text,
    consecutive_failures    integer NOT NULL DEFAULT 0,
    created_at              timestamptz NOT NULL DEFAULT now(),
    UNIQUE (homepage_url, feed_url)
);

CREATE TABLE crawl_runs (
    id            BIGSERIAL PRIMARY KEY,
    source_id     bigint NOT NULL REFERENCES sources(id) ON DELETE CASCADE,
    agent_run_id  bigint,                                  -- 稍后补外键（见文末）
    started_at    timestamptz NOT NULL DEFAULT now(),
    finished_at   timestamptz,
    status        text NOT NULL DEFAULT 'running' CHECK (status IN ('running','success','partial','failed')),
    items_found   integer NOT NULL DEFAULT 0,
    items_new     integer NOT NULL DEFAULT 0,
    error         text
);
CREATE INDEX idx_crawl_runs_source_time ON crawl_runs (source_id, started_at DESC);

-- 原始抓取记录：只做去重与快照索引，不参与对外展示
CREATE TABLE raw_documents (
    id             BIGSERIAL PRIMARY KEY,
    source_id      bigint NOT NULL REFERENCES sources(id),
    crawl_run_id   bigint REFERENCES crawl_runs(id) ON DELETE SET NULL,
    url            text NOT NULL,
    canonical_url  text NOT NULL,                          -- 去除追踪参数、统一协议与尾斜杠
    url_hash       char(64) NOT NULL UNIQUE,               -- sha256(canonical_url)，一级去重
    content_hash   char(64),                               -- 正文哈希，二级去重
    simhash        bigint,                                 -- 近重复检测
    title          text,
    published_at   timestamptz,
    fetched_at     timestamptz NOT NULL DEFAULT now(),
    http_status    integer,
    snapshot_path  text,                                   -- 对象存储路径，仅内部使用
    raw_meta       jsonb NOT NULL DEFAULT '{}'
);
CREATE INDEX idx_raw_documents_content_hash ON raw_documents (content_hash);
CREATE INDEX idx_raw_documents_published ON raw_documents (published_at DESC);

-- ---------------------------------------------------------------------
-- 2. 事件（多篇报道合并为一个事件，趋势统计以事件为单位）
-- ---------------------------------------------------------------------
CREATE TABLE events (
    id                    BIGSERIAL PRIMARY KEY,
    title                 text NOT NULL,
    summary               text,
    event_type            text CHECK (event_type IN
                            ('model_release','paper','open_source','funding','product','policy','partnership','incident','other')),
    first_seen_at         timestamptz NOT NULL,
    last_seen_at          timestamptz NOT NULL,
    article_count         integer NOT NULL DEFAULT 0,
    source_count          integer NOT NULL DEFAULT 0,
    heat_score            numeric(10,4) NOT NULL DEFAULT 0,
    status                text NOT NULL DEFAULT 'active' CHECK (status IN ('active','cooling','archived')),
    verification_status   text NOT NULL DEFAULT 'unverified' CHECK (verification_status IN ('unverified','corroborated','confirmed')), -- 仅有 T3/T4 来源时为 unverified（待证实），不得写入事实类知识
    canonical_article_id  bigint,                          -- 最权威报道，稍后补外键
    centroid              vector(1024),                    -- 事件向量中心，用于新文章归并
    created_at            timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX idx_events_last_seen ON events (last_seen_at DESC);
CREATE INDEX idx_events_centroid ON events USING hnsw (centroid vector_cosine_ops);

-- ---------------------------------------------------------------------
-- 3. 文章（经 Analyst Agent 处理后的结构化资讯）
-- ---------------------------------------------------------------------
CREATE TABLE articles (
    id                BIGSERIAL PRIMARY KEY,
    raw_document_id   bigint NOT NULL UNIQUE REFERENCES raw_documents(id) ON DELETE CASCADE,
    source_id         bigint NOT NULL REFERENCES sources(id),
    event_id          bigint REFERENCES events(id) ON DELETE SET NULL,
    duplicate_of      bigint REFERENCES articles(id),      -- 被判定为近重复时指向主文章
    url               text NOT NULL,
    title             text NOT NULL,
    author            text,
    language          text,
    published_at      timestamptz,
    body_text         text,                                -- 仅 store_full_text=true 的信源保存
    summary           text NOT NULL,                       -- 忠实摘要，必须来自原文
    summary_zh        text,
    key_points        jsonb NOT NULL DEFAULT '[]',         -- [{"point": "...", "evidence": "原文片段/偏移"}]
    category          text CHECK (category IN
                        ('model','paper','tool','open_source','funding','policy','application','infra','research','other')),
    tags              text[] NOT NULL DEFAULT '{}',
    importance_score  numeric(5,2),                        -- 0-100
    novelty_score     numeric(5,2),
    credibility_score numeric(5,2),
    final_score       numeric(5,2),
    status            text NOT NULL DEFAULT 'pending' CHECK (status IN
                        ('pending','analyzed','reviewed','rejected','archived')),
    model_version     text,                                -- 产出摘要的模型，便于回溯与重跑
    prompt_version    text,                                -- 产出摘要的提示词版本，便于重跑对比
    analyzed_at       timestamptz,
    created_at        timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX idx_articles_published ON articles (published_at DESC);
CREATE INDEX idx_articles_event ON articles (event_id);
CREATE INDEX idx_articles_category_time ON articles (category, published_at DESC);
CREATE INDEX idx_articles_tags ON articles USING gin (tags);
CREATE INDEX idx_articles_title_trgm ON articles USING gin (title gin_trgm_ops);

ALTER TABLE events
    ADD CONSTRAINT fk_events_canonical_article
    FOREIGN KEY (canonical_article_id) REFERENCES articles(id) ON DELETE SET NULL;

-- 向量分块：语义检索与问答的基础
CREATE TABLE article_chunks (
    id            BIGSERIAL PRIMARY KEY,
    article_id    bigint NOT NULL REFERENCES articles(id) ON DELETE CASCADE,
    chunk_index   integer NOT NULL,
    content       text NOT NULL,
    token_count   integer,
    embedding     vector(1024),
    embedding_model text,                                  -- 产出向量的模型标识，换模型后据此识别待重建数据
    tsv           tsvector,                                -- 关键词检索（应用层 jieba 分词后写入），与向量做混合检索
    UNIQUE (article_id, chunk_index)
);
CREATE INDEX idx_chunks_embedding ON article_chunks USING hnsw (embedding vector_cosine_ops);
CREATE INDEX idx_chunks_tsv ON article_chunks USING gin (tsv);

-- ---------------------------------------------------------------------
-- 4. 实体与关系
-- ---------------------------------------------------------------------
CREATE TABLE entities (
    id              BIGSERIAL PRIMARY KEY,
    name            text NOT NULL,
    canonical_name  text NOT NULL,                         -- 归一化名称，如 "GPT-4o"
    entity_type     text NOT NULL CHECK (entity_type IN
                      ('company','organization','person','model','product','technology','dataset','repo','paper','benchmark','regulation')),
    aliases         text[] NOT NULL DEFAULT '{}',
    description     text,
    external_ids    jsonb NOT NULL DEFAULT '{}',           -- github_repo / hf_model / arxiv_id / wikidata 等
    embedding       vector(1024),
    first_seen_at   timestamptz,
    last_seen_at    timestamptz,
    mention_count   integer NOT NULL DEFAULT 0,
    merged_into     bigint REFERENCES entities(id),        -- 实体合并后保留指向
    created_at      timestamptz NOT NULL DEFAULT now(),
    UNIQUE (entity_type, canonical_name)
);
CREATE INDEX idx_entities_aliases ON entities USING gin (aliases);
CREATE INDEX idx_entities_name_trgm ON entities USING gin (name gin_trgm_ops);

CREATE TABLE article_entities (
    article_id     bigint NOT NULL REFERENCES articles(id) ON DELETE CASCADE,
    entity_id      bigint NOT NULL REFERENCES entities(id) ON DELETE CASCADE,
    role           text CHECK (role IN ('subject','mentioned','author','competitor')),
    mention_count  integer NOT NULL DEFAULT 1,
    confidence     numeric(4,3),
    PRIMARY KEY (article_id, entity_id)
);
CREATE INDEX idx_article_entities_entity ON article_entities (entity_id);

-- 三元组关系，如 (OpenAI) -[released]-> (某模型)，每条关系必须有出处
CREATE TABLE entity_relations (
    id            BIGSERIAL PRIMARY KEY,
    subject_id    bigint NOT NULL REFERENCES entities(id) ON DELETE CASCADE,
    predicate     text NOT NULL,                           -- released / acquired / invested_in / based_on / competes_with ...
    object_id     bigint NOT NULL REFERENCES entities(id) ON DELETE CASCADE,
    article_id    bigint NOT NULL REFERENCES articles(id) ON DELETE CASCADE,
    confidence    numeric(4,3),
    valid_from    timestamptz,
    valid_to      timestamptz,
    created_at    timestamptz NOT NULL DEFAULT now(),
    UNIQUE (subject_id, predicate, object_id, article_id)
);
CREATE INDEX idx_relations_subject ON entity_relations (subject_id);
CREATE INDEX idx_relations_object ON entity_relations (object_id);

-- ---------------------------------------------------------------------
-- 5. 主题（层级分类 + 新兴话题）
-- ---------------------------------------------------------------------
CREATE TABLE topics (
    id            BIGSERIAL PRIMARY KEY,
    name          text NOT NULL,
    slug          text NOT NULL UNIQUE,
    description   text,
    parent_id     bigint REFERENCES topics(id),
    keywords      text[] NOT NULL DEFAULT '{}',
    embedding     vector(1024),
    origin        text NOT NULL DEFAULT 'manual' CHECK (origin IN ('manual','discovered')), -- discovered 来自聚类
    is_emerging   boolean NOT NULL DEFAULT false,
    status        text NOT NULL DEFAULT 'active' CHECK (status IN ('candidate','active','merged','archived')),
    created_at    timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE article_topics (
    article_id  bigint NOT NULL REFERENCES articles(id) ON DELETE CASCADE,
    topic_id    bigint NOT NULL REFERENCES topics(id) ON DELETE CASCADE,
    score       numeric(4,3),
    PRIMARY KEY (article_id, topic_id)
);
CREATE INDEX idx_article_topics_topic ON article_topics (topic_id);

-- ---------------------------------------------------------------------
-- 6. 趋势：外部热度信号 + 每日聚合指标
-- ---------------------------------------------------------------------
-- 时间序列原始信号：GitHub star、HN 分数、HF likes、Reddit 分数等
CREATE TABLE external_signals (
    id           BIGSERIAL PRIMARY KEY,
    entity_id    bigint REFERENCES entities(id) ON DELETE CASCADE,
    article_id   bigint REFERENCES articles(id) ON DELETE CASCADE,
    signal_type  text NOT NULL CHECK (signal_type IN
                   ('github_stars','github_forks','hn_points','hn_comments','reddit_score','reddit_comments','hf_likes','hf_downloads','arxiv_citations')),
    value        numeric NOT NULL,
    captured_at  timestamptz NOT NULL DEFAULT now(),
    CHECK (entity_id IS NOT NULL OR article_id IS NOT NULL)
);
CREATE INDEX idx_signals_entity_time ON external_signals (entity_id, signal_type, captured_at DESC);
CREATE INDEX idx_signals_article_time ON external_signals (article_id, signal_type, captured_at DESC);

-- 热度公式（建议在应用层配置并版本化）：
-- heat = a*ln(1+事件数) + b*Σ(来源权重) + c*star增速(7d) + d*讨论量
CREATE TABLE topic_metrics_daily (
    topic_id             bigint NOT NULL REFERENCES topics(id) ON DELETE CASCADE,
    metric_date          date NOT NULL,
    event_count          integer NOT NULL DEFAULT 0,        -- 以事件而非文章计数，避免转载放大
    article_count        integer NOT NULL DEFAULT 0,
    weighted_score       numeric(10,4) NOT NULL DEFAULT 0,  -- 按来源权重加权
    source_count         integer NOT NULL DEFAULT 0,
    github_stars_delta   integer NOT NULL DEFAULT 0,
    discussion_count     integer NOT NULL DEFAULT 0,
    heat_score           numeric(10,4) NOT NULL DEFAULT 0,
    growth_rate_7d       numeric(8,4),
    heat_formula_version text NOT NULL DEFAULT 'heat_v1',   -- 计算该行所用的热度公式版本
    PRIMARY KEY (topic_id, metric_date)
);

CREATE TABLE entity_metrics_daily (
    entity_id            bigint NOT NULL REFERENCES entities(id) ON DELETE CASCADE,
    metric_date          date NOT NULL,
    event_count          integer NOT NULL DEFAULT 0,
    article_count        integer NOT NULL DEFAULT 0,
    weighted_score       numeric(10,4) NOT NULL DEFAULT 0,
    source_count         integer NOT NULL DEFAULT 0,
    github_stars_delta   integer NOT NULL DEFAULT 0,
    discussion_count     integer NOT NULL DEFAULT 0,
    heat_score           numeric(10,4) NOT NULL DEFAULT 0,
    growth_rate_7d       numeric(8,4),
    heat_formula_version text NOT NULL DEFAULT 'heat_v1',   -- 计算该行所用的热度公式版本
    PRIMARY KEY (entity_id, metric_date)
);

-- 趋势发现结果（新兴话题、异常飙升、衰退）
CREATE TABLE trend_signals (
    id           BIGSERIAL PRIMARY KEY,
    trend_type   text NOT NULL CHECK (trend_type IN ('emerging','surging','declining','co_occurrence')),
    topic_id     bigint REFERENCES topics(id) ON DELETE CASCADE,
    entity_id    bigint REFERENCES entities(id) ON DELETE CASCADE,
    period_start date NOT NULL,
    period_end   date NOT NULL,
    strength     numeric(8,4),
    explanation  text,                                      -- LLM 解读，须附证据文章
    evidence     jsonb NOT NULL DEFAULT '[]',               -- [{article_id, event_id}]
    detector_version text NOT NULL DEFAULT 'detector_v1',   -- 信号检测规则版本
    created_at   timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX idx_trend_signals_period ON trend_signals (period_end DESC, trend_type);

-- ---------------------------------------------------------------------
-- 7. 知识库条目（沉淀后的结论性知识，带版本与时效）
-- ---------------------------------------------------------------------
CREATE TABLE knowledge_items (
    id             BIGSERIAL PRIMARY KEY,
    kind           text NOT NULL CHECK (kind IN ('fact','definition','summary','timeline','comparison')),
    title          text NOT NULL,
    content        text NOT NULL,
    entity_id      bigint REFERENCES entities(id) ON DELETE SET NULL,
    topic_id       bigint REFERENCES topics(id) ON DELETE SET NULL,
    status         text NOT NULL DEFAULT 'active' CHECK (status IN ('active','outdated','superseded','disputed')),
    supersedes_id  bigint REFERENCES knowledge_items(id),   -- 新版本替代旧版本
    confidence     numeric(4,3),
    valid_from     timestamptz NOT NULL DEFAULT now(),
    valid_to       timestamptz,
    embedding      vector(1024),
    created_by_run bigint,                                  -- 稍后补外键
    created_at     timestamptz NOT NULL DEFAULT now(),
    updated_at     timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX idx_knowledge_embedding ON knowledge_items USING hnsw (embedding vector_cosine_ops);
CREATE INDEX idx_knowledge_status ON knowledge_items (status, kind);

-- 每条知识必须可追溯到原文
CREATE TABLE knowledge_citations (
    knowledge_item_id  bigint NOT NULL REFERENCES knowledge_items(id) ON DELETE CASCADE,
    article_id         bigint NOT NULL REFERENCES articles(id) ON DELETE CASCADE,
    chunk_id           bigint REFERENCES article_chunks(id) ON DELETE SET NULL,
    quote              text,                                -- 支撑片段（控制长度，遵守版权）
    stance             text NOT NULL DEFAULT 'supports' CHECK (stance IN ('supports','contradicts')),
    PRIMARY KEY (knowledge_item_id, article_id)
);

-- ---------------------------------------------------------------------
-- 8. 报告（日报 / 周报 / 专题）
-- ---------------------------------------------------------------------
CREATE TABLE reports (
    id            BIGSERIAL PRIMARY KEY,
    report_type   text NOT NULL CHECK (report_type IN ('daily','weekly','topic','custom')),
    title         text NOT NULL,
    period_start  date,
    period_end    date,
    topic_id      bigint REFERENCES topics(id) ON DELETE SET NULL,
    content_md    text NOT NULL,
    status        text NOT NULL DEFAULT 'draft' CHECK (status IN ('draft','reviewing','published','rejected')),
    agent_run_id  bigint,                                   -- 稍后补外键
    published_at  timestamptz,
    created_at    timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX idx_reports_type_period ON reports (report_type, period_end DESC);

CREATE TABLE report_citations (
    report_id   bigint NOT NULL REFERENCES reports(id) ON DELETE CASCADE,
    ref_no      integer NOT NULL,                            -- 报告内 [1] [2] 编号
    article_id  bigint NOT NULL REFERENCES articles(id) ON DELETE CASCADE,
    PRIMARY KEY (report_id, ref_no)
);

-- ---------------------------------------------------------------------
-- 9. 订阅与通知（持续追踪）
-- ---------------------------------------------------------------------
CREATE TABLE subscriptions (
    id             BIGSERIAL PRIMARY KEY,
    user_id        bigint NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    target_type    text NOT NULL CHECK (target_type IN ('topic','entity','keyword','source')),
    topic_id       bigint REFERENCES topics(id) ON DELETE CASCADE,
    entity_id      bigint REFERENCES entities(id) ON DELETE CASCADE,
    source_id      bigint REFERENCES sources(id) ON DELETE CASCADE,
    keyword_query  text,
    min_score      numeric(5,2) NOT NULL DEFAULT 60,        -- 低于此分不推送
    channel        text NOT NULL DEFAULT 'in_app' CHECK (channel IN ('in_app','email','webhook')),
    frequency      text NOT NULL DEFAULT 'daily' CHECK (frequency IN ('realtime','daily','weekly')),
    active         boolean NOT NULL DEFAULT true,
    created_at     timestamptz NOT NULL DEFAULT now(),
    CHECK (
        (target_type = 'topic'   AND topic_id IS NOT NULL) OR
        (target_type = 'entity'  AND entity_id IS NOT NULL) OR
        (target_type = 'source'  AND source_id IS NOT NULL) OR
        (target_type = 'keyword' AND keyword_query IS NOT NULL)
    )
);

CREATE TABLE notifications (
    id               BIGSERIAL PRIMARY KEY,
    subscription_id  bigint NOT NULL REFERENCES subscriptions(id) ON DELETE CASCADE,
    article_id       bigint REFERENCES articles(id) ON DELETE CASCADE,
    event_id         bigint REFERENCES events(id) ON DELETE CASCADE,
    channel          text NOT NULL DEFAULT 'in_app' CHECK (channel IN ('in_app','email','webhook')),
    status           text NOT NULL DEFAULT 'pending' CHECK (status IN ('pending','sending','sent','failed')),
    attempt_count    integer NOT NULL DEFAULT 0,
    error            text,
    sent_at          timestamptz,
    read_at          timestamptz,
    created_at       timestamptz NOT NULL DEFAULT now()
);

-- ---------------------------------------------------------------------
-- 10. Agent 运行、审计与审核
-- ---------------------------------------------------------------------
CREATE TABLE agent_runs (
    id                 BIGSERIAL PRIMARY KEY,
    user_id            bigint REFERENCES users(id),
    trigger_type       text NOT NULL CHECK (trigger_type IN ('user','schedule','subscription')),
    goal               text NOT NULL,                       -- 用户原始指令
    status             text NOT NULL DEFAULT 'queued' CHECK (status IN
                         ('queued','running','waiting_review','succeeded','failed','cancelled')),
    plan               jsonb,                               -- Orchestrator 规划的子任务 DAG
    checkpoint         jsonb,                               -- 断点恢复所需状态
    token_budget       integer,
    max_steps          integer,                             -- 本任务允许的最大步数（Orchestrator 与各节点合计上限由 Runtime 解释）
    tokens_used        integer NOT NULL DEFAULT 0,
    cost_usd           numeric(10,4) NOT NULL DEFAULT 0,
    langfuse_trace_id  text,
    error              text,
    started_at         timestamptz,
    finished_at        timestamptz,
    created_at         timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX idx_agent_runs_status ON agent_runs (status, created_at DESC);

CREATE TABLE agent_steps (
    id           BIGSERIAL PRIMARY KEY,
    run_id       bigint NOT NULL REFERENCES agent_runs(id) ON DELETE CASCADE,
    step_no      integer NOT NULL,
    agent_name   text NOT NULL CHECK (agent_name IN
                   ('orchestrator','collector','analyst','knowledge','trend','report','reviewer')),
    tool_name    text,
    input        jsonb,
    output       jsonb,
    tokens_in    integer,
    tokens_out   integer,
    latency_ms   integer,
    status       text NOT NULL DEFAULT 'ok' CHECK (status IN ('ok','error','retried','skipped')),
    error        text,
    created_at   timestamptz NOT NULL DEFAULT now(),
    UNIQUE (run_id, step_no)
);

-- 事实校验、引用核查、人工抽检统一记录
CREATE TABLE reviews (
    id             BIGSERIAL PRIMARY KEY,
    target_type    text NOT NULL CHECK (target_type IN ('article','knowledge_item','report','trend_signal')),
    target_id      bigint NOT NULL,
    check_type     text NOT NULL CHECK (check_type IN ('fact_check','citation_check','dedup_check','human_review')),
    verdict        text NOT NULL CHECK (verdict IN ('pass','fail','needs_revision')),
    details        jsonb,
    reviewer_type  text NOT NULL CHECK (reviewer_type IN ('llm','rule','human')),
    reviewer_id    bigint REFERENCES users(id),
    agent_run_id   bigint REFERENCES agent_runs(id) ON DELETE SET NULL,
    created_at     timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX idx_reviews_target ON reviews (target_type, target_id);

-- 评估集：摘要忠实度、分类准确率、重要性排序等回归测试用
CREATE TABLE eval_cases (
    id            BIGSERIAL PRIMARY KEY,
    task_type     text NOT NULL CHECK (task_type IN ('summary','classification','entity_extraction','importance_rank','dedup','qa')),
    input_ref     jsonb NOT NULL,
    expected      jsonb NOT NULL,
    -- 评测标注来源（TD-10）：human=人工金标；baseline=现有产出基线（不可对外宣称准确率）；model=模型生成
    label_source  text NOT NULL DEFAULT 'baseline' CHECK (label_source IN ('human','baseline','model')),
    labeled_by    text,
    labeled_at    timestamptz,
    notes         text,
    created_at    timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX idx_eval_cases_task_label ON eval_cases (task_type, label_source);

CREATE TABLE eval_results (
    id             BIGSERIAL PRIMARY KEY,
    eval_case_id   bigint NOT NULL REFERENCES eval_cases(id) ON DELETE CASCADE,
    model_version  text NOT NULL,
    prompt_version text,
    actual         jsonb,
    score          numeric(5,4),
    created_at     timestamptz NOT NULL DEFAULT now()
);

-- ---------------------------------------------------------------------
-- 11. 补充循环依赖的外键
-- ---------------------------------------------------------------------
ALTER TABLE crawl_runs       ADD CONSTRAINT fk_crawl_runs_agent_run  FOREIGN KEY (agent_run_id)   REFERENCES agent_runs(id) ON DELETE SET NULL;
ALTER TABLE knowledge_items  ADD CONSTRAINT fk_knowledge_agent_run   FOREIGN KEY (created_by_run) REFERENCES agent_runs(id) ON DELETE SET NULL;
ALTER TABLE reports          ADD CONSTRAINT fk_reports_agent_run     FOREIGN KEY (agent_run_id)   REFERENCES agent_runs(id) ON DELETE SET NULL;

-- ---------------------------------------------------------------------
-- 12. 默认账号（NFR-SEC-01 / FR-API-08 / TD-D26）
--     不再在 schema.sql 中写入固定弱密码账号，避免生产初始化即产生可猜解口令。
--     开发/验收（APP_ENV!=production）：
--         cd backend && python scripts/seed_users.py
--         → admin / 123456（role=admin）、user001 / 123456（role=viewer）
--     生产（APP_ENV=production）：
--         python scripts/seed_users.py --random
--         或 python scripts/create_user.py --email admin --random --role admin
--         密码以 Argon2id 哈希写入 users.password_hash，随机密码仅打印一次。
-- ---------------------------------------------------------------------
