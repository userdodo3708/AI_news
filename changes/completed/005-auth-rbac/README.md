# 005 认证与 RBAC（auth-rbac）

- 状态：✅ 已完成
- 日期：2026-12-17
- 关联：`docs/changes/006-auth-rbac.md`、`docs/decisions/ADR-009-auth-rbac.md`、NFR-SEC-01、FR-API-08、TD-08

## Proposal

补齐上线前认证/RBAC：内置邮箱密码 + JWT、不开放注册、admin/editor/viewer 权限矩阵，保护写接口/审核/发布/订阅通知，前端登录与 token 自动刷新。

## Design

- `app/core/security.py`：Argon2id、JWT access/refresh、角色依赖。
- `app/api/v1/auth.py`：`/auth/login`、`/auth/refresh`、`/me`。
- `services/users.py` + `scripts/create_user.py` / `seed_users.py`；默认账号仅开发写入。
- 保护矩阵与数据归属：写接口 editor+，信源管理 admin，订阅/通知按用户隔离。
- 前端 `/login`、`lib/auth.ts`、`apiFetch` 刷新重试、`AppShell` 用户信息。
- `schema.sql` §12 + Alembic `0002_seed_default_users`。

## Tasks

| 任务 | 状态 |
|---|---|
| 安全核心与认证接口 | ✅ |
| 路由 RBAC 保护与归属校验 | ✅ |
| 账号脚本与迁移 | ✅ |
| 前端登录与自动刷新 | ✅ |
| 测试与实库冒烟 | ✅ |

## Test Plan / 结果

- `tests/unit/test_auth.py` 51 例；全量 248 passed（234 单元 + 14 DB，当时）。
- 实库迁移 `0002` 已应用；live smoke：登录/刷新/401/403/订阅归属均通过。
- 前端 16 路由构建通过。

## 遗留

- 默认密码治理（生产随机/强密码）由 006 完成；读接口仍公开。
