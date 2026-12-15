import pytest

from app.pipeline.url import canonicalize_url, content_hash, url_hash


def test_strips_tracking_and_fragment_and_normalizes_scheme():
    url = "HTTP://Example.COM:80/post/?utm_source=x&b=2&a=1&fbclid=abc#section"
    assert canonicalize_url(url) == "https://example.com/post?a=1&b=2"


def test_trailing_slash_removed_except_root():
    assert canonicalize_url("https://example.com/") == "https://example.com/"
    assert canonicalize_url("https://example.com/news///") == "https://example.com/news"


def test_keeps_non_default_port_and_path_case():
    assert canonicalize_url("http://localhost:8080/Api/V1/") == "https://localhost:8080/Api/V1"


def test_same_resource_yields_same_hash():
    a = canonicalize_url("https://example.com/a?utm_medium=rss&id=5#top")
    b = canonicalize_url("http://EXAMPLE.com/a/?id=5")
    assert a == b
    assert url_hash(a) == url_hash(b)
    assert len(url_hash(a)) == 64


@pytest.mark.parametrize("bad", ["", "   ", "ftp://example.com/a", "https:///nohost"])
def test_rejects_invalid_urls(bad):
    with pytest.raises(ValueError):
        canonicalize_url(bad)


def test_content_hash_ignores_whitespace_differences():
    assert content_hash("hello   world\n") == content_hash("hello world")
    assert content_hash("hello world") != content_hash("hello there")
