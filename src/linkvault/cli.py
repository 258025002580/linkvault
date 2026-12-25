"""命令行入口。"""

from __future__ import annotations

import os
from pathlib import Path
from typing import Annotated

import typer
from rich.console import Console
from rich.table import Table

from .models import Bookmark, InvalidUrlError, normalize_url
from .storage import Storage

DEFAULT_DB_PATH = Path.home() / ".linkvault" / "bookmarks.db"

app = typer.Typer(help="本地优先的命令行书签管理器。", no_args_is_help=True)
console = Console()


def resolve_db_path(db: Path | None = None) -> Path:
    """确定数据库位置：命令行参数 > 环境变量 > 默认目录。"""
    if db is not None:
        return db.expanduser()

    env_value = os.environ.get("LINKVAULT_DB")
    if env_value:
        return Path(env_value).expanduser()

    return DEFAULT_DB_PATH


@app.command()
def add(
    url: Annotated[str, typer.Argument(help="要保存的链接")],
    tag: Annotated[
        list[str] | None, typer.Option("--tag", "-t", help="标签，可重复指定")
    ] = None,
    title: Annotated[str, typer.Option("--title", help="标题，默认留空")] = "",
    description: Annotated[str, typer.Option("--description", "-d", help="备注")] = "",
    db: Annotated[
        Path | None, typer.Option("--db", help="数据库文件路径", show_default=False)
    ] = None,
) -> None:
    """保存一条书签；同一 URL 再次添加会更新内容并合并标签。"""
    try:
        normalized = normalize_url(url)
    except InvalidUrlError as exc:
        console.print(f"[red]错误：{exc}[/red]")
        raise typer.Exit(code=1) from exc

    with Storage(resolve_db_path(db)) as storage:
        existed = storage.get_by_url(normalized, include_deleted=True) is not None
        saved = storage.add(
            Bookmark(
                url=normalized,
                title=title,
                description=description,
                tags=list(tag or []),
            )
        )

    action = "已更新" if existed else "已保存"
    console.print(f"[green]{action}[/green] #{saved.id} {saved.url}")


@app.command("list")
def list_bookmarks(
    tag: Annotated[str | None, typer.Option("--tag", "-t", help="按标签过滤")] = None,
    limit: Annotated[
        int | None, typer.Option("--limit", "-n", min=1, help="最多显示条数")
    ] = None,
    include_deleted: Annotated[
        bool, typer.Option("--all", help="包含已删除的书签")
    ] = False,
    db: Annotated[
        Path | None, typer.Option("--db", help="数据库文件路径", show_default=False)
    ] = None,
) -> None:
    """按创建时间倒序列出书签。"""
    with Storage(resolve_db_path(db)) as storage:
        items = storage.list(tag=tag, limit=limit, include_deleted=include_deleted)

    if not items:
        console.print("暂无书签")
        return

    table = Table("ID", "标题", "链接", "标签", "创建时间")
    for item in items:
        table.add_row(
            str(item.id),
            item.title or "-",
            item.url,
            ", ".join(item.tags) or "-",
            item.created_at,
        )
    console.print(table)
