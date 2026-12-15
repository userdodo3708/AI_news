"""Analyst 流水线工具测试：分块、证据校验、分词、Embedding 客户端（MockTransport）。"""

import json

import httpx
import pytest

from app.agents.analyst import AnalystAgent, ScreenResult
from app.core.config import Settings
from app.core.embeddings import EmbeddingClient, EmbeddingError
from app.core.http import is_local_endpoint
from app.pipeline.chunking import chunk_text
from app.pipeline.evidence import validate_key_points
from app.pipeline.tokenizer import tokenize_for_tsv
from app.runtime.context import AgentContext
from tests.fakes import FakeLLM, text_response


# ------------------------------------------------------------------ chunking
def test_chunk_text_short_and_empty():
    assert chunk_text("") == []
    assert chunk_text("   \n  ") == []
    assert chunk_text("short text", size=800) == ["short text"]


def test_chunk_text_splits_with_overlap_and_sentence_boundary():
    sentence = "这是一个用于测试分块的中文句子，包含足够多的字符来保证块大小。"
    text = sentence * 20  # 远大于块大小
    chunks = chunk_text(text, size=200, overlap=40)
    assert len(chunks) > 1
    assert all(len(c) <= 200 for c in chunks)
    assert all(c.endswith("。") or len(c) == 200 for c in chunks[:-1])
    # 相邻块存在重叠（下一块开头出现在上一块中）或正好在边界衔接
    rebuilt = chunks[0]
    for prev, nxt in zip(chunks, chunks[1:], strict=False):
        overlap_found = any(nxt[:k] in prev for k in range(min(len(nxt), 40), 8, -1))
        assert overlap_found or prev[-20:] in nxt
        rebuilt += nxt
    assert "测试分块" in rebuilt


# ------------------------------------------------------------------ evidence
def test_validate_key_points_keeps_only_verbatim_evidence():
    source = "OpenAI 发布了新模型 GPT-6。 该模型在推理基准上得分提升了 12%。\n价格将在下周公布。"
    points = [
        {"point": "发布新模型", "evidence": "OpenAI 发布了新模型 GPT-6。"},
        {"point": "基准提升", "evidence": "该模型在推理基准上得分提升了 12%。"},
        {"point": "编造的要点", "evidence": "原文中不存在的证据片段内容"},
        {"point": "证据太短", "evidence": "GPT-6"},
        {"point": "", "evidence": "OpenAI 发布了新模型"},
    ]
    valid, dropped = validate_key_points(points, source)
    assert [v["point"] for v in valid] == ["发布新模型", "基准提升"]
    assert len(dropped) == 3
    assert {d["reason"] for d in dropped} == {"证据片段未在原文中定位", "证据片段缺失或过短", "缺少要点文本"}


def test_validate_key_points_tolerates_whitespace_differences():
    valid, dropped = validate_key_points(
        [{"point": "p", "evidence": "line one   line two"}], "intro line one line two outro"
    )
    assert len(valid) == 1 and dropped == []


# ------------------------------------------------------------------ tokenizer
def test_tokenize_for_tsv_chinese_and_english():
    tokens = tokenize_for_tsv("OpenAI 发布了新模型，性能提升明显").split()
    assert "OpenAI" in tokens
    assert "模型" in tokens or "新" in tokens  # jieba 可切出「模型」等词
    assert tokenize_for_tsv("") == ""


# ------------------------------------------------------------------ embeddings
def _emb_settings(**kw) -> Settings:
    base = {
        "embedding_provider": "openai_compatible",
        "embedding_model": "bge-m3",
        "embedding_dim": 4,
        "embedding_base_url": "https://embed.example.com/v1",
    }
    base.update(kw)
    return Settings(_env_file=None, **base)


def test_embedding_openai_compatible_batch_sorted_by_index():
    seen: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        assert request.url.path == "/v1/embeddings"
        body = json.loads(request.content)
        assert body["model"] == "bge-m3" and body["input"] == ["a", "b"]
        return httpx.Response(
            200,
            json={"data": [{"index": 1, "embedding": [0, 1, 0, 0]}, {"index": 0, "embedding": [1, 0, 0, 0]}]},
        )

    client = EmbeddingClient(_emb_settings(), http_client=httpx.Client(transport=httpx.MockTransport(handler)))
    vectors = client.embed_texts(["a", "b"])
    assert vectors == [[1.0, 0.0, 0.0, 0.0], [0.0, 1.0, 0.0, 0.0]]
    assert len(seen) == 1


def test_embedding_tei_protocol_and_dimension_check():
    def ok_handler(request: httpx.Request) -> httpx.Response:
        assert request.url.path == "/embed"
        return httpx.Response(200, json=[[0.1, 0.2, 0.3, 0.4]])

    settings = _emb_settings(embedding_provider="tei", embedding_base_url="http://tei:8080")
    client = EmbeddingClient(settings, http_client=httpx.Client(transport=httpx.MockTransport(ok_handler)))
    assert client.embed_query("hi") == [0.1, 0.2, 0.3, 0.4]

    bad_handler = lambda r: httpx.Response(200, json=[[0.1, 0.2]])  # noqa: E731
    bad = EmbeddingClient(settings, http_client=httpx.Client(transport=httpx.MockTransport(bad_handler)))
    with pytest.raises(EmbeddingError, match="维度不符"):
        bad.embed_query("hi")


def test_embedding_batch_400_falls_back_to_sequential():
    calls = {"n": 0}

    def handler(request: httpx.Request) -> httpx.Response:
        calls["n"] += 1
        body = json.loads(request.content)
        if isinstance(body["input"], list) and len(body["input"]) > 1:
            return httpx.Response(400, text="batch not supported")
        text = body["input"][0] if isinstance(body["input"], list) else body["input"]
        return httpx.Response(200, json={"data": [{"index": 0, "embedding": [float(len(text))] * 4}]})

    client = EmbeddingClient(
        _emb_settings(), http_client=httpx.Client(transport=httpx.MockTransport(handler)), sleep=lambda _s: None
    )
    vectors = client.embed_texts(["a", "bb"])
    assert vectors == [[1.0] * 4, [2.0] * 4]
    assert calls["n"] == 3  # 1 次批量失败 + 2 次逐条


def test_embedding_missing_base_url_raises():
    client = EmbeddingClient(_emb_settings(embedding_base_url=""))
    with pytest.raises(EmbeddingError, match="EMBEDDING_BASE_URL"):
        client.embed_query("hi")


def test_local_endpoint_bypasses_system_proxy():
    # 本机代理会把 localhost 请求转发到代理并返回 502，本地地址必须绕过 trust_env
    assert is_local_endpoint("http://localhost:11434/v1")
    assert is_local_endpoint("http://127.0.0.1:9000")
    assert is_local_endpoint("http://host.docker.internal:11434/v1")
    assert not is_local_endpoint("https://api.deepseek.com")
    assert not is_local_endpoint("")
    client = EmbeddingClient(_emb_settings(embedding_base_url="http://localhost:11434/v1"))
    assert client._client_or_create().trust_env is False
    remote = EmbeddingClient(_emb_settings())
    assert remote._client_or_create().trust_env is True


def test_analyst_json_retry_escalates_output_budget():
    """首次输出被截断时，第二次重试应放宽 max_tokens 并附压缩提示（真实模型 extract 截断场景）。"""
    llm = FakeLLM(
        [
            text_response('{"is_ai_relevant": true, "quality_hint": 88, "reason": "被截断'),
            text_response('{"is_ai_relevant": true, "quality_hint": 88, "reason": "ok"}'),
        ]
    )
    agent = AnalystAgent(settings=Settings(_env_file=None), llm=llm)
    ctx = AgentContext(agent_name="analyst", goal="retry")
    parsed, _ = agent._llm_json(
        ctx, tier="small", stage="screen", system="s", user="u", schema_cls=ScreenResult,
        max_tokens=400, retry_hint="请压缩输出。",
    )
    assert isinstance(parsed, ScreenResult) and parsed.quality_hint == 88
    assert llm.calls[0]["max_tokens"] == 400
    assert llm.calls[1]["max_tokens"] == 1600  # max(1600, 400*2)
    assert "请压缩输出" in llm.calls[1]["messages"][-1]["content"]
