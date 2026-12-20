# AI Radar 部署与运维手册

> 适用版本：2026-12-17（一期 MVP + 二期知识/趋势 + 三期订阅/MCP + P1 上线前收口：认证、成本单价、生产密码认证与 secrets 校验）。
> 目标读者：部署与值班同学。设计依据见 `DEVELOPMENT_PLAN.md`，进度见 `docs/PROGRESS.md`。

## 1. 环境要求

| 项 | 要求 |
|---|---|
| 操作系统 | Windows / Linux（当前验证环境 Windows + Docker Desktop） |
| Docker | Docker Compose v2（postgres / redis / minio / api / worker / beat） |
| 模型 | DeepSeek（或兼容 OpenAI 协议）三档 + 本地 bge-m3 ONNX 模型目录 |
| 磁盘 | 模型目录约 2.3GB；PostgreSQL 数据卷按日增量评估 |
| Python（本地调试） | 3.13（`.venv` 由 uv 管理） |

## 2. 目录与关键文件

```
deploy/docker-compose.yml     # 基础设施 + api/worker/beat
deploy/Dockerfile.backend     # 后端镜像（安装 .[collector,agent,storage,embedding]）
schema.sql                    # 数据库结构与种子（27 张业务表）
backend/alembic/              # 迁移（基线 0001_baseline）
backend/scripts/              # 种子、健康检查、冒烟、评估、重建向量、MCP Server
frontend/                     # Next.js 15 前端
docs/DEPLOYMENT.md            # 本文件
```

## 3. 配置（`.env`）

以 `.env.example` 为模板，按组填写：

| 分组 | 关键项 | 说明 |
|---|---|---|
| 基础 | `APP_ENV`、`APP_TIMEZONE`、`DATABASE_URL`、`REDIS_URL` | 容器内 `DATABASE_URL` 用服务名 `postgres`；本机脚本用 `localhost` |
| 对象存储 | `S3_ENDPOINT`、`S3_ACCESS_KEY`、`S3_SECRET_KEY`、`S3_BUCKET` | 容器内 `S3_ENDPOINT=http://minio:9000`；本机运行脚本时快照会降级为仅元数据 |
| LLM | `LLM_SMALL/MEDIUM/STRONG_*` | 三档模型；推理型模型短输出已做自动扩预算兜底（TD-D20 已关闭） |
| Embedding | `EMBEDDING_PROVIDER=local_onnx`、`EMBEDDING_MODEL_PATH`、`EMBEDDING_MODEL_PATH_DOCKER`、`EMBEDDING_MODEL_DIR_HOST` | 宿主模型目录经 compose 只读挂载到 `/models/bge-m3`；更换模型后必须执行 `scripts/reindex_embeddings.py` |
| 采集 | `GITHUB_TOKEN`、`USER_AGENT`、`HTTP_PROXY/HTTPS_PROXY` | 本机代理环境下 localhost/host.docker.internal 自动绕过 |
| 订阅通知 | `WEBHOOK_URL`、`WEBHOOK_SIGNING_SECRET`、`SMTP_HOST/PORT/USER/PASSWORD/FROM` | 未配置时对应通道投递会标记 failed 并记录原因，不影响站内通知 |
| 可观测性 | `LANGFUSE_HOST/PUBLIC_KEY/SECRET_KEY` | 未配置时自动 no-op |
| 成本单价 | `LLM_SMALL/MEDIUM/STRONG_INPUT_PRICE_PER_1K`、`..._OUTPUT_PRICE_PER_1K`、`PRICING_VERSION` | USD / 1K tokens；默认按 DeepSeek `deepseek-flash` 官网峰值+缓存未命中价（0.0003 / 0.0012，`pricing_v2`）；0 表示未配置（`cost_usd=0`），可查 `/api/v1/meta/pricing` |
| 追踪 | `LANGFUSE_TRACING_ENABLED`、`AGENT_TOKEN_BUDGET` 等 | 单次任务 token 预算与最大步数在 `agent_runs` 记录 |
| 认证 | `JWT_SECRET`、`JWT_ACCESS_TTL_MINUTES`（30）、`JWT_REFRESH_TTL_DAYS`（7）、`AUTH_EMAIL_DOMAIN`、`BOOTSTRAP_ADMIN_PASSWORD`、`BOOTSTRAP_USER_PASSWORD`、`PASSWORD_MIN_LENGTH` | 邮箱密码 + JWT（Bearer），不开放注册；角色 admin/editor/viewer；生产环境拒绝弱密码，账号用 `python scripts/seed_users.py --random` 初始化（随机密码仅打印一次） |
| 生产 DB | `POSTGRES_PASSWORD`、`POSTGRES_HOST_AUTH_METHOD=scram-sha-256` | 用 `deploy/docker-compose.prod.yml` 覆盖；`DATABASE_URL` 必须包含同一密码 |

## 4. 首次部署

```bash
# 1) 启动基础设施（postgres/redis/minio + 桶初始化）
docker compose --env-file .env -f deploy/docker-compose.yml up -d postgres redis minio minio-init

# 2) 建表（新库；schema.sql 不再写入默认弱密码账号）
docker compose --env-file .env -f deploy/docker-compose.yml exec -T postgres psql -U airadar -d airadar < schema.sql
# 或：cd backend && alembic upgrade head   # 基线 0001 + 0002_seed_default_users（生产 APP_ENV=production 时跳过种子）

# 2.1) 初始化账号（不开放自助注册）
cd backend
# 开发/验收：admin / user001（密码 123456）
python scripts/seed_users.py --database-url "postgresql+psycopg://airadar@localhost:5432/airadar"
# 生产：随机强密码（仅打印一次，请立即保存）或显式强密码
python scripts/seed_users.py --random
python scripts/seed_users.py --admin-password '<强密码>' --user-password '<强密码>'

# 3) 构建并启动后端
docker compose --env-file .env -f deploy/docker-compose.yml build api
docker compose --env-file .env -f deploy/docker-compose.yml up -d api worker-orchestration worker-collect beat

# 4) 写入信源（15 个一期 + 3 个政策源）
cd backend
python scripts/seed_sources.py --include-policy            # 本地 venv：.venv/Scripts/python.exe
python scripts/source_healthcheck.py --include-policy      # 生成 docs/source-health-report*.json
python scripts/seed_sources.py --include-policy --update-existing --enable-from-report ../docs/source-health-report.json

# 5) 冒烟
python scripts/smoke_llm.py
python scripts/reindex_embeddings.py --all                 # 首次/换模型
curl http://localhost:8000/readyz

# 6) 可选：Playwright 浏览器（JS 壳页信源，如机器之心）
#    未安装浏览器时采集自动降级 HTTP，健康检查会标记 degraded
python -m playwright install chromium                      # 容器内需在镜像构建阶段执行
```

### 4.1 生产环境（PostgreSQL 密码认证 + secrets）

```bash
# 1) 生产变量：复制模板并收紧权限（.env.production 不入库）
cp .env.production.example .env.production && chmod 600 .env.production
#    必填：POSTGRES_PASSWORD（≥24 位）、DATABASE_URL（含同一密码）、JWT_SECRET（≥32 字符）、
#          CORS_ORIGINS（具体域名）、LLM_*、S3_SECRET_KEY；启用 Webhook 时填 WEBHOOK_SIGNING_SECRET

# 2) 部署前自检（error 时退出码 1；可加 --database-url 检查默认账号弱密码）
cd backend
APP_ENV=production python scripts/security_check.py

# 3) 启动（生产覆盖启用 scram-sha-256，api/worker/beat 连接串带密码）
docker compose --env-file .env.production \
  -f deploy/docker-compose.yml -f deploy/docker-compose.prod.yml up -d

# 4) 初始化管理员（生产随机密码，仅打印一次）
python scripts/seed_users.py --random
```

`APP_ENV=production` 时 API 启动会校验 JWT/CORS/数据库密码/Webhook/S3/初始密码策略；存在 error 将拒绝启动。

### 4.2 评估回归门禁

```bash
cd backend
# 任一批次均值回退超过阈值（默认 0.05）→ 退出码 2；无历史批次自动跳过
python scripts/eval_regression.py --compare --fail-on-regression --max-regression 0.05
# 有金标后只对比人工金标（更严格）
python scripts/eval_regression.py --compare --label-source human --fail-on-regression
```

### 4.3 标注与阈值校准

```bash
cd backend
# 1) 导出标注工作表（附带最近一次预测），人工复核 expected
python scripts/eval_labels.py --export eval-worksheet.jsonl --with-predictions
# 2) 回填并标记为人工金标（label_source=human）
python scripts/eval_labels.py --import eval-worksheet.jsonl --labeled-by '<姓名>'
# 3) 只把复核通过的 case 从 baseline 提升为 human
python scripts/eval_labels.py --promote 12,15,18 --labeled-by '<姓名>'
python scripts/eval_labels.py --summary

# 4) 去重/事件归并阈值校准（样本不足会 warning，仅作参考）
python scripts/calibrate_thresholds.py              # 写 docs/threshold-calibration.json
python scripts/calibrate_thresholds.py --task dedup --dry-run --json
```

## 5. 日常运维

| 任务 | 频率 | 操作 |
|---|---|---|
| 采集派发 | 每 5 分钟（Beat） | `dispatch-due-sources` |
| 知识入库 | 每 30 分钟 | `ingest-knowledge` |
| 每日指标 / 信号 / 外部信号 | 00:30 / 01:00 / 01:30 | `compute-daily-metrics`、`detect-daily-trends`、`capture-external-signals` |
| 知识过期与实体归一 | 03:00 | `knowledge-reconcile` |
| 候选话题发现 | 02:30 | `discover-topics`（BERTopic 优先，缺依赖回退 TF-IDF） |
| 每日简报 / 周报 | 07:30 / 周一 07:30 | `daily-brief`、`weekly-report` |
| 周趋势 | 周一 07:00 | `weekly-trends` |
| 订阅匹配 / 通知投递 | 每 10 分钟 / 每 2 分钟 | `match-subscriptions`、`deliver-notifications`（新通知触发 `knowledge.reconcile_targets`） |
| 快照保留期清理 | 每日 04:00 | `cleanup-snapshots`（按 `S3_SNAPSHOT_RETENTION_DAYS` 清理内部快照并写 `raw_meta.snapshot_cleanup` 审计） |

快照清理手动演练/执行（注意宿主机运行需覆盖 `--database-url` 指向 localhost）：

```bash
cd backend
# 预演：只列出超期候选，不删除对象、不写库
.venv/Scripts/python.exe scripts/cleanup_snapshots.py --dry-run --json --database-url "postgresql+psycopg://airadar@localhost:5432/airadar"
# 执行清理（默认 limit=500；--retention-days N 可临时覆盖保留天数）
.venv/Scripts/python.exe scripts/cleanup_snapshots.py --limit 500 --database-url "postgresql+psycopg://airadar@localhost:5432/airadar"
```

新信源分批接入（以第四批 7 源为例）：

```bash
cd backend
python scripts/source_healthcheck.py --include-batch2 \
  --only google_research_blog,microsoft_research_blog,qwen_blog,the_verge_ai,mit_tech_review_ai,latent_space,lilianweng_blog \
  --output ../docs/source-health-report-batch2.json
DATABASE_URL="postgresql+psycopg://airadar@localhost:5432/airadar" \
  python scripts/seed_sources.py --include-batch2 --update-existing \
  --enable-from-report ../docs/source-health-report-batch2.json
```

查看调度：`docker exec ai-radar-beat-1 python -c "from app.workers.celery_app import celery_app; print(sorted(celery_app.conf.beat_schedule))"`

运行追踪：`GET /api/v1/runs?limit=20`、`GET /api/v1/runs/{id}/steps`、SSE `GET /api/v1/runs/{id}/stream`。

## 6. 监控与告警

- **认证**：`POST /api/v1/auth/login`（`{"email":"admin","password":"123456"}`，支持邮箱或裸账户名）→ `access_token` + `refresh_token`；业务请求带 `Authorization: Bearer <access_token>`；过期用 `POST /api/v1/auth/refresh`；`GET /api/v1/me` 校验当前用户/角色。写接口、审核、发布、订阅/通知 API 未认证返回 401、角色不足返回 403；默认账号弱密码上线前必须修改。
- **健康检查**：`/healthz`（进程）、`/readyz`（database/redis/llm/embedding）。
- **任务**：`agent_runs.status`（succeeded/waiting_review/failed）、`agent_steps` 错误、`crawl_runs` 连续失败（达阈值自动停用信源）。
- **质量**：`reviews`（引用/证据/去重/LLM 事实核查）、`eval_results`（回归批次，`scripts/eval_regression.py --compare`）。
- **可观测**：Langfuse trace（Q19 埋点 T-01~T-20），可查 token 与延迟。
- **通知**：`notifications.status=failed` 且 `attempt_count` 达上限需人工介入（检查 SMTP/Webhook 配置与对端可用性）。

## 7. 备份与恢复

```bash
# 备份
docker exec ai-radar-postgres-1 pg_dump -U airadar airadar > backup_$(date +%F).sql
# 恢复（先停 api/worker 避免写入）
docker exec -i ai-radar-postgres-1 psql -U airadar -d airadar < backup_2026-12-16.sql
```

对象存储快照为内部使用、可重采集，并按 `S3_SNAPSHOT_RETENTION_DAYS`（默认 180 天）由 `cleanup-snapshots` 清理；删除成功后清空 `raw_documents.snapshot_path` 并写 `raw_meta.snapshot_cleanup` 审计；`S3_BUCKET` 按需备份。Redis 仅存 Celery 队列，不做持久化依赖。

## 8. 常见故障

| 现象 | 排查 |
|---|---|
| `/readyz` 中 embedding 报错 | 检查 `EMBEDDING_MODEL_PATH` 与 compose 挂载（`D:/models/bge-m3` 是否存在 `onnx/model.onnx`） |
| 检索 `vector_ok=false` | Embedding 不可用或 chunk 向量与当前模型不一致 → 运行 `reindex_embeddings.py` |
| 采集失败/连续失败 | `crawl_runs.error`、robots 限制、代理；连续失败会自动停用，修复后在 `/sources` 重新启用 |
| 快照上传失败（仅元数据） | 本机运行脚本时 `S3_ENDPOINT` 指向容器名；在容器内运行或改 `localhost:9000` |
| 报告空/引用异常 | 检查 `report_citations` 与 `reviews`；LLM 事实核查失败会记录 skipped 而不阻断 |
| 趋势无信号 | 数据天数不足（emerging 需近 7 天 ≥3 个事件）；确认 Beat 指标/检测任务已运行 |
| 通知一直 failed | 检查 SMTP/Webhook 配置；失败达 `NOTIFICATION_MAX_ATTEMPTS` 后需人工重试（重置 `attempt_count` 或重新匹配） |
| 快照清理失败/积压 | 检查 `S3_*` 配置与 MinIO 连通；失败文档保留 `snapshot_path` 下次重试；用 `scripts/cleanup_snapshots.py --dry-run` 核对候选 |
| API 404（新接口） | 容器仍是旧镜像：`docker compose build api && up -d api worker-orchestration worker-collect beat` |

## 9. 升级流程

1. 拉取代码 → `docker compose build api`。
2. 如含迁移：`alembic upgrade head`（先在备份库验证）。
3. 如换 Embedding 模型/路径：更新 `.env` → 重启 → `scripts/reindex_embeddings.py --all`。
4. `up -d` 重启 api/worker/beat → `/readyz` 与 `/api/v1/trends/overview` 冒烟。
5. 运行回归：`pytest`、`scripts/security_check.py`、`scripts/eval_regression.py --compare --fail-on-regression`。

## 10. MCP Server（外部 Agent 接入）

```bash
# 安装可选依赖
uv pip install --python .venv/Scripts/python.exe ".[mcp]"
# 自检（直接调用 5 个只读工具）
.venv/Scripts/python.exe scripts/run_mcp_server.py --selftest
# stdio 启动（由客户端拉起）
.venv/Scripts/python.exe scripts/run_mcp_server.py
```

客户端配置示例见 `backend/scripts/run_mcp_server.py` 顶部注释。工具均为只读：`search_articles`、`get_article`、`search_knowledge`、`get_trend_overview`、`list_sources`。

## 11. 安全注意事项

- 已接入**认证与 RBAC**（Bearer JWT + admin/editor/viewer，2026-12-17，TD-08 关闭）：写接口、审核、发布、订阅/通知 API 需登录且按角色/归属校验；**读接口当前保持公开**，对外部署时请通过反向代理/网关限制访问。
- 默认账号弱密码已治理（TD-D26，2026-12-17）：`schema.sql`/Alembic 不再写死 `123456`；生产用 `scripts/seed_users.py --random` 或显式强密码初始化，生产环境拒绝弱密码/纯数字/短密码。开发库仍可能保留 admin/user001 的 123456，`security_check.py` 会告警。
- 不开放自助注册：账号由管理员运行 `scripts/create_user.py` 创建；JWT access 默认 30 分钟、refresh 默认 7 天并轮换。
- 生产 PostgreSQL 使用 `scram-sha-256` + 强密码（`deploy/docker-compose.prod.yml`），连接串必须带密码；开发环境才使用 trust（仅 127.0.0.1）。
- `WEBHOOK_SIGNING_SECRET` 用于 `X-AI-Radar-Signature` HMAC 校验，生产必须设置。
- 上线前执行 `APP_ENV=production python scripts/security_check.py --database-url ...`；API 启动时也会做同样校验并拒绝不安全配置。
- 只存摘要与元数据，原文快照仅内部使用；对外的文章链接指向原始出处。
