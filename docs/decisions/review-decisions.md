# 评审决议记录：Q1~Q20 待确认事项

- 日期：2026-12-14
- 依据：`docs/IMPLEMENTATION-PLAN.md` 第 3 章（原 `DEVELOPMENT_PLAN.md` 第 17 章，2026-12-15 拆分）、`CLAUDE.md`【项目约束】（轨迹埋点）、15 源健康检查实测结果
- 结论：**Q1~Q18 全部按文档中的建议默认值执行**（用户确认）；**Q19 Langfuse 轨迹埋点清单全部采纳**（用户确认，2026-12-14）；**Q20 GitHub Releases 改用 GitHub API**（用户确认，2026-12-14）
- 约束：以下决议生效后作为开发依据；如后续变更，在本文件追加记录并递增版本。

| 编号 | 事项 | 决议（按建议默认值） | 落地位置 |
|---|---|---|---|
| Q1 | 团队人力与上线时间 | 1~2 后端 + 1 前端；阶段 0 起约 11 周完成三期（W1 起算，阶段 0 从 2026-12-15 开始） | `docs/IMPLEMENTATION-PLAN.md` §1 |
| Q2 | LLM 供应商与三档模型 | 模型全部配置化：`LLM_SMALL` / `LLM_MEDIUM` / `LLM_STRONG`；强模型用于规划/报告/问答/核查，小模型用于粗筛/摘要；具体供应商与 Key 由部署时通过环境变量提供 | `backend/app/core/config.py`（`LLMSettings`） |
| Q3 | Embedding 与中文全文检索 | 自托管 bge-m3（1024 维，通过 `EMBEDDING_BASE_URL` 调用）；中文关键词检索由应用层 jieba 分词后写入 `article_chunks.tsv`，不依赖数据库分词扩展 | `backend/app/core/config.py`；后续 `pipeline/chunking.py` |
| Q4 | schema 增补 | 采纳 S1~S10，已合入 `schema.sql`；S11/S12 留待二期评估 | `schema.sql` |
| Q5 | 评分权重、阈值与热度系数 | 采用计划 6.4 / 6.2.5 初始值并配置化、版本化（`scoring_v1`、`heat_v1`），上线后用数据校准 | `backend/app/core/config.py`（`SCORING_VERSION`、`HEAT_FORMULA_VERSION`） |
| Q6 | 认证方案与权限 | 内置邮箱密码 + JWT（access 30 分钟、refresh 7 天）；不开放自助注册，由 admin 创建；RBAC 按计划第 9 章矩阵 | `schema.sql`（S9）；`backend/app/core/security.py` |
| Q7 | 对象存储 | 开发用 MinIO；生产待部署时确定；快照保留 180 天 | `deploy/docker-compose.yml`、`S3_SNAPSHOT_RETENTION_DAYS` |
| Q8 | Langfuse | 通过环境变量配置（自托管或云均可）；密钥不入库 | `.env.example` |
| Q9 | 成功指标目标值 | 采用计划 12.3 表格；每日处理量上线 2 周后校准 | `DEVELOPMENT_PLAN.md` §12.3 |
| Q10 | 告警渠道 | Webhook（群机器人）+ 邮件；具体地址由环境变量 `ALERT_WEBHOOK_URL` 提供 | `.env.example` |
| Q11 | 部署目标环境 | 单机 Docker Compose + 反向代理 HTTPS | `deploy/docker-compose.yml` |
| Q12 | 邮件推送服务商 | 三期再定；先用站内 + Webhook | — |
| Q13 | 前端 UI 与图表库 | UI：Ant Design；图表：ECharts | 前端阶段实施 |
| Q14 | 内容哈希/SimHash 命中的重复文档 | 保留 `raw_documents` 记录（审计需要），跳过后续分析，不计入 `items_new` | 后续 Collector 实现 |
| Q15 | 调度时区与时间点 | `Asia/Shanghai`；时间点按计划 8.3 表 | `backend/app/workers/beat_schedule.py` |
| Q16 | 原文快照合规边界 | 仅保存提取后的正文 + 必要元数据；保留 180 天 | Collector 实现 |
| Q17 | 人工抽检比例与报告发布审核 | 抽检 10 篇/日；日报/周报一期先人工审核发布（editor+），稳定后可配置自动发布 | 后续 Review/Report 实现 |
| Q18 | 用户指令是否可触发写库 | 允许 editor+ 通过 API 触发，写库统一走同一 Runtime 与 Review Layer | 后续 Runtime 实现 |

## schema 增补落地明细（S1~S10 → `schema.sql`）

| 编号 | 变更 |
|---|---|
| S1 | `subscriptions` 增加 `source_id` 及按 `target_type` 校验目标列非空的 CHECK 约束 |
| S2 | `events` 增加 `verification_status`（unverified / corroborated / confirmed） |
| S3 | `topic_metrics_daily`、`entity_metrics_daily` 增加 `heat_formula_version`；`trend_signals` 增加 `detector_version` |
| S4 | `entity_metrics_daily` 补齐 `source_count`、`discussion_count` |
| S5 | `agent_runs` 增加 `max_steps` |
| S6 | `articles` 增加 `prompt_version`；`article_chunks` 增加 `embedding_model` |
| S7 | 不改 schema：应用层 jieba 分词写入 `tsv` |
| S8 | 不改 schema：快照失败保留 `raw_meta` 降级 |
| S9 | `users` 增加 `password_hash`、`is_active` |
| S10 | `notifications` 增加 `channel`、`status`、`error`、`attempt_count` |

## v2 追加（2026-12-14，`CLAUDE.md` 更新同步）

`CLAUDE.md`【项目约束】新增一条：

> 项目关键节点进行轨迹埋点，先列出符合langfus评估的轨迹位置信息进行人工审核，符合条件后并入项目规范

该约束本身规定了「先列清单 → 人工审核 → 符合条件才并入规范」的流程，登记为审核事项：

| 编号 | 事项 | 状态 | 材料 | 落地位置 |
|---|---|---|---|---|
| Q19 | Langfuse 轨迹埋点位置清单审核（埋点层级、记录字段、必填/采样，以及与 Langfuse 评估的对接方式） | ✅ 已审核通过（2026-12-14，全部采纳） | `docs/langfuse-trace-points.md`（T-01~T-24 + 命名约定 §一 + 评估对接映射 §三 + 审核结论 §四） | 已回写 `DEVELOPMENT_PLAN.md` §6.9（v0.4）与需求追踪矩阵 `NFR-OBS-02`（完成）/ `NFR-OBS-03`（埋点实施，未开始） |

审核结论：用户确认「全部采纳」——T-01~T-24 无调整、无驳回，命名约定与评估对接映射一并通过；级别分布为必填 17 项、建议 6 项、可选 1 项。埋点随对应里程碑实现与验收。

## v3 追加（2026-12-14，全量信源健康检查后）

| 编号 | 事项 | 决议 | 落地 |
|---|---|---|---|
| Q20 | GitHub Releases 信源被 `github.com/robots.txt`（`Disallow: /*.atom$`）禁止抓取 `releases.atom`，如何处理 | 用户确认：**改用 GitHub API**（`fetch_method=github_api`，GitHub REST API `GET /repos/{owner}/{repo}/releases`，遵守 API 条款与限速；凭据 `GITHUB_TOKEN`，建议只读细粒度 Token；匿名 60 次/小时/IP，认证后 5000 次/小时） | `backend/scripts/seed_sources.py`（信源配置）、`backend/scripts/source_healthcheck.py`（`_check_github_api`）、`backend/app/core/config.py`（`github_token`）、`.env.example`（`GITHUB_TOKEN`）、`backend/tests/unit/test_github_api_check.py`；文档同步至 `README.md`、`DEVELOPMENT_PLAN.md` §11.1、需求追踪矩阵 v1.3 |

备注：2026-12-14 实测时本机出口 IP 的 GitHub API 匿名配额（60 次/小时）已被用尽（HTTP 403，`x-ratelimit-remaining: 0`，重置时间 2026-12-14T12:49:15Z），该信源当时保持 `enabled=false`。用户随后在本地 `.env` 填入 `GITHUB_TOKEN`（未入库、未提交），复验结果：`github_releases` 为 **ok**（认证配额 5000 次/小时，`langchain-ai/langchain`、`langchain-ai/langgraph` 均 HTTP 200、各 5 条、标题/链接/时间覆盖率 100%）；全量 15 源重跑为 **14 ok / 1 degraded（机器之心）/ 0 blocked / 0 broken**；`sources` 表 15 条全部 `enabled=true`。同步修复：GitHub API 检查对连接重置类网络抖动重试 1 次；`seed_sources.py --enable-from-report` 对部分报告（如 `--only` 单源检查）未包含的信源保持原启停状态，避免误停用。

## v4 实施备注（2026-12-14，阶段 0 收尾；非需求决策，供知悉）

| 事项 | 情况 | 处理 |
|---|---|---|
| MinIO 镜像 | `minio/minio`、`minio/mc` 官方镜像拉取返回 registry denied；`quay.io/minio/*` 返回 401 | compose 暂用本机已有的同名 MinIO 发行版镜像 `pgsty/minio:RELEASE.2026-06-18T00-00-00Z`（可通过 `MINIO_IMAGE` 环境变量覆盖），其内置 `mc`/`curl`，建桶与健康检查均验证通过 |
| 前端容器镜像 | `deploy/Dockerfile.frontend` 与 compose `frontend` 服务已编写，但本机拉取 `node:20-alpine` 超时（`docker manifest inspect` 25s 超时），未能完成镜像构建 | `frontend` 服务放入 `frontend` profile，不影响默认 `up`；宿主 `npm ci && npm run build` 已验证通过 |
| LLM / Embedding 冒烟 | 用户已在本地 `.env` 填入三档 DeepSeek `deepseek-flash` 配置（`provider=OpenAI`，`base_url=https://api.deepseek.com`）；Embedding 为本机 Ollama 模型 `bge-m3`（存放在 `~/.ollama/models`，服务 `127.0.0.1:11434`，1024 维） | **实测 4/4 通过**：三档 LLM 回复 `pong`（约 340~440ms）；Embedding 配置 `EMBEDDING_PROVIDER=openai_compatible`、`EMBEDDING_MODEL=bge-m3`、`EMBEDDING_BASE_URL=http://localhost:11434/v1`，返回 `dim=1024`（冷启动约 16s、热调用 19~40ms）；compose 对 api/worker/beat 覆盖容器内地址 `http://host.docker.internal:11434/v1`（`EMBEDDING_BASE_URL_DOCKER` 可改），容器内冒烟同样通过 |
| Alembic | `alembic.ini` 含中文注释在 Windows 下会被 configparser 以 GBK 读取而报错 | `alembic.ini` 保持纯 ASCII，说明写在 `alembic/env.py` 与版本文件中；`alembic/env.py` 优先读取环境变量 `DATABASE_URL`，本机执行需显式传入 localhost 连接串 |

