"""Langfuse 轨迹埋点（DEVELOPMENT_PLAN §6.9；docs/langfuse-trace-points.md T-01~T-24）。

设计要点：
- 未配置 LANGFUSE_PUBLIC_KEY / LANGFUSE_SECRET_KEY、未安装 langfuse SDK、或初始化失败时，自动降级为 no-op，
  不影响任何业务路径（埋点绝不让主流程失败）
- trace_id 由 seed 确定性生成：`Langfuse.create_trace_id(seed=f"ai-radar:run:{run_id}")`，
  写入 `agent_runs.langfuse_trace_id`，同一次运行的多次恢复（resume）共享同一 trace
- 上下文（contextvar）携带当前 trace_id / agent / stage / prompt_version，LLMClient 据此为每次 LLM 请求
  自动创建 generation（T-04）；Analyst 等需要补充阶段字段的场景用 `suppress_auto_generation()` 接管，
  由调用方显式创建 T-08 / T-09 / T-11 generation
- 输入输出统一截断与脱敏（不记录 API Key/Cookie；正文只保留必要片段）
"""

from __future__ import annotations

import contextvars
import hashlib
import json
import logging
import threading
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass, field, replace
from typing import Any

from app.core.config import Settings, get_settings

logger = logging.getLogger(__name__)

MAX_FIELD_CHARS = 4000
MAX_GOAL_CHARS = 300
SENSITIVE_SUBSTRINGS = ("api_key", "apikey", "secret", "password", "authorization", "cookie", "private_key")
SENSITIVE_EXACT = {"token", "access_token", "refresh_token", "github_token", "bearer", "x-api-key"}


def _is_sensitive_key(key: Any) -> bool:
    """判断字段名是否为凭据（注意保留 tokens_used / token_budget / tokens_in 等用量字段）。"""
    k = str(key).lower()
    if k in SENSITIVE_EXACT or k.endswith("_token"):
        return True
    return any(s in k for s in SENSITIVE_SUBSTRINGS)


def truncate_value(value: Any, limit: int = MAX_FIELD_CHARS) -> Any:
    """截断输入输出，避免超大 prompt/正文进入轨迹。"""
    if value is None:
        return None
    if isinstance(value, str):
        return value if len(value) <= limit else value[:limit] + "…[truncated]"
    if isinstance(value, (int, float, bool)):
        return value
    try:
        text = json.dumps(value, ensure_ascii=False, default=str)
    except (TypeError, ValueError):
        return str(value)[:limit]
    if len(text) <= limit:
        return json.loads(text)
    return text[:limit] + "…[truncated]"


def clean_metadata(metadata: dict[str, Any] | None, limit: int = MAX_FIELD_CHARS) -> dict[str, Any]:
    if not metadata:
        return {}
    out: dict[str, Any] = {}
    for key, value in metadata.items():
        if _is_sensitive_key(key):
            out[str(key)] = "***"
            continue
        out[str(key)] = truncate_value(value, limit)
    return out


def summarize_messages(messages: list[dict[str, Any]], *, preview_chars: int = 300) -> list[dict[str, Any]]:
    """把对话消息压缩为可安全上报的摘要（角色 + 长度 + 预览 + 工具调用名）。"""
    summary: list[dict[str, Any]] = []
    for m in messages or []:
        content = m.get("content")
        text = content if isinstance(content, str) else json.dumps(content, ensure_ascii=False, default=str)
        item: dict[str, Any] = {
            "role": m.get("role"),
            "chars": len(text or ""),
            "preview": (text or "")[:preview_chars],
        }
        if m.get("tool_calls"):
            item["tool_calls"] = [tc.get("name") for tc in m["tool_calls"]]
        summary.append(item)
    return summary


# ------------------------------------------------------------------ 上下文
@dataclass
class TraceScope:
    trace_id: str
    run_id: int | None = None
    agent: str | None = None
    stage: str | None = None
    prompt_version: str | None = None
    metadata: dict[str, Any] = field(default_factory=dict)
    suppress_llm_generation: bool = False


_scope_var: contextvars.ContextVar[TraceScope | None] = contextvars.ContextVar("langfuse_trace_scope", default=None)


def current_scope() -> TraceScope | None:
    return _scope_var.get()


@contextmanager
def trace_scope(
    trace_id: str | None,
    *,
    run_id: int | None = None,
    agent: str | None = None,
    stage: str | None = None,
    prompt_version: str | None = None,
    metadata: dict[str, Any] | None = None,
) -> Iterator[TraceScope | None]:
    """设置当前上下文的轨迹作用域（可嵌套，未指定字段继承父作用域）。"""
    parent = _scope_var.get()
    resolved_trace = trace_id or (parent.trace_id if parent else None)
    if not resolved_trace:
        yield parent
        return
    scope = TraceScope(
        trace_id=resolved_trace,
        run_id=run_id if run_id is not None else (parent.run_id if parent else None),
        agent=agent or (parent.agent if parent else None),
        stage=stage,
        prompt_version=prompt_version or (parent.prompt_version if parent else None),
        metadata={**(parent.metadata if parent else {}), **(metadata or {})},
        suppress_llm_generation=parent.suppress_llm_generation if parent else False,
    )
    token = _scope_var.set(scope)
    try:
        yield scope
    finally:
        _scope_var.reset(token)


@contextmanager
def suppress_auto_generation() -> Iterator[TraceScope | None]:
    """在 with 块内禁止 LLMClient 自动创建 T-04 generation（由调用方显式埋点）。"""
    cur = _scope_var.get()
    if cur is None:
        yield None
        return
    token = _scope_var.set(replace(cur, suppress_llm_generation=True))
    try:
        yield cur
    finally:
        _scope_var.reset(token)


# ------------------------------------------------------------------ 句柄
class ObservationHandle:
    """对 Langfuse observation 的轻量包装；无客户端时所有方法为空操作。"""

    def __init__(self, obs: Any = None) -> None:
        self._obs = obs

    @property
    def id(self) -> str | None:
        if self._obs is None:
            return None
        try:
            return getattr(self._obs, "id", None)
        except Exception:  # noqa: BLE001
            return None

    def update(self, **kwargs: Any) -> ObservationHandle:
        if self._obs is not None:
            try:
                cleaned = dict(kwargs)
                for key in ("input", "output"):
                    if key in cleaned:
                        cleaned[key] = truncate_value(cleaned[key])
                if "metadata" in cleaned:
                    cleaned["metadata"] = clean_metadata(cleaned["metadata"])
                self._obs.update(**cleaned)
            except Exception as exc:  # noqa: BLE001
                logger.debug("Langfuse update 失败: %s", exc)
        return self

    def end(self) -> ObservationHandle:
        if self._obs is not None:
            try:
                self._obs.end()
            except Exception as exc:  # noqa: BLE001
                logger.debug("Langfuse end 失败: %s", exc)
        return self


# ------------------------------------------------------------------ Tracer
class Tracer:
    def __init__(self, client: Any = None, *, enabled: bool | None = None) -> None:
        self._client = client
        self._enabled = bool(client is not None) if enabled is None else bool(enabled)

    @property
    def enabled(self) -> bool:
        return bool(self._enabled and self._client is not None)

    def trace_id(self, seed: str) -> str:
        if self.enabled:
            try:
                return str(self._client.create_trace_id(seed=seed))
            except Exception as exc:  # noqa: BLE001
                logger.debug("create_trace_id 失败: %s", exc)
        return hashlib.sha256(seed.encode("utf-8")).hexdigest()[:32]

    def _start(
        self,
        *,
        trace_id: str | None,
        name: str,
        as_type: str,
        input: Any = None,
        output: Any = None,
        metadata: dict[str, Any] | None = None,
        model: str | None = None,
        usage_details: dict[str, int] | None = None,
        version: str | None = None,
        level: str | None = None,
        status_message: str | None = None,
    ) -> ObservationHandle:
        if not self.enabled or not trace_id:
            return ObservationHandle(None)
        try:
            kwargs: dict[str, Any] = {
                "trace_context": {"trace_id": trace_id},
                "name": name,
                "as_type": as_type,
                "input": truncate_value(input),
                "output": truncate_value(output),
                "metadata": clean_metadata(metadata),
            }
            if model:
                kwargs["model"] = model
            if usage_details:
                kwargs["usage_details"] = usage_details
            if version:
                kwargs["version"] = version
            if level:
                kwargs["level"] = level
            if status_message:
                kwargs["status_message"] = status_message[:500]
            obs = self._client.start_observation(**kwargs)
            return ObservationHandle(obs)
        except Exception as exc:  # noqa: BLE001
            logger.debug("Langfuse start_observation 失败（%s）: %s", name, exc)
            return ObservationHandle(None)

    def span(
        self, trace_id: str | None, name: str, *, input: Any = None, output: Any = None,
        metadata: dict[str, Any] | None = None, as_type: str = "span", level: str | None = None,
        status_message: str | None = None,
    ) -> ObservationHandle:
        return self._start(
            trace_id=trace_id, name=name, as_type=as_type, input=input, output=output, metadata=metadata,
            level=level, status_message=status_message,
        )

    def generation(
        self,
        trace_id: str | None,
        name: str,
        *,
        model: str | None = None,
        input: Any = None,
        output: Any = None,
        metadata: dict[str, Any] | None = None,
        usage_details: dict[str, int] | None = None,
        version: str | None = None,
        level: str | None = None,
        status_message: str | None = None,
    ) -> ObservationHandle:
        return self._start(
            trace_id=trace_id,
            name=name,
            as_type="generation",
            input=input,
            output=output,
            metadata=metadata,
            model=model,
            usage_details=usage_details,
            version=version,
            level=level,
            status_message=status_message,
        )

    def event(
        self, trace_id: str | None, name: str, *, metadata: dict[str, Any] | None = None, output: Any = None,
        level: str | None = None,
    ) -> ObservationHandle:
        if not self.enabled or not trace_id:
            return ObservationHandle(None)
        try:
            kwargs: dict[str, Any] = {
                "trace_context": {"trace_id": trace_id},
                "name": name,
                "output": truncate_value(output),
                "metadata": clean_metadata(metadata),
            }
            if level:
                kwargs["level"] = level
            obs = self._client.create_event(**kwargs)
            return ObservationHandle(obs)
        except Exception as exc:  # noqa: BLE001
            logger.debug("Langfuse create_event 失败（%s）: %s", name, exc)
            return ObservationHandle(None)

    def score(
        self,
        trace_id: str | None,
        name: str,
        value: float | str,
        *,
        observation_id: str | None = None,
        data_type: str | None = None,
        comment: str | None = None,
        metadata: dict[str, Any] | None = None,
    ) -> None:
        if not self.enabled or not trace_id:
            return
        try:
            kwargs: dict[str, Any] = {
                "trace_id": trace_id,
                "name": name,
                "value": value,
                "comment": comment,
                "metadata": clean_metadata(metadata),
            }
            if observation_id:
                kwargs["observation_id"] = observation_id
            if data_type:
                kwargs["data_type"] = data_type
            self._client.create_score(**kwargs)
        except Exception as exc:  # noqa: BLE001
            logger.debug("Langfuse create_score 失败（%s）: %s", name, exc)

    def flush(self) -> None:
        if self.enabled:
            try:
                self._client.flush()
            except Exception as exc:  # noqa: BLE001
                logger.debug("Langfuse flush 失败: %s", exc)


# ------------------------------------------------------------------ 单例
_tracer: Tracer | None = None
_tracer_lock = threading.Lock()


def _build_tracer(settings: Settings) -> Tracer:
    if not (settings.langfuse_public_key and settings.langfuse_secret_key):
        return Tracer(client=None, enabled=False)
    try:
        from langfuse import Langfuse

        client = Langfuse(
            public_key=settings.langfuse_public_key,
            secret_key=settings.langfuse_secret_key,
            host=settings.langfuse_host or "https://cloud.langfuse.com",
            environment=settings.app_env,
            release="ai-radar-0.1.0",
        )
        return Tracer(client=client, enabled=True)
    except Exception as exc:  # noqa: BLE001
        logger.warning("Langfuse 初始化失败，轨迹埋点降级为 no-op: %s", exc)
        return Tracer(client=None, enabled=False)


def get_tracer(settings: Settings | None = None) -> Tracer:
    global _tracer
    if _tracer is not None:
        return _tracer
    with _tracer_lock:
        if _tracer is None:
            _tracer = _build_tracer(settings or get_settings())
    return _tracer


def configure_tracer(tracer: Tracer | None) -> None:
    """测试用：注入/重置全局 tracer。"""
    global _tracer
    with _tracer_lock:
        _tracer = tracer


def trace_id_for_run(run_id: int, settings: Settings | None = None) -> str:
    return get_tracer(settings).trace_id(f"ai-radar:run:{run_id}")


def flush_traces(settings: Settings | None = None) -> None:
    get_tracer(settings).flush()
