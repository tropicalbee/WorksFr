"""Rebuild case-study counts from validated saved showcase reports, without fetching anything."""

import argparse
import json
import re
from datetime import datetime
from pathlib import Path
from typing import Any

from app.models import CheckReport, CheckStatus

CASE_STUDIES_PATH = (
    Path(__file__).resolve().parents[2] / "frontend/public/showcase/case-studies.json"
)
_SAFE_ID = re.compile(r"[A-Za-z0-9_-]+")
_COUNTS = ("checked", "works", "broken", "fixed", "fixed_unverified", "cant_verify")


def _report(path: Path, check_id: str) -> tuple[CheckReport, float | None]:
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
        report = CheckReport.model_validate(raw)
        if report.id != check_id or report.status != CheckStatus.DONE or report.score is None:
            raise ValueError("Expected the matching finished report with a score")
        start = raw.get("started_at") or report.created_at
        finish = raw.get("finished_at")
        minutes = None
        if start and finish:
            elapsed = (
                datetime.fromisoformat(finish) - datetime.fromisoformat(start)
            ).total_seconds()
            if elapsed < 0:
                raise ValueError("Finish precedes start")
            minutes = round(elapsed / 60, 1)
        return report, minutes
    except (OSError, ValueError, TypeError) as exc:
        raise ValueError(f"Cannot rebuild check {check_id}: {type(exc).__name__}.") from None


def rebuild_case_studies(path: Path = CASE_STUDIES_PATH) -> dict[str, Any]:
    """Validate every referenced report before writing any case-study changes."""
    cases = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(cases, dict) or not isinstance(cases.get("tutorials"), list):
        raise ValueError("Case studies must contain a tutorials list")
    rows = cases["tutorials"]
    if not all(isinstance(row, dict) for row in rows):
        raise ValueError("Each tutorial must be an object")
    messages: list[str] = []
    for row in rows:
        check_id = row.get("check_id")
        if check_id is None:
            continue
        if not isinstance(check_id, str) or not _SAFE_ID.fullmatch(check_id):
            raise ValueError(f"Invalid check ID: {check_id!r}")
        report, minutes = _report(path.parent / "checks" / f"{check_id}.json", check_id)
        for field in _COUNTS:
            value = getattr(report.score, field)
            if row.get(field) != value:
                messages.append(f"{check_id}: {field} {row.get(field)!r} -> {value}")
            row[field] = value
        if minutes is None:
            messages.append(f"{check_id}: kept minutes (report has no start and finish times).")
        else:
            if row.get("minutes") != minutes:
                messages.append(f"{check_id}: minutes {row.get('minutes')!r} -> {minutes}")
            row["minutes"] = minutes

    totals = cases.setdefault("tutorial_totals", {})
    if not isinstance(totals, dict):
        raise ValueError("tutorial_totals must be an object")
    updated = {
        "count": len(rows),
        "sites": len({row["site"] for row in rows}),
        "languages": len({row["language"] for row in rows}),
        "library_breaks": sum(row.get("library_break") is True for row in rows),
        "broken_steps": sum(row.get("broken", 0) for row in rows),
        "fixed_steps": sum(row.get("fixed", 0) for row in rows),
        "fixed_unverified_steps": sum(row.get("fixed_unverified", 0) for row in rows),
        "cant_verify_steps": sum(row.get("cant_verify", 0) for row in rows),
    }
    for field, value in updated.items():
        if totals.get(field) != value:
            messages.append(f"tutorial_totals: {field} {totals.get(field)!r} -> {value}")
        totals[field] = value
    path.write_text(
        json.dumps(cases, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n"
    )
    for message in messages:
        print(message)
    return cases


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--path", type=Path, default=CASE_STUDIES_PATH)
    args = parser.parse_args(argv)
    try:
        rebuild_case_studies(args.path)
    except (OSError, ValueError) as exc:
        parser.exit(1, f"{exc}\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
