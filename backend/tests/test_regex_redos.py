import subprocess
import sys

import pytest

CASES = {
    "path": "from app.repair.evidence import clean_diagnostic; clean_diagnostic('/'*45+' ')",
    "secret": (
        "from app.extract.video import redact_code; redact_code('a = ' + chr(34) + chr(92)*40)"
    ),
    "js": (
        "from app.extract.blocks import has_js_markers; has_js_markers('function'+' '*100000+'x')"
    ),
    "comment": "from app.extract.blocks import has_jsx_tags; has_jsx_tags('/* '*50000)",
    "fence": (
        "from app.extract.markdown_doc import parse_markdown; parse_markdown('```'+' '*1600+'`')"
    ),
    "heading": (
        "from app.extract.markdown_doc import parse_markdown; parse_markdown('# a'+' '*16000+'b')"
    ),
    "link": "from app.extract.markdown_doc import parse_markdown; parse_markdown('['*16000)",
    "pins": (
        "from app.pins import _output_versions; "
        "_output_versions('Requirement already satisfied: a in x'+' '*100000+'z')"
    ),
    "path_label": (
        "from app.labels import _is_relative_missing_file; "
        "_is_relative_missing_file(\": '\"*8000+'x')"
    ),
    "declaration": (
        "from app.labels import declared_names; "
        "from app.models import StepKind; declared_names('var['*8000, StepKind.JAVASCRIPT)"
    ),
    "non_code": (
        "from app.repair.evidence_node import _NON_CODE; list(_NON_CODE.finditer('/* '*50000))"
    ),
    "import": (
        "from app.extract.libs import _IMPORT_LINE; list(_IMPORT_LINE.finditer((' \\n'*50000)+'x'))"
    ),
    "implicit": (
        "from app.repair.evidence_native import _known_changes; "
        "_known_changes(\"error: implicit declaration of function 'foo'\"*8000, 'c')"
    ),
    "notes": (
        "from app.repair.evidence_native import _known_changes; _known_changes('error: '*8000, 'c')"
    ),
}


@pytest.mark.parametrize("case", CASES)
def test_hostile_input_finishes_quickly(case: str) -> None:
    setup, call = CASES[case].rsplit("; ", 1)
    script = (
        setup
        + "; import time; start=time.perf_counter(); "
        + call
        + "; print(time.perf_counter()-start)"
    )
    try:
        result = subprocess.run(
            [sys.executable, "-c", script], capture_output=True, text=True, timeout=15, check=True
        )
    except subprocess.TimeoutExpired:
        pytest.fail(f"{case} exceeded 15 seconds")
    assert float(result.stdout.strip()) < 1


def test_long_markdown_line_is_skipped() -> None:
    from app.extract.markdown_doc import parse_markdown

    title, blocks = parse_markdown("# " + "a" * 3000 + "\n# Short")
    assert title == "Short"
    assert blocks == []


def test_large_block_is_other() -> None:
    from app.extract.blocks import classify
    from app.models import StepKind

    assert classify("x" * 65537, "js").kind == StepKind.OTHER


def test_diagnostic_field_is_capped_before_cleaning(monkeypatch: pytest.MonkeyPatch) -> None:
    from app.models import ErrorInfo, ExecResult
    from app.repair import evidence_native

    seen: list[int] = []

    def clean(text: str) -> str:
        seen.append(len(text))
        return text

    monkeypatch.setattr(evidence_native, "clean_diagnostic", clean)
    result = ExecResult(
        id="test", status="error", error=ErrorInfo(type="Error", message="x", traceback="x" * 10000)
    )
    evidence_native.diagnostic_items(result)
    assert max(seen) <= 4096


def test_normal_diagnostics_and_pip_output() -> None:
    from app.labels import _is_relative_missing_file
    from app.pins import _output_versions
    from app.repair.evidence import clean_diagnostic

    assert clean_diagnostic("/tmp//foo.py") == "foo.py"
    assert not _is_relative_missing_file(": '/tmp/: 'file'")
    assert _output_versions("Requirement already satisfied: pandas in /a(b)\t(2.1.0)") == [
        ("pandas", "2.1.0")
    ]


def test_multiline_js_destructuring_declares_names() -> None:
    from app.labels import declared_names
    from app.models import StepKind

    assert declared_names("const {\n  a,\n  b\n} = obj", StepKind.JAVASCRIPT) == {"a", "b"}
