"""storage 模块的测试，全部使用临时数据库。"""

from collections.abc import Iterator

import pytest

from linkvault.models import Bookmark
from linkvault.storage import Storage


@pytest.fixture()
def storage(tmp_path) -> Iterator[Storage]:
    store = Storage(tmp_path / "bookmarks.db")
    yield store
    store.close()


def test_add_and_get(storage: Storage):
    created = storage.add(
        Bookmark(url="https://example.com/docs", title="Docs", tags=["python"])
    )

    assert created.id is not None
    assert created.created_at

    fetched = storage.get(created.id)

    assert fetched is not None
    assert fetched.url == "https://example.com/docs"
    assert fetched.tags == ["python"]


def test_add_same_url_merges_tags_and_updates_fields(storage: Storage):
    first = storage.add(
        Bookmark(url="https://example.com", title="Example", tags=["a"])
    )
    second = storage.add(
        Bookmark(url="https://example.com", title="New title", tags=["b"])
    )

    assert second.id == first.id
    assert second.title == "New title"
    assert second.tags == ["a", "b"]


def test_soft_delete_hides_bookmark_from_list(storage: Storage):
    created = storage.add(Bookmark(url="https://example.com", title="Example"))

    assert storage.soft_delete(created.id) is True
    assert storage.list() == []
    assert storage.get(created.id) is None
    assert storage.get(created.id, include_deleted=True) is not None
    assert storage.soft_delete(created.id) is False


def test_add_restores_soft_deleted_bookmark(storage: Storage):
    created = storage.add(
        Bookmark(url="https://example.com", title="Example", tags=["old"])
    )
    storage.soft_delete(created.id)

    restored = storage.add(Bookmark(url="https://example.com", tags=["new"]))

    assert restored.deleted_at is None
    assert restored.title == "Example"
    assert restored.tags == ["new", "old"]


def test_list_filters_by_tag_and_respects_limit(storage: Storage):
    storage.add(Bookmark(url="https://a.example", title="A", tags=["docs"]))
    storage.add(Bookmark(url="https://b.example", title="B", tags=["docs", "python"]))
    storage.add(Bookmark(url="https://c.example", title="C", tags=["python"]))

    docs = storage.list(tag="docs")

    assert {item.title for item in docs} == {"A", "B"}
    assert len(storage.list(limit=2)) == 2

    found = storage.get_by_url("https://a.example")
    assert found is not None
    assert found.title == "A"


def test_search_matches_title_url_description_and_tags(storage: Storage):
    storage.add(
        Bookmark(
            url="https://python.example/docs",
            title="Python 文档",
            description="官方教程",
            tags=["reference"],
        )
    )
    storage.add(Bookmark(url="https://other.example", title="其他"))

    assert [item.title for item in storage.search("python")] == ["Python 文档"]
    assert [item.title for item in storage.search("官方")] == ["Python 文档"]
    assert [item.title for item in storage.search("reference")] == ["Python 文档"]
    assert storage.search("查不到的词") == []


def test_search_excludes_deleted_bookmarks(storage: Storage):
    created = storage.add(Bookmark(url="https://deleted.example", title="临时"))
    storage.soft_delete(created.id)

    assert storage.search("临时") == []


def test_list_tags_counts_only_active_bookmarks(storage: Storage):
    storage.add(Bookmark(url="https://a.example", tags=["docs"]))
    storage.add(Bookmark(url="https://b.example", tags=["docs", "python"]))
    removed = storage.add(Bookmark(url="https://c.example", tags=["python"]))
    storage.soft_delete(removed.id)

    assert storage.list_tags() == [("docs", 2), ("python", 1)]


def test_rename_tag_merges_into_existing_tag(storage: Storage):
    storage.add(Bookmark(url="https://a.example", tags=["old"]))
    storage.add(Bookmark(url="https://b.example", tags=["new"]))

    assert storage.rename_tag("old", "new") is True

    assert storage.list_tags() == [("new", 2)]
    merged = storage.get_by_url("https://a.example")
    assert merged is not None
    assert merged.tags == ["new"]


def test_rename_missing_tag_returns_false(storage: Storage):
    assert storage.rename_tag("missing", "x") is False

    with pytest.raises(ValueError):
        storage.rename_tag("missing", "   ")


def test_delete_tag_keeps_bookmark(storage: Storage):
    created = storage.add(Bookmark(url="https://a.example", title="A", tags=["tmp"]))

    assert storage.delete_tag("tmp") is True
    assert storage.delete_tag("tmp") is False

    fetched = storage.get(created.id)
    assert fetched is not None
    assert fetched.tags == []


def test_stats_reports_totals_and_top_tags(storage: Storage):
    storage.add(Bookmark(url="https://a.example", title="A", tags=["docs"]))
    storage.add(Bookmark(url="https://b.example", title="B", tags=["docs", "python"]))
    removed = storage.add(Bookmark(url="https://c.example", title="C", tags=["tmp"]))
    storage.soft_delete(removed.id)

    data = storage.stats()

    assert data.total == 2
    assert data.tag_count == 2
    assert data.top_tags == [("docs", 2), ("python", 1)]
    assert data.latest is not None
    assert data.latest.title in {"A", "B"}


def test_search_respects_limit(storage: Storage):
    storage.add(Bookmark(url="https://a.example", title="同名"))
    storage.add(Bookmark(url="https://b.example", title="同名"))

    assert len(storage.search("同名", limit=1)) == 1


def test_rename_tag_to_brand_new_name(storage: Storage):
    storage.add(Bookmark(url="https://a.example", tags=["old"]))

    assert storage.rename_tag("old", "renamed") is True
    assert storage.list_tags() == [("renamed", 1)]
    assert storage.rename_tag("renamed", "renamed") is True
