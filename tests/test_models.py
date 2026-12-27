"""models 模块的测试。"""

import pytest

from linkvault.models import Bookmark, InvalidUrlError, normalize_tags, normalize_url


def test_normalize_url_adds_https_scheme():
    assert normalize_url("example.com/docs") == "https://example.com/docs"


def test_normalize_url_lowercases_host_and_drops_trailing_slash():
    assert normalize_url("HTTP://Example.COM/Path/") == "http://example.com/Path"


def test_normalize_url_drops_fragment_and_keeps_query():
    assert (
        normalize_url("https://example.com/a/?q=1#top") == "https://example.com/a?q=1"
    )


def test_normalize_url_keeps_port():
    assert normalize_url("https://example.com:8443/x/") == "https://example.com:8443/x"


def test_normalize_url_rejects_unsupported_scheme():
    with pytest.raises(InvalidUrlError):
        normalize_url("ftp://example.com/file")


def test_normalize_url_rejects_empty_input():
    with pytest.raises(InvalidUrlError):
        normalize_url("   ")


def test_normalize_url_rejects_missing_host():
    with pytest.raises(InvalidUrlError):
        normalize_url("https:///path")


def test_normalize_tags_trims_and_dedupes_case_insensitive():
    assert normalize_tags([" python ", "Python", "", "web"]) == ["python", "web"]


def test_bookmark_defaults():
    bookmark = Bookmark(url="https://example.com")

    assert bookmark.tags == []
    assert bookmark.id is None
    assert bookmark.deleted_at is None
