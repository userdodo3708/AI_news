# ADR-012：生产环境安全配置启动门与默认账号弱密码治理

- 状态：Accepted
- 日期：2026-12-17
- 关联：NFR-SEC-02、NFR-DEP-01、Q7/Q10/Q11、TD-D12、TD-D26

## 背景

本地开发默认使用 PostgreSQL trust 认证、占位 JWT 密钥与开发弱密码账号。直接用于生产会造成严重安全风险。需要「配置不当拒绝启动」的硬门与可离线检查脚本，并避免迁移/种子在生产写入固定弱密码。

## 决策

1. **生产启动门**（`app/core/security_checks.evaluate_settings`）：`APP_ENV=production` 时检查，存在 error 级问题 `create_app()` 抛 `RuntimeError` 拒绝启动：
   - `SEC-JWT`：默认/占位或长度 < 32；
   - `SEC-CORS`：包含 `*`；
   - `SEC-DB`：`DATABASE_URL` 不含密码；
   - `SEC-WEBHOOK`：配置 `WEBHOOK_URL` 但无 `WEBHOOK_SIGNING_SECRET`；
   - `SEC-BOOTSTRAP`：`BOOTSTRAP_*_PASSWORD` 不合密码策略；
   - `SEC-S3`：默认/空 `S3_SECRET_KEY`（warning）。
2. **生产数据库认证**：`deploy/docker-compose.prod.yml` 启用 `scram-sha-256`、要求 `POSTGRES_PASSWORD`、连接串带密码（TD-D12）。
3. **默认账号治理**：`schema.sql` 与 Alembic `0002` 在生产跳过弱密码种子；`seed_users.py --random` 生成随机强密码只打印一次；生产拒绝弱密码/纯数字/过短密码；`security_check.py` 可连库检查默认账号是否仍为开发密码。
4. **密钥管理**：全部环境变量注入；`.env.production` 权限 600 且不入库；`.env.production.example` 为模板。
5. **离线自检**：部署前 `APP_ENV=production python scripts/security_check.py --database-url ...`，发现 error 返回退出码 1。

## 影响

- 生产部署必须显式配置 JWT/CORS/DB 密码/Webhook 密钥/初始密码；缺失即失败（fail-fast）。
- 本地开发不受影响（非 production 不产生 error 项）。

## 验证

`tests/unit/test_security_checks.py`（7 例）、`test_password_policy.py`（7 例）；`docker compose ... config` 校验；实库 `security_check.py` 正确告警开发默认密码。
