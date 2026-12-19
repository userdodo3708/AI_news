# ADR-006：Embedding 采用本地 ONNX bge-m3（1024 维）与统一重建

- 状态：Accepted（2026-12-16 从 Ollama 切换为本地 ONNX）
- 日期：2026-12-14；修订 2026-12-16
- 关联：NFR-MODEL-01、Q3、TD-16（已关闭）、`app/core/embeddings.py`、`scripts/reindex_embeddings.py`

## 背景

Embedding 需支持中英文混合检索、稳定可用且不依赖外部服务；pgvector 向量列由 `schema.sql` 固定为 `vector(1024)`。本地 Ollama 服务在环境清理后不稳定，需要可离线复现的部署方式。

## 决策

1. 模型：**bge-m3**，1024 维；`EMBEDDING_DIM=1024` 强校验。
2. 默认 provider：`local_onnx` —— 加载本地模型目录（`EMBEDDING_MODEL_PATH`，当前 `D:/models/bge-m3`），onnxruntime CPU 推理 + `tokenizers`（CLS pooling + L2 归一化）；容器内经只读挂载 `/models/bge-m3`。
3. 兼容 provider：`tei`、`openai_compatible`、`ollama`，仅在 HTTP 模式需要 `EMBEDDING_BASE_URL` / `EMBEDDING_API_KEY`。
4. 所有向量列统一 `vector(1024)`：`events.centroid`、`article_chunks.embedding`、`entities.embedding`、`topics.embedding`、`knowledge_items.embedding`，其中 3 个 HNSW 索引（events/chunks/knowledge）。
5. 更换模型/路径必须执行 `backend/scripts/reindex_embeddings.py`（默认补缺失或 `embedding_model` 不一致的 chunk；`--all` 全量；`--dry-run`/`--limit`/`--batch-size`）；维度变化需同步修改所有 `vector(1024)` 与索引并跑评估回归。
6. `article_chunks` 记录 `embedding_model`，用于识别跨模型不一致向量。

## 影响

- 首次加载有冷启动（宿主机约 3.9s，容器约 18s）；镜像/磁盘需预留模型权重空间（约 2.26GB）。
- 中文关键词检索由应用层 jieba 写入 `article_chunks.tsv`，不依赖数据库分词扩展（Q3）。

## 验证

`scripts/smoke_llm.py --skip-llm`（dim=1024）、`scripts/reindex_embeddings.py --all`、`test_phase1_utils.py`/`test_phase1_db.py` 检索用例、评估 `qa` Recall@5=100%、中文查询命中英文论文（相似度约 0.58~0.60）。
