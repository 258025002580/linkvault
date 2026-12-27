"""transfer 模块的测试。"""

import json
from collections.abc import Iterator
from pathlib import Path

import pytest

from linkvault.models import Bookmark
from linkvault.storage import Storage
from linkvault.transfer import TransferError, export_bookmarks, import_bookmarks


@pytest.fixture()
def source(tmp_path: Path) -> Iterator[Storage]:
    store = Storage(tmp_path / "source.db")
    yield store
    store.close()


@pytest.fixture()
def target(tmp_path: Path) -> Iterator[Storage]:
    store = Storage(tmp_path / "target.db")
    yield store
    store.close()


def test_export_then_import_round_trip(
    source: Storage, target: Storage, tmp_path: Path
):
    source.add(
        Bookmark(url="https://a.example", title="A", description="备注", tags=["docs"])
    )
    source.add(Bookmark(url="https://b.example", title="B", tags=["docs", "python"]))
    path = tmp_path / "bookmarks.json"

    exported = export_bookmarks(source, path)
    added, updated = import_bookmarks(target, path)

    assert exported == 2
    assert (added, updated) == (2, 0)
    assert {item.url for item in target.list()} == {
        "https://a.example",
        "https://b.example",
    }
    restored = target.get_by_url("https://b.example")
    assert restored is not None
    assert restored.title == "B"
    assert restored.tags == ["docs", "python"]


def test_import_overwrites_existing_and_merges_tags(source: Storage, tmp_path: Path):
    source.add(Bookmark(url="https://a.example", title="旧标题", tags=["old"]))
    path = tmp_path / "in.json"
    path.write_text(
        json.dumps(
            {
                "version": 1,
                "bookmarks": [
                    {"url": "https://a.example", "title": "新标题", "tags": ["new"]}
                ],
            }
        ),
        encoding="utf-8",
    )

    added, updated = import_bookmarks(source, path)

    assert (added, updated) == (0, 1)
    saved = source.get_by_url("https://a.example")
    assert saved is not None
    assert saved.title == "新标题"
    assert saved.tags == ["new", "old"]


def test_import_normalizes_url(source: Storage, tmp_path: Path):
    path = tmp_path / "in.json"
    path.write_text(
        json.dumps({"bookmarks": [{"url": "example.com/docs", "tags": []}]}),
        encoding="utf-8",
    )

    import_bookmarks(source, path)

    assert source.get_by_url("https://example.com/docs") is not None


def test_import_rejects_invalid_json(source: Storage, tmp_path: Path):
    path = tmp_path / "bad.json"
    path.write_text("{not json", encoding="utf-8")

    with pytest.raises(TransferError):
        import_bookmarks(source, path)


def test_import_rejects_missing_bookmarks_list(source: Storage, tmp_path: Path):
    path = tmp_path / "bad.json"
    path.write_text(json.dumps({"version": 1}), encoding="utf-8")

    with pytest.raises(TransferError):
        import_bookmarks(source, path)


def test_import_rejects_entry_without_url(source: Storage, tmp_path: Path):
    path = tmp_path / "bad.json"
    path.write_text(
        json.dumps({"bookmarks": [{"title": "没有链接"}]}), encoding="utf-8"
    )

    with pytest.raises(TransferError):
        import_bookmarks(source, path)


def test_import_rejects_unsupported_scheme(source: Storage, tmp_path: Path):
    path = tmp_path / "bad.json"
    path.write_text(
        json.dumps({"bookmarks": [{"url": "ftp://example.com/file"}]}),
        encoding="utf-8",
    )

    with pytest.raises(TransferError):
        import_bookmarks(source, path)


def test_export_can_include_deleted(source: Storage, tmp_path: Path):
    created = source.add(Bookmark(url="https://a.example", title="A"))
    source.soft_delete(created.id)
    path = tmp_path / "with-deleted.json"

    assert export_bookmarks(source, path) == 0
    assert export_bookmarks(source, path, include_deleted=True) == 1


def test_import_rejects_non_object_top_level(source: Storage, tmp_path: Path):
    path = tmp_path / "bad.json"
    path.write_text(json.dumps([1, 2, 3]), encoding="utf-8")

    with pytest.raises(TransferError):
        import_bookmarks(source, path)


def test_import_rejects_non_list_tags(source: Storage, tmp_path: Path):
    path = tmp_path / "bad.json"
    path.write_text(
        json.dumps({"bookmarks": [{"url": "https://a.example", "tags": "x"}]}),
        encoding="utf-8",
    )

    with pytest.raises(TransferError):
        import_bookmarks(source, path)
