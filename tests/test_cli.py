"""cli 模块的测试，全部使用临时数据库。"""

from pathlib import Path

import pytest
from typer.testing import CliRunner

from linkvault.cli import DEFAULT_DB_PATH, app, resolve_db_path

runner = CliRunner()


@pytest.fixture()
def db_file(tmp_path: Path) -> Path:
    return tmp_path / "bookmarks.db"


def invoke(args: list[str], db_file: Path):
    return runner.invoke(app, [*args, "--db", str(db_file)])


def test_add_then_list_shows_bookmark(db_file: Path):
    added = invoke(
        [
            "add",
            "example.com/docs",
            "-t",
            "python",
            "-d",
            "示例文档",
            "--title",
            "Docs",
        ],
        db_file,
    )

    assert added.exit_code == 0
    assert "已保存" in added.stdout
    assert "https://example.com/docs" in added.stdout

    listing = invoke(["list"], db_file)

    assert listing.exit_code == 0
    assert "Docs" in listing.stdout
    assert "python" in listing.stdout


def test_duplicate_url_updates_and_merges_tags(db_file: Path):
    invoke(["add", "https://example.com", "-t", "a"], db_file)

    second = invoke(["add", "https://example.com", "-t", "b"], db_file)

    assert second.exit_code == 0
    assert "已更新" in second.stdout

    listing = invoke(["list", "--tag", "b"], db_file)
    assert "https://example.com" in listing.stdout


def test_invalid_url_reports_error(db_file: Path):
    result = invoke(["add", "ftp://example.com/file"], db_file)

    assert result.exit_code == 1
    assert "错误" in result.stdout


def test_list_empty_database(db_file: Path):
    result = invoke(["list"], db_file)

    assert result.exit_code == 0
    assert "暂无书签" in result.stdout


def test_list_respects_limit(db_file: Path):
    invoke(["add", "https://a.example", "--title", "A"], db_file)
    invoke(["add", "https://b.example", "--title", "B"], db_file)

    result = invoke(["list", "--limit", "1"], db_file)

    assert result.exit_code == 0
    assert ("A" in result.stdout) != ("B" in result.stdout)


def test_search_command_reports_matches(db_file: Path):
    invoke(
        ["add", "https://example.com/docs", "--title", "Docs", "-t", "python"],
        db_file,
    )
    invoke(["add", "https://other.example", "--title", "Other"], db_file)

    result = invoke(["search", "docs"], db_file)

    assert result.exit_code == 0
    assert "1 条结果" in result.stdout
    assert "https://example.com/docs" in result.stdout


def test_tag_rename_merges_tags(db_file: Path):
    invoke(["add", "https://a.example", "-t", "old"], db_file)
    invoke(["add", "https://b.example", "-t", "new"], db_file)

    renamed = invoke(["tag", "rename", "old", "new"], db_file)

    assert renamed.exit_code == 0
    assert "已重命名" in renamed.stdout

    listed = invoke(["tag", "list"], db_file)

    assert "new" in listed.stdout
    assert "old" not in listed.stdout
    assert "2" in listed.stdout


def test_tag_delete_keeps_bookmark(db_file: Path):
    invoke(["add", "https://a.example", "--title", "A", "-t", "tmp"], db_file)

    deleted = invoke(["tag", "delete", "tmp"], db_file)

    assert deleted.exit_code == 0
    assert "已删除标签" in deleted.stdout

    listing = invoke(["list"], db_file)
    assert "A" in listing.stdout


def test_tag_rename_missing_tag_exits_with_error(db_file: Path):
    result = invoke(["tag", "rename", "missing", "new"], db_file)

    assert result.exit_code == 1
    assert "标签不存在" in result.stdout


def test_export_then_import_round_trip(db_file: Path, tmp_path: Path):
    invoke(["add", "https://a.example", "--title", "A", "-t", "docs"], db_file)
    export_path = tmp_path / "out.json"

    exported = invoke(["export", str(export_path)], db_file)

    assert exported.exit_code == 0
    assert "已导出" in exported.stdout
    assert export_path.exists()

    other_db = tmp_path / "other.db"
    imported = runner.invoke(app, ["import", str(export_path), "--db", str(other_db)])

    assert imported.exit_code == 0
    assert "新增 1 条" in imported.stdout


def test_import_invalid_file_exits_with_error(db_file: Path, tmp_path: Path):
    bad_file = tmp_path / "bad.json"
    bad_file.write_text("{oops", encoding="utf-8")

    result = invoke(["import", str(bad_file)], db_file)

    assert result.exit_code == 1
    assert "错误" in result.stdout


def test_stats_command(db_file: Path):
    invoke(["add", "https://a.example", "--title", "A", "-t", "docs"], db_file)

    result = invoke(["stats"], db_file)

    assert result.exit_code == 0
    assert "书签总数：1" in result.stdout
    assert "标签数量：1" in result.stdout


def test_resolve_db_path_env_and_default(monkeypatch, tmp_path: Path):
    monkeypatch.setenv("LINKVAULT_DB", str(tmp_path / "env.db"))
    assert resolve_db_path() == tmp_path / "env.db"

    monkeypatch.delenv("LINKVAULT_DB")
    assert resolve_db_path() == DEFAULT_DB_PATH


def test_search_empty_keyword_exits_with_error(db_file: Path):
    result = invoke(["search", "   "], db_file)

    assert result.exit_code == 1
    assert "关键词不能为空" in result.stdout


def test_tag_list_empty_database(db_file: Path):
    result = invoke(["tag", "list"], db_file)

    assert result.exit_code == 0
    assert "暂无标签" in result.stdout


def test_tag_rename_to_empty_name_exits_with_error(db_file: Path):
    invoke(["add", "https://a.example", "-t", "old"], db_file)

    result = invoke(["tag", "rename", "old", "   "], db_file)

    assert result.exit_code == 1
    assert "标签名不能为空" in result.stdout


def test_tag_delete_missing_tag_exits_with_error(db_file: Path):
    result = invoke(["tag", "delete", "missing"], db_file)

    assert result.exit_code == 1
    assert "标签不存在" in result.stdout


def test_stats_on_empty_database(db_file: Path):
    result = invoke(["stats"], db_file)

    assert result.exit_code == 0
    assert "书签总数：0" in result.stdout
    assert "最近添加" not in result.stdout
