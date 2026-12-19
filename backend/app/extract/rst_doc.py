"""Code blocks and title from a reStructuredText file (README.rst on GitHub)."""

import re
import textwrap

from app.extract.blocks import RawBlock

_DIRECTIVE = re.compile(
    r"^(?P<indent>[ \t]*)\.\.[ \t]+(?:code-block|code|sourcecode)::[ \t]*(?P<lang>\S*)"
)
_ADORNMENT = re.compile(r"^([=\-~`:'\"^_*+#])\1{1,}$")
_MAX_CONTEXT_CHARS = 600
_MAX_LINE = 2000


def _indent(line: str) -> int:
    return len(line) - len(line.lstrip())


def _indented_body(lines: list[str], start: int, base: int) -> tuple[list[str], int]:
    """Lines after `start` indented deeper than `base`, blank lines allowed, dedented."""
    i = start
    body: list[str] = []
    while i < len(lines) and (not lines[i].strip() or _indent(lines[i]) > base):
        body.append(lines[i])
        i += 1
    return textwrap.dedent("\n".join(body)).strip("\n").split("\n"), i


def parse_rst(text: str) -> tuple[str | None, list[RawBlock]]:
    """(title, code blocks). The title is the first underlined section title."""
    title: str | None = None
    blocks: list[RawBlock] = []
    prose: list[str] = []
    lines = text.replace("\r\n", "\n").replace("\r", "\n").expandtabs(4).split("\n")
    i = 0

    def add(body: list[str], hint: str | None) -> None:
        context = "\n".join(prose[-3:])
        blocks.append(
            RawBlock(text="\n".join(body), hint=hint, context=context[-_MAX_CONTEXT_CHARS:])
        )
        prose.clear()

    while i < len(lines):
        line = lines[i]
        stripped = line.strip()
        if len(line) > _MAX_LINE:
            i += 1
            continue
        directive = _DIRECTIVE.match(line)
        if directive:
            base = len(directive.group("indent"))
            i += 1
            while i < len(lines) and lines[i].strip().startswith(":") and _indent(lines[i]) > base:
                i += 1  # :linenos: and other option lines
            body, i = _indented_body(lines, i, base)
            add(body, directive.group("lang").lower() or None)
            continue
        if stripped.startswith(">>> "):
            start = i
            while i < len(lines) and lines[i].strip():
                i += 1
            add(textwrap.dedent("\n".join(lines[start:i])).split("\n"), None)
            continue
        if stripped.endswith("::") and not stripped.startswith(".."):
            body, end = _indented_body(lines, i + 1, _indent(line))
            if any(b.strip() for b in body):
                prose.append(stripped)
                add(body, None)
                i = end
                continue
        if (
            title is None
            and stripped
            and not _ADORNMENT.match(stripped)
            and i + 1 < len(lines)
            and _ADORNMENT.match(lines[i + 1].strip())
            and len(lines[i + 1].strip()) >= len(stripped)
        ):
            title = stripped
        if stripped:
            prose.append(stripped)
        i += 1
    return title, blocks
