from pathlib import Path

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.api import router
from app.extract.blocks import normalize_text
from app.extract.html_page import parse_html_blocks
from app.extract.preview import ImportItem, preview_items


def test_saved_page_with_duplicate_lines() -> None:
    fixture = Path(__file__).parent / "fixtures" / "pandas_append.html"
    originals = [normalize_text(block.text) for block in parse_html_blocks(fixture.read_bytes())]
    items = []
    assert originals
    for original in originals:
        items.append(ImportItem(text=original, kind="pre"))
        items.extend(ImportItem(text=line, kind="code") for line in original.split("\n"))
    items.extend([ImportItem(text="\u2192", kind="code", inline=True)] * 2)

    blocks = preview_items(items)
    expected = [item for item in items if item.text]
    assert [block.text for block in blocks] == [item.text for item in expected]
    assert [block.text for block in blocks if block.selected] == originals
    assert all(block.selected == (block.note is None) for block in blocks)


def test_preview_rule_order() -> None:
    items = [
        ImportItem(text="\t ", kind="pre"),
        ImportItem(text="", kind="code"),
        ImportItem(text="\u200b\ufeff", kind="code"),
        ImportItem(text="  x = 1\r\n", kind="pre"),
        ImportItem(text="x = 1", kind="code", inline=True, partial=True),
        ImportItem(text="42", kind="code", inline=True),
        ImportItem(text="x = 1\ny = 2", kind="code", inline=True),
        ImportItem(text="42", kind="pre"),
        ImportItem(text="pip install pandas", kind="pre"),
        ImportItem(text="z = 3", kind="editor", partial=True),
        ImportItem(text="42", kind="editor", partial=True),
    ]
    assert [
        (block.text, block.kind, block.selected, block.note) for block in preview_items(items)
    ] == [
        ("x = 1", "python", True, None),
        (
            "x = 1",
            "python",
            False,
            "repeat of the block above; editor showed only part of the code",
        ),
        ("42", "output", False, "one-line inline code"),
        ("x = 1\ny = 2", "python", True, None),
        ("42", "output", False, "looks like output"),
        ("pip install pandas", "shell", True, None),
        ("z = 3", "python", True, "editor showed only part of the code"),
        ("42", "output", False, "looks like output; editor showed only part of the code"),
    ]


def test_duplicate_lines_before_block() -> None:
    lines = ["def f():", "    x = 1", "", "    return x"]
    items = [ImportItem(text=line, kind="code", inline=True) for line in lines] + [
        ImportItem(text="\n".join(lines), kind="pre")
    ]
    assert [block.note for block in preview_items(items)] == [
        "repeat of the block below",
        "repeat of the block below",
        "repeat of the block below",
        None,
    ]


def test_different_indentation_keeps_items_selected() -> None:
    items = [
        ImportItem(text="if enabled:\n    x = 1\ny = 2", kind="pre"),
        ImportItem(text="if enabled:", kind="code"),
        ImportItem(text="x = 1", kind="code"),
        ImportItem(text="y = 2", kind="code"),
    ]
    assert all(block.selected for block in preview_items(items))


@pytest.fixture
def client() -> TestClient:
    app = FastAPI()
    app.include_router(router)
    return TestClient(app)


def _item(text: str) -> dict[str, str]:
    return {"text": text, "kind": "pre"}


@pytest.mark.parametrize(
    "override",
    [
        {"items": [_item("x")] * 151},
        {"items": [_item("x" * 100_001)]},
        {"items": [_item("x" * 100_000)] * 2 + [_item("x")]},
        {"title": "x" * 513},
        {"url": "https://example.test/".ljust(2049, "x")},
        {"url": "ftp://example.test/"},
        {"url": "https://example.test/a b"},
        {"items": []},
    ],
)
def test_preview_rejects_invalid_input(client: TestClient, override: dict[str, object]) -> None:
    response = client.post(
        "/api/imports/preview",
        json={"title": "Tutorial", "url": "https://example.test", "items": [_item("x")]} | override,
    )
    assert response.status_code == 422
    assert isinstance(response.json()["detail"], str)
    if override == {"items": []}:
        assert response.json()["detail"] == (
            "No code received. Open the tutorial and run the bookmarklet again."
        )


def test_preview_accepts_limits_and_returns_typed_blocks(client: TestClient) -> None:
    response = client.post(
        "/api/imports/preview",
        json={
            "title": "x" * 512,
            "url": "https://example.test/".ljust(2048, "x"),
            "items": [_item("x = 1".ljust(100_000))] * 2 + [_item("")] * 148,
        },
    )

    assert response.status_code == 200
    assert response.json() == {
        "blocks": [
            {"text": "x = 1", "kind": "python", "selected": True, "note": None},
            {
                "text": "x = 1",
                "kind": "python",
                "selected": False,
                "note": "repeat of the block above",
            },
        ],
    }
