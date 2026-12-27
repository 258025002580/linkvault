"""书签的 JSON 导入与导出。"""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from .models import Bookmark, InvalidUrlError, normalize_url
from .storage import Storage

EXPORT_VERSION = 1


class TransferError(Exception):
    """导入文件内容不符合约定格式时抛出。"""


def export_bookmarks(
    storage: Storage, path: Path, include_deleted: bool = False
) -> int:
    """把书签写成 JSON 文件，返回导出的条数。"""
    items = storage.list(include_deleted=include_deleted)
    payload: dict[str, Any] = {
        "version": EXPORT_VERSION,
        "exported_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "bookmarks": [
            {
                "url": item.url,
                "title": item.title,
                "description": item.description,
                "tags": item.tags,
                "created_at": item.created_at,
            }
            for item in items
        ],
    }
    path.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    return len(items)


def import_bookmarks(storage: Storage, path: Path) -> tuple[int, int]:
    """把文件中的书签写入数据库，返回（新增数, 更新数）。

    已存在的 URL 采用覆盖策略：标题与描述以文件内容为准，标签取并集。
    """
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise TransferError(f"JSON 解析失败：{exc.msg}") from exc

    if not isinstance(raw, dict):
        raise TransferError("文件格式不正确：顶层应为对象")
    entries = raw.get("bookmarks")
    if not isinstance(entries, list):
        raise TransferError("文件格式不正确：缺少 bookmarks 列表")

    added = 0
    updated = 0
    for entry in entries:
        if not isinstance(entry, dict) or not isinstance(entry.get("url"), str):
            raise TransferError("书签条目缺少 url 字段")

        tags = entry.get("tags") or []
        if not isinstance(tags, list):
            raise TransferError("tags 字段应为列表")

        try:
            url = normalize_url(entry["url"])
        except InvalidUrlError as exc:
            raise TransferError(f"无效的 URL：{entry['url']}（{exc}）") from exc

        existed = storage.get_by_url(url, include_deleted=True) is not None
        storage.add(
            Bookmark(
                url=url,
                title=str(entry.get("title") or ""),
                description=str(entry.get("description") or ""),
                tags=[str(tag) for tag in tags],
            ),
            overwrite=True,
        )
        if existed:
            updated += 1
        else:
            added += 1

    return added, updated
