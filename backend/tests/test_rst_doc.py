"""reStructuredText READMEs: routing to README.rst and parsing its code blocks."""

from pathlib import Path

import httpx
import pytest

from app.extract import extract_url, route_url
from app.extract.blocks import build_blocks
from app.extract.rst_doc import parse_rst
from app.models import StepKind

FIXTURE = Path(__file__).parent / "fixtures" / "numpy_tutorial_readme.rst"


@pytest.fixture(autouse=True)
def public_resolver(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("app.extract.fetch.resolve_host", lambda host: ["93.184.216.34"])


def test_repo_route_tries_rst_names_after_markdown() -> None:
    names = [u.rsplit("/", 1)[1] for u in route_url("https://github.com/o/r").fetch_urls]
    assert names == ["README.md", "readme.md", "Readme.md", "README.rst", "readme.rst"]


@pytest.mark.parametrize(
    "url",
    [
        "https://github.com/o/r/blob/main/docs/guide.rst",
        "https://github.com/o/r/raw/main/docs/guide.rst",
        "https://raw.githubusercontent.com/o/r/main/docs/guide.rst",
    ],
)
def test_rst_file_links_are_readmes(url: str) -> None:
    route = route_url(url)
    assert route.kind == "github_readme"
    assert route.fetch_urls[0].endswith("/o/r/main/docs/guide.rst")


def test_extract_url_falls_back_to_readme_rst() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path.endswith("/README.rst"):
            return httpx.Response(200, content=FIXTURE.read_bytes())
        return httpx.Response(404)

    extraction = extract_url(
        "https://github.com/abeatson/numpy-tutorial",
        httpx.Client(transport=httpx.MockTransport(handler)),
    )
    assert extraction.title == "NumPy Tutorial"
    assert [b.kind for b in extraction.blocks] == [
        StepKind.SHELL,
        StepKind.PYTHON,
        StepKind.PYTHON,
        StepKind.REPL,
    ]
    assert extraction.blocks[3].runnable_code == "import numpy as np\nnp.ones(2)"


def test_fixture_blocks() -> None:
    title, raws = parse_rst(FIXTURE.read_text())
    assert title == "NumPy Tutorial"
    assert [(r.hint, r.text.split("\n")[0]) for r in raws] == [
        ("bash", "pip install numpy"),
        ("python", "import numpy as np"),
        (None, "import numpy as np"),
        (None, ">>> import numpy as np"),
    ]
    assert (
        raws[1].text
        == "import numpy as np\n\na = np.arange(6).reshape(2, 3)\nfor row in a:\n    print(row)"
    )
    assert raws[2].context.endswith("Try it in a shell::")
    assert build_blocks(raws)[3].kind == StepKind.REPL


@pytest.mark.parametrize("directive", ["code", "sourcecode", "code-block"])
def test_directive_forms(directive: str) -> None:
    _, raws = parse_rst(f".. {directive}:: JavaScript\n   :caption: x\n\n   let a = 1\n")
    assert [(r.hint, r.text) for r in raws] == [("javascript", "let a = 1")]


def test_nested_indentation_and_dedent_end() -> None:
    text = "Example::\n\n    def f():\n        return 1\n\nProse.\n\n    indented\n"
    _, raws = parse_rst(text)
    assert raws[0].text == "def f():\n    return 1"
    assert len(raws) == 1


def test_block_ends_at_lower_indent_inside_list() -> None:
    text = "- item\n\n  .. code:: python\n\n     x = 1\n\n  more text\n"
    _, raws = parse_rst(text)
    assert [r.text for r in raws] == ["x = 1"]


def test_no_code_and_no_title() -> None:
    assert parse_rst("Just words.\n\nMore words:\n\nthe end\n") == (None, [])


def test_literal_marker_without_indented_block_is_ignored() -> None:
    assert parse_rst("Ends with::\nnot indented\n")[1] == []
