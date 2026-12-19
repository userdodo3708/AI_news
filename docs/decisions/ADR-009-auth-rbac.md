# ADR-009：内置 JWT + Argon2id + admin/editor/viewer RBAC

- 状态：Accepted
- 日期：2026-12-17
- 关联：NFR-SEC-01、FR-API-08、Q6、TD-08（已关闭）

## 背景

早期系统仅有最小 `users` 表且写接口无认证保护，不满足上线前安全要求。Q6 确认采用内置邮箱密码 + JWT、不开放自助注册，按 admin/editor/viewer 矩阵控制权限。

## 决策

1. **认证**：邮箱/账户名 + 密码登录；密码 Argon2id 哈希；JWT access（30 分钟）+ refresh（7 天，刷新轮换并校验 `is_active`）；claims `sub/email/role/type/jti/iat/exp`。
2. **账号管理**：不开放注册；`scripts/create_user.py`、`seed_users.py` 创建/重置；登录名省略域名自动补全 `@AUTH_EMAIL_DOMAIN`（默认 `ai-radar.local`）。
3. **RBAC**：
   - viewer：查看、检索、`/qa`、管理本人订阅/通知；
   - editor：额外创建/取消/恢复任务、报告与解读生成、触发采集、审核与发布、触发订阅匹配；
   - admin：额外管理信源（`PATCH /sources/{id}`），可管理全部订阅/通知。
4. **归属与审计**：订阅/通知按用户隔离；审核写 `reviews.reviewer_id`；用户触发任务写 `agent_runs.user_id`；未认证 401（`WWW-Authenticate: Bearer`），角色不足 403。
5. **前端**：`/login` 保存 token；`apiFetch` 自动 Bearer + 401 时用 refresh 重试一次（并发共享刷新）。

## 影响

- 读接口当前保持公开（内部知识库定位）；如对外部署需评估是否对读接口也加 viewer 鉴权。
- 默认开发账号密码弱，生产必须用随机/强密码初始化（见 ADR-012）。

## 验证

`tests/unit/test_auth.py`（51 例）覆盖哈希/JWT/登录/刷新/me/停用/角色依赖/受保护接口 401·403 矩阵；`tests/integration` 与实库 live smoke 验证。
