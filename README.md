# linkvault

一个本地优先的命令行书签管理器：把常用链接存进本地 SQLite 数据库，用标签分类、按关键词找回，并支持 JSON 导入导出。

浏览器书签越攒越乱、跨浏览器又难同步，`linkvault` 希望用一条命令解决"存链接、打标签、找回来"，所有数据保存在本地，不依赖任何在线服务。

## 功能

- **添加书签**：输入 URL，可选标题、描述和多个标签；URL 会先规范化，重复链接自动合并而不是新增一条
- **列表与过滤**：按标签过滤、限制条数、可选包含已删除项
- **搜索**：在标题、链接、描述和标签中做不区分大小写的模糊匹配
- **标签管理**：列出标签及数量、重命名（新名称已存在时自动合并）、删除标签但保留书签
- **导入导出**：JSON 格式往返，导入时覆盖标题/描述并合并标签
- **统计**：书签总数、标签数量、标签分布、最近添加的一条
- **软删除**：删除的书签默认不显示，可用 `--all` 查看，重新添加同 URL 会恢复

## 安装

需要 Python 3.13+ 与 [uv](https://docs.astral.sh/uv/)。

从源码运行：

```bash
git clone https://github.com/258025002580/linkvault.git
cd linkvault
uv sync
uv run linkvault --help
```

安装为全局命令行工具：

```bash
uv tool install .
linkvault --help
```

从构建产物安装（可用于离线分发）：

```bash
uv build
uv venv .venv-verify
uv pip install --python .venv-verify\Scripts\python.exe dist/linkvault-0.1.0-py3-none-any.whl
```

上面的虚拟环境路径是 Windows 写法，Linux/macOS 请换成 `.venv-verify/bin/python`。每次版本发布也会在 GitHub Releases 中提供 wheel 与 sdist。

## 使用示例

```bash
uv run linkvault add https://example.com --title Example -t docs
uv run linkvault add https://pypi.org --title PyPI -t python -d "Python 包索引"
```

```text
已保存 #1 https://example.com
已保存 #2 https://pypi.org
```

列出全部书签：

```bash
uv run linkvault list
```

```text
┌────┬─────────┬─────────────────────┬────────┬──────────────────┐
│ ID │ 标题    │ 链接                │ 标签   │ 创建时间         │
├────┼─────────┼─────────────────────┼────────┼──────────────────┤
│ 2  │ PyPI    │ https://pypi.org    │ python │ 2026-12-27 12:47 │
│ 1  │ Example │ https://example.com │ docs   │ 2026-12-27 12:47 │
└────┴─────────┴─────────────────────┴────────┴──────────────────┘
```

搜索与标签统计：

```bash
uv run linkvault search python
uv run linkvault tag list
uv run linkvault stats
```

```text
1 条结果
┌────┬──────┬──────────────────┬────────┬──────────────────┐
│ ID │ 标题 │ 链接             │ 标签   │ 创建时间         │
├────┼──────┼──────────────────┼────────┼──────────────────┤
│ 2  │ PyPI │ https://pypi.org │ python │ 2026-12-27 12:47 │
└────┴──────┴──────────────────┴────────┴──────────────────┘

书签总数：2
标签数量：2
┌────────┬──────┐
│ 标签   │ 数量 │
├────────┼──────┤
│ docs   │ 1    │
│ python │ 1    │
└────────┴──────┘
最近添加：PyPI
```

导出与导入：

```bash
uv run linkvault export bookmarks.json
uv run linkvault import bookmarks.json
```

导出文件结构：

```json
{
  "version": 1,
  "exported_at": "2026-12-27T12:48:18+00:00",
  "bookmarks": [
    {
      "url": "https://pypi.org",
      "title": "PyPI",
      "description": "Python 包索引",
      "tags": ["python"],
      "created_at": "2026-12-27T12:47:39+00:00"
    }
  ]
}
```

导入采用覆盖策略：已存在的 URL 会更新标题与描述、合并标签；新 URL 直接新增。

## 数据存放位置

优先级从高到低：

1. 命令行参数 `--db <路径>`
2. 环境变量 `LINKVAULT_DB`
3. 默认路径 `~/.linkvault/bookmarks.db`

## URL 规范化规则

同一链接可能有多种写法，入库前统一处理：

- 缺少协议时补全为 `https://`
- 协议与域名转小写
- 去掉路径末尾的斜杠
- 丢弃 `#fragment`，保留查询参数
- 只接受 `http` 与 `https`
- 保留端口号

因此 `https://Example.com/a/` 与 `https://example.com/a#top` 会被视为同一条书签。

## 开发与测试

```bash
uv run pytest                      # 51 个测试，语句与分支覆盖率 100%
uv run ruff check .
uv run ruff format --check .
uv run pre-commit run --all-files
```

覆盖率门槛配置在 `pyproject.toml` 的 `[tool.coverage.report]`（`fail_under = 90`），CI 会强制执行。

## 项目结构

```text
linkvault/
├── src/linkvault/
│   ├── models.py      # 数据模型、URL 与标签规范化
│   ├── storage.py     # SQLite 建表与增删改查、统计
│   ├── transfer.py    # JSON 导入导出
│   └── cli.py         # typer 命令行入口与表格输出
├── tests/
├── .github/workflows/ci.yml
├── pyproject.toml
└── uv.lock
```

## AI 辅助说明

本项目在开发过程中使用 Trae 内置 Coding Agent 辅助编写代码与测试，按阶段推进：每完成一个阶段，由我手动运行命令检查输出、审阅改动并确认提交信息。功能行为、测试结果与覆盖率均可通过上文的命令复现验证。

## 许可证

[MIT License](./LICENSE)
