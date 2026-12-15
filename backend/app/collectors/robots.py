"""robots.txt 解析与按域名缓存（支持 * 与 $ 通配符；最长匹配优先，同长 Allow 优先）。

标准库 urllib.robotparser 不支持通配符，会把 `Allow: /*.json$` 误判为不匹配，
因此在此实现最小可用的匹配器；健康检查脚本与 Collector 共用本模块。
"""

from __future__ import annotations

import re
from urllib.parse import urlsplit

import httpx


def origin_of(url: str) -> str:
    parts = urlsplit(url)
    return f"{parts.scheme}://{parts.netloc}"


class RobotsRules:
    def __init__(self, text: str, user_agent: str) -> None:
        self._rules: list[tuple[bool, re.Pattern[str]]] = []
        groups: list[tuple[list[str], list[tuple[bool, str]]]] = []
        agents: list[str] = []
        rules: list[tuple[bool, str]] = []
        last_was_agent = False
        for raw in text.splitlines():
            line = raw.split("#", 1)[0].strip()
            if not line or ":" not in line:
                continue
            field, value = line.split(":", 1)
            field = field.strip().lower()
            value = value.strip()
            if field == "user-agent":
                if not last_was_agent and rules:
                    groups.append((agents, rules))
                    agents, rules = [], []
                agents.append(value.lower())
                last_was_agent = True
            elif field in ("allow", "disallow") and agents:
                rules.append((field == "allow", value))
                last_was_agent = False
        if agents:
            groups.append((agents, rules))

        ua = user_agent.lower()
        selected: list[tuple[bool, str]] = []
        for group_agents, group_rules in groups:
            if any(a != "*" and a and a in ua for a in group_agents):
                selected.extend(group_rules)
        if not selected:
            for group_agents, group_rules in groups:
                if "*" in group_agents:
                    selected.extend(group_rules)

        for allow, pattern in selected:
            if not pattern:
                continue  # 空 Disallow 表示不限制；空 Allow 忽略
            anchored = pattern.endswith("$")
            body = pattern[:-1] if anchored else pattern
            regex = "^" + re.escape(body).replace(r"\*", ".*") + ("$" if anchored else ".*")
            self._rules.append((allow, re.compile(regex)))

    def allowed(self, url: str) -> bool:
        parts = urlsplit(url)
        path = parts.path or "/"
        if parts.query:
            path = f"{path}?{parts.query}"
        best_len = -1
        best_allow = True
        for allow, rx in self._rules:
            if rx.match(path) and (len(rx.pattern) > best_len or (len(rx.pattern) == best_len and allow)):
                best_len = len(rx.pattern)
                best_allow = allow
        return best_allow


class RobotsChecker:
    """按域名缓存 robots.txt（单次运行内每个域名只取一次）。"""

    def __init__(self, client: httpx.Client, user_agent: str) -> None:
        self._client = client
        self._ua = user_agent
        self._cache: dict[str, tuple[str, RobotsRules | None]] = {}

    def check(self, url: str) -> tuple[bool, str]:
        origin = origin_of(url)
        if origin not in self._cache:
            robots_url = f"{origin}/robots.txt"
            rules: RobotsRules | None = None
            note = ""
            try:
                resp = self._client.get(robots_url)
                if resp.status_code == 200:
                    rules = RobotsRules(resp.text, self._ua)
                elif resp.status_code in (401, 403):
                    rules = RobotsRules("User-agent: *\nDisallow: /", self._ua)
                    note = f"robots.txt HTTP {resp.status_code}，保守视为禁止"
                else:
                    note = f"robots.txt HTTP {resp.status_code}，视为无限制"
            except httpx.HTTPError as exc:
                note = f"robots.txt 获取失败（{type(exc).__name__}），视为无限制"
            self._cache[origin] = (note, rules)
        note, rules = self._cache[origin]
        if rules is None:
            return True, note or "robots.txt 未提供规则"
        allowed = rules.allowed(url)
        return allowed, note or ("robots 允许" if allowed else "robots 禁止")
