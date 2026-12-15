"""校验健康检查脚本中的 robots.txt 规则匹配（支持 * 与 $ 通配符）。"""

import sys
from pathlib import Path

SCRIPTS_DIR = Path(__file__).resolve().parents[2] / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

from source_healthcheck import _RobotsRules  # noqa: E402

HN_ROBOTS = """
User-agent: *
Allow: /*.json$
Allow: /*.json?*$
Disallow: /
"""


def test_hn_api_json_allowed_but_other_paths_disallowed():
    rules = _RobotsRules(HN_ROBOTS, "AIRadarBot/0.1 (+contact-pending)")
    assert rules.allowed("https://hacker-news.firebaseio.com/v0/topstories.json") is True
    assert rules.allowed("https://hacker-news.firebaseio.com/v0/item/1.json") is True
    assert rules.allowed("https://hacker-news.firebaseio.com/v0/item/1.json?print=pretty") is True
    assert rules.allowed("https://hacker-news.firebaseio.com/v0/") is False
    assert rules.allowed("https://hacker-news.firebaseio.com/v0/item/1") is False


def test_specific_user_agent_group_overrides_star_group():
    text = """
User-agent: *
Disallow: /

User-agent: AIRadarBot
Allow: /
"""
    assert _RobotsRules(text, "AIRadarBot/0.1").allowed("https://example.com/a") is True
    assert _RobotsRules(text, "OtherBot/1.0").allowed("https://example.com/a") is False


def test_empty_disallow_allows_everything():
    rules = _RobotsRules("User-agent: *\nDisallow:\n", "AIRadarBot/0.1")
    assert rules.allowed("https://example.com/anything") is True


def test_prefix_disallow_and_comments():
    text = """
# comment
User-agent: *
Disallow: /private/   # trailing comment
"""
    rules = _RobotsRules(text, "AIRadarBot/0.1")
    assert rules.allowed("https://example.com/private/x") is False
    assert rules.allowed("https://example.com/public/x") is True
