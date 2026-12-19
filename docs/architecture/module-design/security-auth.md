# 模块设计：认证、RBAC 与安全配置

> 代码：`backend/app/core/security.py`、`security_checks.py`、`app/api/v1/auth.py`、`app/services/users.py`、`backend/scripts/{create_user,seed_users,security_check}.py`。

## 1. 认证方案（Q6 / NFR-SEC-01）

- 内置邮箱 + 密码，**不开放自助注册**；账号由 admin 通过脚本或管理操作创建。
- 密码哈希：Argon2id（`argon2-cffi`）。
- JWT（HS256）：
  - access token：默认 30 分钟（`JWT_ACCESS_TTL_MINUTES`）；
  - refresh token：默认 7 天（`JWT_REFRESH_TTL_DAYS`），刷新时轮换并重新校验用户 `is_active`；
  - claims：`sub/email/role/type/jti/iat/exp`。
- 登录标识：完整邮箱或省略域名账户名（自动补全 `@AUTH_EMAIL_DOMAIN`，默认 `ai-radar.local`）。
- 接口：`POST /api/v1/auth/login`、`POST /api/v1/auth/refresh`、`GET /api/v1/me`。

## 2. RBAC 矩阵

| 能力 | admin | editor | viewer |
|---|---|---|---|
| 查看资讯/知识/趋势/报告/检索 | ✓ | ✓ | ✓ |
| 检索问答 `/qa` | ✓ | ✓ | ✓ |
| 创建任务（`POST /runs`）、取消/恢复 | ✓ | ✓ | ✗ |
| 生成报告、单条解读、触发采集 | ✓ | ✓ | ✗ |
| 审核、发布报告（`/reviews`、`/reports/{id}/publish`） | ✓ | ✓ | ✗ |
| 管理订阅与自己的通知 | ✓（全部） | ✓（本人） | ✓（本人） |
| 触发订阅匹配/投递（`/subscriptions/run`） | ✓ | ✓ | ✗ |
| 管理信源（`PATCH /sources/{id}`） | ✓ | ✗ | ✗ |

依赖函数：`require_admin`、`require_editor`、`require_viewer`、`get_current_user`；未认证 401（`WWW-Authenticate: Bearer`），权限不足 403。订阅/通知非 admin 仅可操作本人数据；审核写 `reviews.reviewer_id`，用户触发任务写 `agent_runs.user_id`。

## 3. 账号初始化与密码策略

- 开发/验收默认账号：`admin / 123456`（admin）、`user001 / 123456`（viewer），仅开发环境由 `schema.sql` §12 / Alembic `0002` / `scripts/seed_users.py` 幂等写入。
- 生产（`APP_ENV=production`）：迁移与 seed 不写弱密码；`seed_users.py --random` 生成随机强密码（只打印一次）或显式提供强密码；`create_user.py --update-existing` 可重置。
- 密码策略（`services/users.py`）：长度 ≥ `PASSWORD_MIN_LENGTH=10`，拒绝弱密码/纯数字/过短；`--allow-weak` 仅开发显式使用。

## 4. 生产安全配置校验

`app/core/security_checks.py` 在 `APP_ENV=production` 启动时校验，error 级直接拒绝启动：

| 代码 | 级别 | 条件 |
|---|---|---|
| `SEC-JWT` | error | JWT_SECRET 为默认/占位或长度 < 32 |
| `SEC-CORS` | error | CORS_ORIGINS 含 `*` |
| `SEC-DB` | error | DATABASE_URL 不含密码 |
| `SEC-WEBHOOK` | error | 配置了 WEBHOOK_URL 但无 WEBHOOK_SIGNING_SECRET |
| `SEC-S3` | warning | S3_SECRET_KEY 为空或默认值 |
| `SEC-BOOTSTRAP` | error | BOOTSTRAP_*_PASSWORD 不符合密码策略 |

离线自检：`python scripts/security_check.py --database-url ...`（可检查默认账号是否仍使用开发弱密码，error 返回退出码 1）。

## 5. 密钥与数据边界

- 所有密钥通过环境变量注入；`.env`、`.env.production` 不入库；模板见 `.env.example`、`.env.production.example`。
- 日志/Langfuse 不记录 API Key、Cookie、鉴权头与完整响应头；只记录 `user_id`。
- Webhook 出站带 `X-AI-Radar-Signature: sha256=<hmac>`。

## 6. 测试

- `tests/unit/test_auth.py`（认证/刷新/角色矩阵，51 例）、`test_password_policy.py`、`test_security_checks.py`。
- `tests/unit/test_health_api.py`。
