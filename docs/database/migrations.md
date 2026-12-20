# 数据库迁移规范（Alembic）

## 1. 基线策略

- `schema.sql` 是表结构权威基线；`backend/alembic/versions/0001_baseline.py` 直接执行 `schema.sql`，保证基线逐字一致。
- 已有库通过 `scripts/init_db.py` 初始化的，执行 `alembic stamp head` 标记基线，不要重复 `upgrade`。
- 后续任何结构变更 **不得修改 0001_baseline.py**，必须新增 revision。
- `backend/alembic.ini` 保持纯 ASCII（Windows 下 configparser 以 GBK 读取中文会报错），说明写在 `env.py` 与版本文件中；`env.py` 优先读取 `DATABASE_URL`。

## 2. 迁移历史

| 版本 | 文件 | 说明 |
|---|---|---|
| `0001_baseline` | `backend/alembic/versions/0001_baseline.py` | 执行根目录 `schema.sql`：27 张表、pgvector/pg_trgm、索引、S1~S10 增补 |
| `0002_seed_default_users` | `0002_seed_default_users.py` | 非生产环境幂等写入开发默认账号（`admin@ai-radar.local` / `user001@ai-radar.local`，Argon2id 哈希）；`APP_ENV=production` 跳过 |
| `0003_eval_label_source` | `0003_eval_label_source.py` | `eval_cases` 增加 `label_source`（CHECK human/baseline/model）、`labeled_by`、`labeled_at` + 索引 `(task_type, label_source)` |
| `0004_reddit_comments` | `0004_reddit_comments.py` | `external_signals.signal_type` CHECK 增加 `reddit_comments`（TD-D22；downgrade 删除该类信号后恢复旧约束） |

## 3. 操作命令

```bash
cd backend
# 升级到最新
DATABASE_URL="postgresql+psycopg://airadar@localhost:5432/airadar" \
  python -m alembic -c alembic.ini upgrade head

# 查看当前版本
DATABASE_URL="postgresql+psycopg://airadar@localhost:5432/airadar" \
  python -m alembic -c alembic.ini current

# 直接执行 schema.sql 初始化（新库）
python scripts/init_db.py --database-url "postgresql://airadar@localhost:5432/airadar"
```

## 4. 新增迁移检查清单

1. 先更新 `schema.sql`（新库基线一致性）——或明确只在迁移中变更并说明原因；文档 [schema.md](schema.md) 同步。
2. 新增 `backend/alembic/versions/NNNN_<slug>.py`，写清 `revision`、`down_revision`、`upgrade()`、`downgrade()`；优先幂等 SQL（`IF NOT EXISTS`）。注意 `alembic_version.version_num` 为 `varchar(32)`，revision id 不超过 32 字符。
3. 同步 ORM 模型 `backend/app/db/models.py` 与 `app/db/base.py`；确认 `tests/unit/test_models_schema.py` 通过。
4. 涉及向量字段：所有 `vector(1024)` 字段与 HNSW 索引同步修改，并运行 `scripts/reindex_embeddings.py --all`。
5. 生产迁移前做备份；CI `backend-db` 用 `schema.sql` 初始化后跑集成测试，需确认迁移后的结构与 `schema.sql` 等价（新库 `upgrade head` 与 `schema.sql` 对比）。
6. 变更记录：`/changes/<NNN>/design.md` + `docs/changes/<NNN>-*.md`，涉及架构层面（如新增存储/改向量方案）补 ADR。
