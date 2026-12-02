"""Compiler diagnostics and fixed language-change notes for C and C++."""

import re

from app.models import ExecResult
from app.repair.evidence import MAX_WARNINGS, EvidenceItem, clean_diagnostic

_HEADERS = {
    function: header
    for header, functions in {
        "stdio.h": "printf scanf puts fgets",
        "stdlib.h": "malloc free exit atoi rand system",
        "string.h": "strlen strcpy strcmp memcpy memset",
        "math.h": "sqrt pow",
        "unistd.h": "sleep read write close",
    }.items()
    for function in functions.split()
}
_IMPLICIT = re.compile(
    r"error: implicit declaration of function '([A-Za-z_]\w*)'.*\[-Wimplicit-function-declaration\]"
)
_MISSING_HEADER = re.compile(
    r"fatal error: (conio\.h|windows\.h|graphics\.h|process\.h|malloc\.h): "
    r"No such file or directory",
    re.IGNORECASE,
)
_C_NOTES = (
    (
        r"error: .*type defaults to 'int'|error: .*\[-Wimplicit-int\]",
        "GCC 14 treats implicit int as an error by default. Specify a type.",
    ),
    (
        r"error: .*\[-Wint-conversion\]",
        "GCC 14 treats implicit pointer and integer conversions as errors by default. "
        "Use compatible types.",
    ),
    (
        r"error: .*\[-Wincompatible-pointer-types\]",
        "GCC 14 treats incompatible pointer types as errors by default. "
        "Use compatible pointer types.",
    ),
)
_CPP_NOTES = (
    (
        r"'auto_ptr' is not a member of 'std'",
        "C++17 removed std::auto_ptr. Use std::unique_ptr.",
    ),
    (
        r"'random_shuffle' is not a member of 'std'",
        "C++17 removed std::random_shuffle. Use std::shuffle.",
    ),
    (
        r"ISO C\+\+17 does not allow 'register' storage class specifier",
        "C++17 removed the register storage class specifier.",
    ),
)


def diagnostic_items(result: ExecResult) -> list[EvidenceItem]:
    if result.error is None:
        return []
    error = result.error
    first_line = clean_diagnostic(error.message[:4096])
    trace = clean_diagnostic(error.traceback[-4096:])[-1500:]
    content = f"{error.type}: {first_line}"
    if trace and trace != first_line:
        content += f"\n{trace}"
    return [
        EvidenceItem(
            source="error",
            title=clean_diagnostic(f"{error.type[:4096]} in the step"[:4096]),
            content=content,
        ),
        *(
            EvidenceItem(
                source="warning",
                title=clean_diagnostic(warning.category[:4096]),
                content=clean_diagnostic(warning.message[:4096]),
            )
            for warning in result.warnings[:MAX_WARNINGS]
        ),
    ]


def _known_changes(text: str, lang: str) -> list[str]:
    text = text[:4096]
    notes = []
    if (
        "implicit declaration of function 'gets'" in text
        or "'gets' was not declared in this scope" in text
    ):
        notes.append("C11 and C++14 removed gets. Use fgets.")
    if lang == "c" and (match := _IMPLICIT.search(text)) and match[1] != "gets":
        function = match[1]
        advice = (
            f"Include <{_HEADERS[function]}> for {function}."
            if function in _HEADERS
            else (f"Include the header that declares {function}, or declare it.")
        )
        notes.append(f"GCC 14 treats implicit function declarations as errors by default. {advice}")
    if match := _MISSING_HEADER.search(text):
        notes.append(f"The sandbox runs Linux. This compiler couldn't find {match[1]}.")
    notes.extend(
        note
        for pattern, note in (_C_NOTES if lang == "c" else _CPP_NOTES)
        if re.search(pattern, text)
    )
    return notes


def native_evidence(code: str, result: ExecResult, lang: str) -> list[EvidenceItem]:
    """Use the compiler's own output first, then add notes for recognised diagnostics."""
    items = diagnostic_items(result)
    if result.error is None or result.error.type != "CompileError":
        return items
    text = f"{result.error.message}\n{result.error.traceback}".replace("‘", "'").replace("’", "'")
    items.extend(
        EvidenceItem(source="known_change", title="Compiler compatibility", content=note)
        for note in _known_changes(text, lang)
    )
    return items
