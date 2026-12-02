"""Code blocks and metadata from an HTML page (also used for Stack Exchange answer bodies)."""

import re
from datetime import date
from itertools import islice

import trafilatura
from bs4 import BeautifulSoup, NavigableString, Tag

from app.extract.blocks import RawBlock

_PROSE_TAGS = ["p", "h1", "h2", "h3", "h4", "h5", "h6", "li", "blockquote"]
_CHROME_TAGS = {"nav", "footer", "aside", "form", "noscript", "template", "script", "style"}
_CHROME_TOKENS = {
    "sidebar", "comments", "comment-list", "comment-body", "site-footer", "footer", "navbar",
    "related", "related-posts", "advertisement", "cookie-banner",
}  # fmt: skip
_HINT_CLASS = re.compile(
    r"(?:language|lang|highlight-source|highlight-text|highlight|brush:?|syntax)[-_:]?([\w+#-]+)",
    re.I,
)
_MAX_CONTEXT_CHARS = 600


def _tokens(tag: Tag) -> list[str]:
    classes = tag.get("class") or []
    if isinstance(classes, str):
        classes = classes.split()
    ident = tag.get("id")
    return [*classes, *([ident] if isinstance(ident, str) else [])]


def _hint(pre: Tag, cache: dict[int, str | None]) -> str | None:
    """Language named by the classes on the block, its code child or its wrapper."""
    candidates = [pre, *pre.find_all("code", limit=1), *islice(pre.parents, 2)]
    for tag in candidates:
        key = id(tag)
        if key not in cache:
            cache[key] = None
            for token in _tokens(tag):
                match = _HINT_CLASS.fullmatch(token)
                if match:
                    cache[key] = match.group(1).lower()
                    break
        if cache[key] is not None:
            return cache[key]
    return None


def _text_of(node: Tag, *, line_mode: bool) -> tuple[str, str]:
    """(full text, text without `<em>` output spans) of a code element."""
    full: list[str] = []
    bare: list[str] = []

    def walk(current: Tag, in_output: bool) -> None:
        for child in current.children:
            if isinstance(child, NavigableString):
                full.append(str(child))
                if not in_output:
                    bare.append(str(child))
            elif isinstance(child, Tag):
                if child.name == "br":
                    full.append("\n")
                    bare.append("\n")
                    continue
                walk(child, in_output or child.name == "em")
                if line_mode and "line" in _tokens(child):
                    full.append("\n")
                    bare.append("\n")

    walk(node, False)
    return "".join(full), "".join(bare)


def _pre_block(pre: Tag, hint_cache: dict[int, str | None]) -> RawBlock:
    lines = [t for t in pre.find_all(True) if "line" in _tokens(t)]
    line_mode = len(lines) >= 2 and "\n" not in pre.get_text()
    full, bare = _text_of(pre, line_mode=line_mode)
    has_output = bool(pre.find("em"))
    return RawBlock(
        text=full, hint=_hint(pre, hint_cache), without_output=bare if has_output else None
    )


def _blob_table_block(table: Tag) -> RawBlock:
    """GitHub's file view: one `td.blob-code-inner` per source line."""
    lines = [cell.get_text() for cell in table.select("td.blob-code-inner")]
    return RawBlock(text="\n".join(lines))


def parse_html_blocks(content: bytes | str) -> list[RawBlock]:
    """Code blocks in page order, with the prose just before each as context.

    Handles `<pre>`, `<pre><code>`, highlighter wrappers, one-span-per-line layouts, and
    GitHub file tables. Navigation, footers, sidebars and comment sections are skipped.
    """
    soup = BeautifulSoup(content, "lxml")
    blocks: list[RawBlock] = []
    hint_cache: dict[int, str | None] = {}
    # Record subtree text ranges and ancestor flags once. Text is normalized in
    # one shared buffer, so nested prose never copies the same text repeatedly.
    pieces: list[str] = []
    length = 0
    info: dict[int, tuple[int, int, bool, bool, bool, bool]] = {}
    stack: list[tuple[Tag | NavigableString, bool, bool, bool, bool]] = [
        (soup, False, False, False, False)
    ]
    starts: dict[int, int] = {}
    has_p: dict[int, bool] = {}
    while stack:
        node, leaving, chrome, in_pre, in_table = stack.pop()
        if isinstance(node, NavigableString):
            if type(node) in Tag.MAIN_CONTENT_STRING_TYPES:
                text = re.sub(r"\s+", " ", str(node).strip())
                if text:
                    pieces.append(" " + text)
                    length += len(text) + 1
            continue
        key = id(node)
        if leaving:
            info[key] = (starts[key], length, chrome, in_pre, in_table, has_p[key])
            if node.name == "p" or has_p[key]:
                if isinstance(node.parent, Tag):
                    has_p[id(node.parent)] = True
            continue
        starts[key] = length
        has_p[key] = False
        stack.append((node, True, chrome, in_pre, in_table))
        child_chrome = (
            chrome
            or node.name in _CHROME_TAGS
            or any(token.lower() in _CHROME_TOKENS for token in _tokens(node))
        )
        child_pre = in_pre or node.name == "pre"
        child_table = in_table or node.name == "table"
        for child in reversed(node.contents):
            if isinstance(child, (Tag, NavigableString)):
                stack.append((child, False, child_chrome, child_pre, child_table))
    prose = "".join(pieces)
    recent: list[tuple[int, int]] = []
    for tag in soup.find_all([*_PROSE_TAGS, "pre", "table"]):
        start, end, chrome, in_pre, in_table, contains_p = info[id(tag)]
        if chrome:
            continue
        if tag.name == "pre":
            if in_pre:
                continue
            block = _pre_block(tag, hint_cache)
        elif tag.name == "table":
            if in_table or not tag.select_one("td.blob-code-inner"):
                continue
            block = _blob_table_block(tag)
        else:
            if in_pre or (tag.name == "li" and contains_p):
                continue
            if start < end:
                start += 1  # Skip the separator before the first string.
                current = (start, end)
                if not recent or (
                    current != recent[-1]
                    and (
                        end - start != recent[-1][1] - recent[-1][0]
                        or prose[start:end] != prose[recent[-1][0] : recent[-1][1]]
                    )
                ):
                    recent.append(current)
                    recent = recent[-2:]
            continue
        context = "\n\n".join(prose[max(a, b - _MAX_CONTEXT_CHARS) : b] for a, b in recent)
        block.context = context[-_MAX_CONTEXT_CHARS:]
        blocks.append(block)
        recent = []
    return blocks


def _clean(text: str | None) -> str | None:
    if not text:
        return None
    return re.sub(r"\s+", " ", text).strip() or None


def page_metadata(content: bytes | str, url: str | None = None) -> tuple[str | None, date | None]:
    """Page title and the publish date the page states, if any.

    The title is the `<title>` text, as shown in a browser tab; trafilatura's cleaned title
    and `og:title` are fallbacks. The date comes from trafilatura (JSON-LD, meta tags).
    """
    soup = BeautifulSoup(content, "lxml")
    title = _clean(soup.title.get_text() if soup.title else None)
    published: date | None = None
    meta = None
    try:
        meta = trafilatura.extract_metadata(content, default_url=url)
    except Exception:  # noqa: BLE001 - trafilatura can fail on malformed markup; metadata is optional
        meta = None
    if meta is not None:
        title = title or _clean(meta.title)
        if meta.date:
            try:
                published = date.fromisoformat(meta.date[:10])
            except ValueError:
                published = None
    if title is None:
        og = soup.find("meta", attrs={"property": "og:title"})
        if isinstance(og, Tag):
            content_attr = og.get("content")
            title = _clean(content_attr if isinstance(content_attr, str) else None)
    return title, published
