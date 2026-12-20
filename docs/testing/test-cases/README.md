# 测试用例索引

> 测试代码位于 `backend/tests/`（对应结构规范中的 `tests/`）。本目录记录各类用例的覆盖范围与验收样本说明；具体断言以代码为准。

| 文档 | 内容 |
|---|---|
| [unit.md](unit.md) | 单元测试文件与覆盖主题（35 个文件、322 例） |
| [integration.md](integration.md) | DB 集成测试（10 个文件，28 例） |
| [source-fixtures.md](source-fixtures.md) | 18 个信源验收样本与解析校准点 |
| [eval.md](eval.md) | 评估集任务、指标、运行与标注流程 |

## 运行入口

```bash
cd backend
.venv/Scripts/python.exe -m pytest -q -m "not db"          # 单元
RUN_DB_TESTS=1 DATABASE_URL="postgresql+psycopg://airadar@localhost:5432/airadar" \
  .venv/Scripts/python.exe -m pytest -q                      # 含 DB 集成
```

## 用例维护规则

- 新增测试文件：按 `test_<topic>.py` 命名，放入 `unit/` 或 `integration/`。
- 修复缺陷：先加失败用例，再修复；用例中注释对应需求 ID 或缺陷/技术债编号。
- 测试不访问真实网络/LLM；使用 `tests/fakes.py` 与 fixtures。
- 每信源至少一份 fixture（见 `source-fixtures.md`），站点改版时同步更新样本。
