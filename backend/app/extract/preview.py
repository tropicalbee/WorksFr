"""Prepare collected tutorial text for review without running it."""

from typing import Literal

from pydantic import BaseModel, Field

from app.extract.blocks import classify, normalize_text
from app.models import StepKind

_REPEAT_ABOVE = "repeat of the block above"
_REPEAT_BELOW = "repeat of the block below"
_PARTIAL = "editor showed only part of the code"


class ImportItem(BaseModel):
    text: str = Field(max_length=100_000)
    kind: Literal["pre", "code", "editor"]
    inline: bool = False
    partial: bool = False


class PreviewBlock(BaseModel):
    text: str
    kind: StepKind
    selected: bool
    note: str | None


class ImportPreview(BaseModel):
    blocks: list[PreviewBlock]


def _line_repeats(items: list[ImportItem], texts: list[str]) -> dict[int, str]:
    notes: dict[int, str] = {}
    for index, text in enumerate(texts):
        line_count = text.count("\n") + 1
        if not 3 <= line_count < len(texts):
            continue
        for start, note in ((index + 1, _REPEAT_ABOVE), (index - line_count, _REPEAT_BELOW)):
            end = start + line_count
            if start < 0 or end > len(texts):
                continue
            lines = texts[start:end]
            if sum(bool(line) for line in lines) < 3 or any("\n" in line for line in lines):
                continue
            # Join the original lines before dedenting to preserve their
            # relative indentation and any internal blank lines.
            if normalize_text("\n".join(item.text for item in items[start:end])) == text:
                for repeated in range(start, end):
                    notes.setdefault(repeated, note)
    return notes


def preview_items(items: list[ImportItem]) -> list[PreviewBlock]:
    texts = [normalize_text(item.text) for item in items]
    line_repeats = _line_repeats(items, texts)
    blocks: list[PreviewBlock] = []
    for index, (item, text) in enumerate(zip(items, texts, strict=True)):
        if not text:
            continue
        kind = classify(text, hint=None).kind
        if index in line_repeats:
            note = line_repeats[index]
        elif blocks and blocks[-1].text == text:
            note = _REPEAT_ABOVE
        elif item.inline and "\n" not in text:
            note = "one-line inline code"
        elif kind == StepKind.OUTPUT:
            note = "looks like output"
        else:
            note = None
        selected = note is None
        if item.partial:
            note = f"{note}; {_PARTIAL}" if note else _PARTIAL
        blocks.append(PreviewBlock(text=text, kind=kind, selected=selected, note=note))
    return blocks
