from pathlib import Path

import pytest

from app.models import ErrorInfo, ExecResult, WarningInfo
from app.repair.evidence_native import native_evidence

FIXTURES = Path(__file__).parent / "fixtures" / "evidence"


@pytest.mark.parametrize(
    ("sample", "lang", "note"),
    [
        ("gcc_gets_c", "c", "C11 and C++14 removed gets. Use fgets."),
        ("gcc_conio_header", "c", "The sandbox runs Linux. This compiler couldn't find conio.h."),
        ("gxx_auto_ptr", "cpp", "C++17 removed std::auto_ptr. Use std::unique_ptr."),
        ("gxx_random_shuffle", "cpp", "C++17 removed std::random_shuffle. Use std::shuffle."),
        ("gxx_register", "cpp", "C++17 removed the register storage class specifier."),
        (
            "gcc_implicit_int",
            "c",
            "GCC 14 treats implicit int as an error by default. Specify a type.",
        ),
        (
            "gcc_int_conversion",
            "c",
            "GCC 14 treats implicit pointer and integer conversions as errors by default. "
            "Use compatible types.",
        ),
        (
            "gcc_pointer_types",
            "c",
            "GCC 14 treats incompatible pointer types as errors by default. "
            "Use compatible pointer types.",
        ),
    ],
)
def test_native_recognisers(sample, lang, note):
    trace = (FIXTURES / f"{sample}.stderr.txt").read_text(encoding="utf-8")
    error = ErrorInfo(type="CompileError", message=trace.splitlines()[0], traceback=trace)
    items = native_evidence("", ExecResult(id="s", status="error", error=error), lang)
    assert [item.content for item in items if item.source == "known_change"] == [note]


@pytest.mark.parametrize(
    ("function", "header"), [("printf", "stdio.h"), ("malloc", "stdlib.h"), ("strlen", "string.h")]
)
def test_implicit_declaration(function, header):
    trace = (
        (FIXTURES / "gcc_implicit_declaration.stderr.txt")
        .read_text(encoding="utf-8")
        .replace("printf", function)
    )
    error = ErrorInfo(type="CompileError", message=trace.splitlines()[0], traceback=trace)
    items = native_evidence("", ExecResult(id="s", status="error", error=error), "c")
    assert items[-1].content == (
        f"GCC 14 treats implicit function declarations as errors by default. Include <{header}> "
        f"for {function}."
    )


def test_native_paths_and_warning_cap():
    trace = (FIXTURES / "gcc_long_path.stderr.txt").read_text(encoding="utf-8")
    error = ErrorInfo(type="CompileError", message=trace.splitlines()[0], traceback=trace)
    result = ExecResult(
        id="s",
        status="error",
        error=error,
        warnings=[WarningInfo(category="CompilerWarning", message="warning")] * 8,
    )
    items = native_evidence("", result, "c")
    assert [item.source for item in items] == ["error", *["warning"] * 5]
    assert "step.c:10:5: error:" in items[0].content
    assert "/work/" not in items[0].content
