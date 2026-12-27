"""基于 SQLite 的存储层。"""

from __future__ import annotations

import sqlite3
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

from .models import Bookmark, normalize_tags

SCHEMA = """
CREATE TABLE IF NOT EXISTS bookmarks (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    url TEXT NOT NULL UNIQUE,
    title TEXT NOT NULL DEFAULT '',
    description TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    deleted_at TEXT
);

CREATE TABLE IF NOT EXISTS tags (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL UNIQUE COLLATE NOCASE
);

CREATE TABLE IF NOT EXISTS bookmark_tags (
    bookmark_id INTEGER NOT NULL REFERENCES bookmarks(id) ON DELETE CASCADE,
    tag_id INTEGER NOT NULL REFERENCES tags(id) ON DELETE CASCADE,
    PRIMARY KEY (bookmark_id, tag_id)
);

CREATE INDEX IF NOT EXISTS idx_bookmark_tags_tag ON bookmark_tags(tag_id);
"""


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


@dataclass(frozen=True)
class Stats:
    """stats 命令使用的统计结果。"""

    total: int
    tag_count: int
    top_tags: list[tuple[str, int]]
    latest: Bookmark | None


class Storage:
    """负责书签的持久化读写。"""

    def __init__(self, db_path: str | Path) -> None:
        path = Path(db_path)
        path.parent.mkdir(parents=True, exist_ok=True)
        self._conn = sqlite3.connect(str(path))
        self._conn.row_factory = sqlite3.Row
        self._conn.execute("PRAGMA foreign_keys = ON")
        self._conn.executescript(SCHEMA)
        self._conn.commit()

    def __enter__(self) -> Storage:
        return self

    def __exit__(self, exc_type: object, exc: object, tb: object) -> None:
        self.close()

    def close(self) -> None:
        self._conn.close()

    def add(self, bookmark: Bookmark, overwrite: bool = False) -> Bookmark:
        """新增书签；URL 已存在时更新内容并合并标签。

        overwrite 为 True 时，标题与描述按传入值覆盖（允许清空）。
        """
        existing = self.get_by_url(bookmark.url, include_deleted=True)
        now = _now()

        if existing is None:
            cursor = self._conn.execute(
                "INSERT INTO bookmarks (url, title, description, created_at, updated_at) "
                "VALUES (?, ?, ?, ?, ?)",
                (bookmark.url, bookmark.title, bookmark.description, now, now),
            )
            bookmark_id = int(cursor.lastrowid or 0)
            tags = normalize_tags(bookmark.tags)
        else:
            bookmark_id = int(existing.id or 0)
            if overwrite:
                title = bookmark.title
                description = bookmark.description
            else:
                title = bookmark.title or existing.title
                description = bookmark.description or existing.description
            self._conn.execute(
                "UPDATE bookmarks SET title = ?, description = ?, updated_at = ?, "
                "deleted_at = NULL WHERE id = ?",
                (title, description, now, bookmark_id),
            )
            tags = normalize_tags([*existing.tags, *bookmark.tags])

        self._replace_tags(bookmark_id, tags)
        self._conn.commit()

        created = self.get(bookmark_id, include_deleted=True)
        assert created is not None
        return created

    def get(self, bookmark_id: int, include_deleted: bool = False) -> Bookmark | None:
        row = self._conn.execute(
            "SELECT * FROM bookmarks WHERE id = ?", (bookmark_id,)
        ).fetchone()
        return self._row_to_bookmark(row, include_deleted)

    def get_by_url(self, url: str, include_deleted: bool = False) -> Bookmark | None:
        row = self._conn.execute(
            "SELECT * FROM bookmarks WHERE url = ?", (url,)
        ).fetchone()
        return self._row_to_bookmark(row, include_deleted)

    def list(
        self,
        tag: str | None = None,
        limit: int | None = None,
        include_deleted: bool = False,
    ) -> list[Bookmark]:
        """按标签筛选书签，默认不返回已删除项。"""
        sql = "SELECT b.* FROM bookmarks b"
        params: list[object] = []

        if tag is not None:
            sql += (
                " JOIN bookmark_tags bt ON bt.bookmark_id = b.id"
                " JOIN tags t ON t.id = bt.tag_id"
            )

        conditions: list[str] = []
        if not include_deleted:
            conditions.append("b.deleted_at IS NULL")
        if tag is not None:
            conditions.append("t.name = ?")
            params.append(tag)
        if conditions:
            sql += " WHERE " + " AND ".join(conditions)

        sql += " ORDER BY b.created_at DESC, b.id DESC"
        if limit is not None:
            sql += " LIMIT ?"
            params.append(limit)

        rows = self._conn.execute(sql, params).fetchall()
        return [self._to_bookmark(row) for row in rows]

    def soft_delete(self, bookmark_id: int) -> bool:
        """标记删除；返回是否确实删除了一条未删除的书签。"""
        now = _now()
        cursor = self._conn.execute(
            "UPDATE bookmarks SET deleted_at = ?, updated_at = ? "
            "WHERE id = ? AND deleted_at IS NULL",
            (now, now, bookmark_id),
        )
        self._conn.commit()
        return cursor.rowcount > 0

    def search(self, keyword: str, limit: int | None = None) -> list[Bookmark]:
        """在标题、链接、描述和标签中做不区分大小写的模糊匹配。"""
        pattern = f"%{keyword.strip()}%"
        sql = (
            "SELECT DISTINCT b.* FROM bookmarks b"
            " LEFT JOIN bookmark_tags bt ON bt.bookmark_id = b.id"
            " LEFT JOIN tags t ON t.id = bt.tag_id"
            " WHERE b.deleted_at IS NULL AND ("
            " b.title LIKE ? COLLATE NOCASE"
            " OR b.url LIKE ? COLLATE NOCASE"
            " OR b.description LIKE ? COLLATE NOCASE"
            " OR t.name LIKE ? COLLATE NOCASE)"
            " ORDER BY b.created_at DESC, b.id DESC"
        )
        params: list[object] = [pattern, pattern, pattern, pattern]
        if limit is not None:
            sql += " LIMIT ?"
            params.append(limit)

        rows = self._conn.execute(sql, params).fetchall()
        return [self._to_bookmark(row) for row in rows]

    def list_tags(self) -> list[tuple[str, int]]:
        """返回仍被书签使用的标签及其数量，按数量倒序。"""
        rows = self._conn.execute(
            "SELECT t.name AS name, COUNT(bt.bookmark_id) AS total"
            " FROM tags t"
            " JOIN bookmark_tags bt ON bt.tag_id = t.id"
            " JOIN bookmarks b ON b.id = bt.bookmark_id"
            " WHERE b.deleted_at IS NULL"
            " GROUP BY t.name"
            " ORDER BY total DESC, t.name COLLATE NOCASE"
        ).fetchall()
        return [(row["name"], int(row["total"])) for row in rows]

    def rename_tag(self, old: str, new: str) -> bool:
        """重命名标签；新名称已存在时把书签合并到该标签上。"""
        new_name = new.strip()
        if not new_name:
            raise ValueError("标签名不能为空")

        old_row = self._conn.execute(
            "SELECT id FROM tags WHERE name = ?", (old.strip(),)
        ).fetchone()
        if old_row is None:
            return False

        old_id = int(old_row["id"])
        new_row = self._conn.execute(
            "SELECT id FROM tags WHERE name = ?", (new_name,)
        ).fetchone()

        if new_row is None:
            self._conn.execute(
                "UPDATE tags SET name = ? WHERE id = ?", (new_name, old_id)
            )
        else:
            new_id = int(new_row["id"])
            if new_id != old_id:
                linked = self._conn.execute(
                    "SELECT bookmark_id FROM bookmark_tags WHERE tag_id = ?", (old_id,)
                ).fetchall()
                for row in linked:
                    self._conn.execute(
                        "INSERT OR IGNORE INTO bookmark_tags (bookmark_id, tag_id) "
                        "VALUES (?, ?)",
                        (row["bookmark_id"], new_id),
                    )
                self._conn.execute(
                    "DELETE FROM bookmark_tags WHERE tag_id = ?", (old_id,)
                )
                self._conn.execute("DELETE FROM tags WHERE id = ?", (old_id,))

        self._conn.commit()
        return True

    def delete_tag(self, name: str) -> bool:
        """删除标签及其与书签的关联，书签本身保留。"""
        row = self._conn.execute(
            "SELECT id FROM tags WHERE name = ?", (name.strip(),)
        ).fetchone()
        if row is None:
            return False

        tag_id = int(row["id"])
        self._conn.execute("DELETE FROM bookmark_tags WHERE tag_id = ?", (tag_id,))
        self._conn.execute("DELETE FROM tags WHERE id = ?", (tag_id,))
        self._conn.commit()
        return True

    def stats(self, top: int = 5) -> Stats:
        """统计未删除书签的总数、标签分布和最近添加的一条。"""
        total_row = self._conn.execute(
            "SELECT COUNT(*) AS total FROM bookmarks WHERE deleted_at IS NULL"
        ).fetchone()
        assert total_row is not None

        tag_rows = self.list_tags()
        latest_row = self._conn.execute(
            "SELECT * FROM bookmarks WHERE deleted_at IS NULL"
            " ORDER BY created_at DESC, id DESC LIMIT 1"
        ).fetchone()

        return Stats(
            total=int(total_row["total"]),
            tag_count=len(tag_rows),
            top_tags=tag_rows[:top],
            latest=self._to_bookmark(latest_row) if latest_row is not None else None,
        )

    def _replace_tags(self, bookmark_id: int, tags: list[str]) -> None:
        self._conn.execute(
            "DELETE FROM bookmark_tags WHERE bookmark_id = ?", (bookmark_id,)
        )
        for name in tags:
            self._conn.execute("INSERT OR IGNORE INTO tags (name) VALUES (?)", (name,))
            row = self._conn.execute(
                "SELECT id FROM tags WHERE name = ?", (name,)
            ).fetchone()
            assert row is not None
            self._conn.execute(
                "INSERT OR IGNORE INTO bookmark_tags (bookmark_id, tag_id) VALUES (?, ?)",
                (bookmark_id, row["id"]),
            )

    def _row_to_bookmark(
        self, row: sqlite3.Row | None, include_deleted: bool
    ) -> Bookmark | None:
        if row is None:
            return None
        if row["deleted_at"] is not None and not include_deleted:
            return None
        return self._to_bookmark(row)

    def _to_bookmark(self, row: sqlite3.Row) -> Bookmark:
        tag_rows = self._conn.execute(
            "SELECT t.name FROM tags t"
            " JOIN bookmark_tags bt ON bt.tag_id = t.id"
            " WHERE bt.bookmark_id = ? ORDER BY t.name COLLATE NOCASE",
            (row["id"],),
        ).fetchall()
        return Bookmark(
            id=row["id"],
            url=row["url"],
            title=row["title"],
            description=row["description"],
            tags=[tag["name"] for tag in tag_rows],
            created_at=row["created_at"],
            updated_at=row["updated_at"],
            deleted_at=row["deleted_at"],
        )
