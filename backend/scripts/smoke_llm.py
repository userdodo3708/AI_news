"""LLM / Embedding 连通性冒烟测试（DEVELOPMENT_PLAN §15 阶段 0）。

对配置在 .env 中的三档模型（LLM_SMALL / LLM_MEDIUM / LLM_STRONG）与 Embedding 服务做最小请求：
- LLM：发送一条极短对话请求，检查 HTTP 200 且能解析出文本
- Embedding：对 "ping" 生成向量，检查维度 == EMBEDDING_DIM（默认 1024）且数值有效

用法（在 backend 目录）：
    python scripts/smoke_llm.py
    python scripts/smoke_llm.py --tier strong          # 只测强模型
    python scripts/smoke_llm.py --skip-embedding
    python scripts/smoke_llm.py --json

退出码：0 = 所有已配置项均通过（未配置项记为 skipped）；1 = 存在失败项。
注意：不会打印任何 API Key。
"""

from __future__ import annotations

import argparse
import json
import math
import sys
import time
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

import httpx  # noqa: E402

from app.core.config import LLMConfig, Settings  # noqa: E402
from app.core.embeddings import LOCAL_PROVIDERS, EmbeddingClient  # noqa: E402
from app.core.http import make_http_client  # noqa: E402

ANTHROPIC_VERSION = "2023-06-01"
PING_PROMPT = "ping. reply with the single word pong."
DEFAULT_OPENAI_COMPAT_BASES = {
    "openai": "https://api.openai.com/v1",
    "deepseek": "https://api.deepseek.com/v1",
    "ollama": "http://localhost:11434/v1",
}


def _llm_request(cfg: LLMConfig) -> tuple[str, dict[str, str], dict]:
    provider = cfg.provider.strip().lower()
    if provider == "anthropic":
        base = (cfg.base_url or "https://api.anthropic.com").rstrip("/")
        headers = {"x-api-key": cfg.api_key or "", "anthropic-version": ANTHROPIC_VERSION}
        body = {
            "model": cfg.model,
            "max_tokens": 64,
            "messages": [{"role": "user", "content": PING_PROMPT}],
        }
        return f"{base}/v1/messages", headers, body
    # 其余按 OpenAI 兼容 Chat Completions 协议（openai / deepseek / ollama / openai_compatible 等）
    base = cfg.base_url or DEFAULT_OPENAI_COMPAT_BASES.get(provider, "https://api.openai.com/v1")
    headers = {}
    if cfg.api_key:
        headers["Authorization"] = f"Bearer {cfg.api_key}"
    body = {
        "model": cfg.model,
        "messages": [{"role": "user", "content": PING_PROMPT}],
        "max_tokens": 64,
        "temperature": 0,
    }
    return f"{base.rstrip('/')}/chat/completions", headers, body


def _extract_llm_text(provider: str, data: dict) -> str:
    if provider.strip().lower() == "anthropic":
        parts = [b.get("text", "") for b in data.get("content", []) if isinstance(b, dict)]
        return "".join(parts).strip()
    choices = data.get("choices") or []
    if not choices:
        return ""
    message = choices[0].get("message") or {}
    return str(message.get("content") or "").strip()


def check_llm_tier(client: httpx.Client, tier: str, cfg: LLMConfig) -> dict:
    result: dict = {"tier": tier, "provider": cfg.provider, "model": cfg.model, "status": "skipped", "detail": ""}
    if not cfg.configured:
        result["detail"] = "未配置（provider/model 为空）"
        return result
    url, headers, body = _llm_request(cfg)
    started = time.perf_counter()
    try:
        resp = client.post(url, headers=headers, json=body)
        result["latency_ms"] = int((time.perf_counter() - started) * 1000)
        result["http_status"] = resp.status_code
        if resp.status_code != 200:
            body_preview = resp.text[:200].replace(cfg.api_key or "\0", "***")
            result.update({"status": "fail", "detail": f"HTTP {resp.status_code}: {body_preview}"})
            return result
        data = resp.json()
        text = _extract_llm_text(cfg.provider, data)
        if not text:
            result.update({"status": "fail", "detail": "响应中未解析到文本"})
            return result
        result.update({"status": "ok", "detail": f"reply={text[:60]!r}", "usage": data.get("usage")})
    except Exception as exc:  # noqa: BLE001
        result.update({"status": "fail", "detail": f"{type(exc).__name__}: {exc}"})
    return result


def _embedding_request(settings: Settings, text: str) -> tuple[str, dict[str, str], dict]:
    provider = settings.embedding_provider.strip().lower()
    base = (settings.embedding_base_url or "").rstrip("/")
    headers = {}
    if settings.embedding_api_key:
        headers["Authorization"] = f"Bearer {settings.embedding_api_key}"
    if provider == "tei":  # Hugging Face Text Embeddings Inference：POST {base}/embed
        return f"{base}/embed", headers, {"inputs": [text]}
    # OpenAI 兼容：POST {base}/embeddings
    return f"{base}/embeddings", headers, {"model": settings.embedding_model, "input": text}


def _extract_embedding(provider: str, data: object) -> list[float]:
    if provider.strip().lower() == "tei":
        vec = data[0] if isinstance(data, list) and data and isinstance(data[0], list) else data
        return [float(x) for x in vec] if isinstance(vec, list) else []
    if isinstance(data, dict):
        items = data.get("data") or []
        if items and isinstance(items[0], dict):
            return [float(x) for x in items[0].get("embedding", [])]
    return []


def check_embedding(client: httpx.Client, settings: Settings, text: str = "ping") -> dict:
    result: dict = {
        "provider": settings.embedding_provider,
        "model": settings.embedding_model,
        "dim_expected": settings.embedding_dim,
        "status": "skipped",
        "detail": "",
    }
    started = time.perf_counter()
    try:
        if settings.embedding_provider.strip().lower() in LOCAL_PROVIDERS:
            vec = EmbeddingClient(settings).embed_query(text)
            result["latency_ms"] = int((time.perf_counter() - started) * 1000)
        else:
            if not settings.embedding_base_url:
                result["detail"] = "未配置 EMBEDDING_BASE_URL"
                return result
            url, headers, body = _embedding_request(settings, text)
            resp = client.post(url, headers=headers, json=body)
            result["latency_ms"] = int((time.perf_counter() - started) * 1000)
            result["http_status"] = resp.status_code
            if resp.status_code != 200:
                preview = resp.text[:200].replace(settings.embedding_api_key or "\0", "***")
                result.update({"status": "fail", "detail": f"HTTP {resp.status_code}: {preview}"})
                return result
            vec = _extract_embedding(settings.embedding_provider, resp.json())
        result["dim_actual"] = len(vec)
        if not vec:
            result.update({"status": "fail", "detail": "未解析到向量"})
            return result
        if len(vec) != settings.embedding_dim:
            result.update(
                {"status": "fail", "detail": f"向量维度不符：期望 {settings.embedding_dim}，实际 {len(vec)}"}
            )
            return result
        if not all(math.isfinite(x) for x in vec) or all(x == 0 for x in vec):
            result.update({"status": "fail", "detail": "向量包含非法值或全为 0"})
            return result
        result.update({"status": "ok", "detail": f"dim={len(vec)}"})
    except Exception as exc:  # noqa: BLE001
        result.update({"status": "fail", "detail": f"{type(exc).__name__}: {exc}"})
    return result


def main() -> int:
    parser = argparse.ArgumentParser(description="LLM / Embedding connectivity smoke test")
    parser.add_argument("--tier", default="small,medium,strong", help="逗号分隔：small,medium,strong")
    parser.add_argument("--skip-llm", action="store_true", help="只测 Embedding，不测 LLM")
    parser.add_argument("--skip-embedding", action="store_true")
    parser.add_argument("--timeout", type=float, default=30.0)
    parser.add_argument("--json", action="store_true", help="以 JSON 输出结果")
    args = parser.parse_args()

    settings = Settings()
    tiers = [t.strip().lower() for t in args.tier.split(",") if t.strip()]
    invalid = [t for t in tiers if t not in ("small", "medium", "strong")]
    if invalid:
        print(f"ERROR: 未知档位 {invalid}，可选 small/medium/strong", file=sys.stderr)
        return 2

    results: list[dict] = []
    with httpx.Client(timeout=args.timeout) as client:
        for tier in ([] if args.skip_llm else tiers):
            results.append(check_llm_tier(client, tier, settings.llm(tier)))  # type: ignore[arg-type]
    if not args.skip_embedding:
        # 本地 Embedding（localhost / host.docker.internal）绕过系统代理，避免 502
        with make_http_client(settings.embedding_base_url, timeout=args.timeout) as embed_client:
            results.append(check_embedding(embed_client, settings))

    if args.json:
        print(json.dumps(results, ensure_ascii=False, indent=2))
    else:
        for r in results:
            label = r.get("tier") or "embedding"
            model = r.get("model") or "-"
            ms = f"{r['latency_ms']}ms" if "latency_ms" in r else "-"
            print(f"[{r['status'].upper():<7}] {label:<9} model={model:<24} {ms:<8} {r['detail']}")
        summary = {s: sum(1 for r in results if r["status"] == s) for s in ("ok", "fail", "skipped")}
        print(f"\n汇总: {summary}")
        if summary["skipped"]:
            print(
                "提示：skipped 项请在 .env 中配置对应 LLM_<TIER>_PROVIDER/MODEL/API_KEY"
                " 与 EMBEDDING_BASE_URL 后重跑。"
            )
    return 1 if any(r["status"] == "fail" for r in results) else 0


if __name__ == "__main__":
    raise SystemExit(main())
