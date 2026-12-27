"""命令行入口。"""

from __future__ import annotations

import os
from pathlib import Path
from typing import Annotated

import typer
from rich.console import Console
from rich.table import Column, Table

from .models import Bookmark, InvalidUrlError, normalize_url
from .storage import Storage
from .transfer import TransferError, export_bookmarks, import_bookmarks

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


def render_bookmarks(items: list[Bookmark], empty_text: str = "暂无书签") -> None:
    """把书签列表渲染成表格。"""
    if not items:
        console.print(empty_text)
        return

    table = Table(
        Column("ID"),
        Column("标题", overflow="fold"),
        Column("链接", overflow="fold"),
        Column("标签", overflow="fold"),
        Column("创建时间"),
    )
    for item in items:
        table.add_row(
            str(item.id),
            item.title or "-",
            item.url,
            ", ".join(item.tags) or "-",
            item.created_at.replace("T", " ")[:16],
        )
    console.print(table)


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

    render_bookmarks(items)


@app.command()
def search(
    keyword: Annotated[str, typer.Argument(help="关键词，匹配标题、链接、描述和标签")],
    limit: Annotated[
        int | None, typer.Option("--limit", "-n", min=1, help="最多显示条数")
    ] = None,
    db: Annotated[
        Path | None, typer.Option("--db", help="数据库文件路径", show_default=False)
    ] = None,
) -> None:
    """按关键词搜索书签。"""
    text = keyword.strip()
    if not text:
        console.print("[red]错误：关键词不能为空[/red]")
        raise typer.Exit(code=1)

    with Storage(resolve_db_path(db)) as storage:
        items = storage.search(text, limit=limit)

    console.print(f"[bold]{len(items)}[/bold] 条结果")
    render_bookmarks(items, empty_text="没有匹配的书签")


tag_app = typer.Typer(help="管理标签。", no_args_is_help=True)
app.add_typer(tag_app, name="tag")


@tag_app.command("list")
def tag_list(
    db: Annotated[
        Path | None, typer.Option("--db", help="数据库文件路径", show_default=False)
    ] = None,
) -> None:
    """列出标签及对应的书签数量。"""
    with Storage(resolve_db_path(db)) as storage:
        rows = storage.list_tags()

    if not rows:
        console.print("暂无标签")
        return

    table = Table("标签", "数量")
    for name, total in rows:
        table.add_row(name, str(total))
    console.print(table)


@tag_app.command("rename")
def tag_rename(
    old: Annotated[str, typer.Argument(help="原标签名")],
    new: Annotated[str, typer.Argument(help="新标签名")],
    db: Annotated[
        Path | None, typer.Option("--db", help="数据库文件路径", show_default=False)
    ] = None,
) -> None:
    """重命名标签；新名称已存在时合并到已有标签。"""
    try:
        with Storage(resolve_db_path(db)) as storage:
            renamed = storage.rename_tag(old, new)
    except ValueError as exc:
        console.print(f"[red]错误：{exc}[/red]")
        raise typer.Exit(code=1) from exc

    if not renamed:
        console.print(f"[red]错误：标签不存在：{old}[/red]")
        raise typer.Exit(code=1)

    console.print(f"[green]已重命名[/green] {old} -> {new.strip()}")


@tag_app.command("delete")
def tag_delete(
    name: Annotated[str, typer.Argument(help="要删除的标签名")],
    db: Annotated[
        Path | None, typer.Option("--db", help="数据库文件路径", show_default=False)
    ] = None,
) -> None:
    """删除标签及其关联，书签本身保留。"""
    with Storage(resolve_db_path(db)) as storage:
        deleted = storage.delete_tag(name)

    if not deleted:
        console.print(f"[red]错误：标签不存在：{name}[/red]")
        raise typer.Exit(code=1)

    console.print(f"[green]已删除标签[/green] {name}")


@app.command()
def export(
    path: Annotated[Path, typer.Argument(help="导出到的 JSON 文件")],
    include_deleted: Annotated[
        bool, typer.Option("--include-deleted", help="包含已删除的书签")
    ] = False,
    db: Annotated[
        Path | None, typer.Option("--db", help="数据库文件路径", show_default=False)
    ] = None,
) -> None:
    """把书签导出为 JSON 文件。"""
    with Storage(resolve_db_path(db)) as storage:
        count = export_bookmarks(storage, path, include_deleted=include_deleted)

    console.print(f"[green]已导出[/green] {count} 条到 {path}")


@app.command("import")
def import_command(
    path: Annotated[Path, typer.Argument(help="要导入的 JSON 文件")],
    db: Annotated[
        Path | None, typer.Option("--db", help="数据库文件路径", show_default=False)
    ] = None,
) -> None:
    """从 JSON 文件导入书签；已存在的 URL 覆盖内容并合并标签。"""
    try:
        with Storage(resolve_db_path(db)) as storage:
            added, updated = import_bookmarks(storage, path)
    except (TransferError, OSError) as exc:
        console.print(f"[red]错误：{exc}[/red]")
        raise typer.Exit(code=1) from exc

    console.print(f"[green]导入完成[/green] 新增 {added} 条，更新 {updated} 条")


@app.command()
def stats(
    db: Annotated[
        Path | None, typer.Option("--db", help="数据库文件路径", show_default=False)
    ] = None,
) -> None:
    """显示书签数量、标签分布和最近添加的一条。"""
    with Storage(resolve_db_path(db)) as storage:
        data = storage.stats()

    console.print(f"书签总数：{data.total}")
    console.print(f"标签数量：{data.tag_count}")

    if data.top_tags:
        table = Table("标签", "数量")
        for name, total in data.top_tags:
            table.add_row(name, str(total))
        console.print(table)

    if data.latest is not None:
        console.print(f"最近添加：{data.latest.title or data.latest.url}")
