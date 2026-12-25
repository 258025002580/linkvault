"""书签数据模型与 URL 规范化规则。"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass, field
from urllib.parse import urlsplit, urlunsplit

ALLOWED_SCHEMES = ("http", "https")


class InvalidUrlError(ValueError):
    """URL 为空或协议不受支持时抛出。"""


def normalize_url(raw: str) -> str:
    """把用户输入的链接规范化为可比较的绝对地址。

    规则：
    - 去掉首尾空白；缺少协议时补 https://
    - 协议与主机名转小写
    - 去掉路径末尾的斜杠（根路径也简化为不带斜杠的形式）
    - 丢弃 #fragment，保留查询字符串
    """
    text = raw.strip()
    if not text:
        raise InvalidUrlError("URL 不能为空")

    if "://" not in text:
        text = f"https://{text}"

    parts = urlsplit(text)
    scheme = parts.scheme.lower()
    if scheme not in ALLOWED_SCHEMES:
        raise InvalidUrlError(f"仅支持 http/https 链接：{raw}")

    host = (parts.hostname or "").lower()
    if not host:
        raise InvalidUrlError(f"缺少主机名：{raw}")

    netloc = host
    if parts.port is not None:
        netloc = f"{host}:{parts.port}"

    path = parts.path.rstrip("/")
    return urlunsplit((scheme, netloc, path, parts.query, ""))


def normalize_tags(tags: Iterable[str]) -> list[str]:
    """去掉空白标签，并按大小写不敏感的方式去重且保留首次出现的写法。"""
    result: list[str] = []
    seen: set[str] = set()
    for tag in tags:
        name = tag.strip()
        if not name:
            continue
        key = name.casefold()
        if key in seen:
            continue
        seen.add(key)
        result.append(name)
    return result


@dataclass
class Bookmark:
    """一条书签记录。"""

    url: str
    title: str = ""
    description: str = ""
    tags: list[str] = field(default_factory=list)
    id: int | None = None
    created_at: str = ""
    updated_at: str = ""
    deleted_at: str | None = None
