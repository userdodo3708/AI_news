"""外部信号 URL 解析单测（GitHub / Hacker News）。"""

from app.collectors.external import github_repo_from_url, hn_item_id_from_url


def test_github_repo_from_url_variants():
    assert github_repo_from_url("https://github.com/openai/gpt-5") == "openai/gpt-5"
    assert github_repo_from_url("https://github.com/langchain-ai/langgraph.git") == "langchain-ai/langgraph"
    assert github_repo_from_url("https://github.com/topics/llm") is None
    assert github_repo_from_url("https://example.com/owner/repo") is None
    assert github_repo_from_url(None) is None


def test_hn_item_id_from_url():
    assert hn_item_id_from_url("https://news.ycombinator.com/item?id=123456") == 123456
    assert hn_item_id_from_url("https://news.ycombinator.com/") is None
    assert hn_item_id_from_url("") is None
