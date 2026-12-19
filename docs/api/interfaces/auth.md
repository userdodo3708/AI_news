# API：认证与当前用户

| 方法 | 路径 | 权限 | 说明 |
|---|---|---|---|
| POST | `/api/v1/auth/login` | 公开 | 邮箱/账户名 + 密码登录 |
| POST | `/api/v1/auth/refresh` | 公开（需 refresh token） | 轮换 access/refresh token |
| GET | `/api/v1/me` | viewer+ | 当前用户信息与角色 |

## POST /api/v1/auth/login

请求（`email` 也可用 `username` / `identifier`）：

```json
{"email": "admin", "password": "123456"}
```

`email` 省略域名时自动补全 `@AUTH_EMAIL_DOMAIN`（默认 `ai-radar.local`）。

响应：

```json
{
  "access_token": "...",
  "refresh_token": "...",
  "token_type": "bearer",
  "expires_in": 1800,
  "refresh_expires_in": 604800,
  "user": {"id": 1, "username": "admin", "email": "admin@ai-radar.local", "display_name": "管理员", "role": "admin", "is_active": true}
}
```

错误：凭据错误 401；账号停用 403。

## POST /api/v1/auth/refresh

请求 body `{"refresh_token": "..."}`，或在 `Authorization: Bearer <refresh_token>` 传入。成功返回与登录相同的 token 响应；refresh 轮换并重新校验用户 `is_active`。无效/过期 401。

## GET /api/v1/me

需要 access token。返回当前用户（同 `user` 结构）。

## 账号管理（脚本，非 API）

```bash
python scripts/create_user.py --email admin --password '<强密码>' --role admin --update-existing
python scripts/seed_users.py --random          # 生产：随机强密码，仅打印一次
```

详见 [security-auth.md](../../architecture/module-design/security-auth.md)。
