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
    first = storage.add(Bookmark(url="https://example.com", title="Example", tags=["a"]))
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
