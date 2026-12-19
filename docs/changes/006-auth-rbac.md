# 006 认证与 RBAC（NFR-SEC-01 / FR-API-08）

- 关联：`/changes/completed/005-auth-rbac/`；需求 NFR-SEC-01、FR-API-08；ADR-009
- 时间：2026-12-17

## 背景与目标

补齐认证、用户与角色权限，保护写接口/审核/发布/订阅通知；不开放自助注册；前端适配登录与 token 自动刷新。

## 技术方案

1. **核心安全** `app/core/security.py`：Argon2id 哈希/校验；JWT access/refresh 签发与校验（签名、过期、类型、jti）；`get_current_user`、`require_admin/editor/viewer`；登录标识规范化（省略域名补全）。
2. **接口** `app/api/v1/auth.py`：`POST /auth/login`、`POST /auth/refresh`、`GET /me`。
3. **用户服务/脚本** `services/users.py`、`scripts/create_user.py`、`scripts/seed_users.py`；默认账号仅开发环境写入。
4. **接口保护**：`POST /runs`、`cancel/resume`、`POST /reports`、`publish`、`interpret`、`sources/{id}/crawl`、`/reviews*`、`POST /qa`、`/subscriptions*`（归属校验）、`PATCH /sources/{id}`（admin）。
5. **前端**：`/login`、`lib/auth.ts` 存储与清理、`apiFetch` Bearer + 401 刷新重试（并发共享）、`AppShell` 显示用户与退出。
6. **数据**：`schema.sql` §12 + Alembic `0002_seed_default_users`；`users.password_hash`、`is_active`（S9）。

## 影响分析

- 所有写接口从匿名变为需要 token；前端必须登录后操作。
- 订阅/通知查询与非 admin 写操作加归属校验；审核记录 `reviewer_id`；任务记录 `user_id`。
- 默认账号 `admin/123456`、`user001/123456` 仅开发；生产由 ADR-012 治理。

## 验证证据

- `tests/unit/test_auth.py` 51 例（哈希/JWT/登录/刷新/me/停用/角色依赖/受保护接口 401·403 矩阵/用户 upsert）。
- 全量 248 passed（当时）；前端 16 路由构建通过；live smoke 登录/刷新/403/归属隔离通过。

## 遗留

- 读接口保持公开，如对外部署需另行评估；无用户管理 API（脚本方式）。
