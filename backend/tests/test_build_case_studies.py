import copy
import json
from pathlib import Path
from typing import Any

import httpx
import pytest

from scripts.build_case_studies import rebuild_case_studies


def save(path: Path, value: Any) -> None:
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def fixture(tmp_path: Path) -> tuple[Path, dict[str, Any], dict[str, Any]]:
    (tmp_path / "checks").mkdir()
    row = {
        "check_id": "first",
        "title": "Saved title",
        "site": "Example",
        "language": "English",
        "url": "https://example.test",
        "reach": "10 likes",
        "checked": 99,
        "works": 99,
        "broken": 99,
        "fixed": 99,
        "fixed_unverified": 99,
        "cant_verify": 99,
        "minutes": 8.7,
        "cause": "pandas API changed",
        "cause_plain": "Changed call",
        "library_break": True,
        "hit_time_limit": False,
        "unverified_reason": "missing key",
    }
    cases = {
        "run_date": "2026-12-03",
        "versions": {"pandas": "3.1.1"},
        "tutorials": [row, {**row, "check_id": "second", "library_break": False}],
        "tutorial_totals": {
            "count": 99,
            "sites": 99,
            "languages": 99,
            "library_breaks": 99,
            "broken_steps": 99,
            "fixed_steps": 99,
            "fixed_unverified_steps": 99,
            "cant_verify_steps": 99,
        },
        "selection": "Hand-written selection",
        "agent_test": {"snippets": 20},
        "mcp_agent": {"agent": "Saved agent"},
        "featured_examples": [],
        "reach_note": "Saved reach",
    }
    report = {
        "id": "first",
        "source_kind": "paste",
        "source": "Pasted code",
        "status": "done",
        "created_at": "2026-12-03T10:00:00Z",
        "score": {
            "works": 3,
            "deprecated": 2,
            "broken": 4,
            "fixed": 1,
            "fixed_unverified": 2,
            "cant_verify": 5,
            "checked": 999,
        },
    }
    save(tmp_path / "case-studies.json", cases)
    save(tmp_path / "checks/first.json", report)
    save(tmp_path / "checks/second.json", {**report, "id": "second"})
    return tmp_path / "case-studies.json", cases, report


def test_rebuilds_scores_and_totals_preserving_authored_fields(tmp_path: Path) -> None:
    path, original, _ = fixture(tmp_path)
    rebuild_case_studies(path)
    result = json.loads(path.read_text(encoding="utf-8"))
    assert result["tutorial_totals"] == {
        "count": 2,
        "sites": 1,
        "languages": 1,
        "library_breaks": 1,
        "broken_steps": 8,
        "fixed_steps": 2,
        "fixed_unverified_steps": 4,
        "cant_verify_steps": 10,
    }
    expected = copy.deepcopy(original)
    expected["tutorial_totals"] = result["tutorial_totals"]
    for row in expected["tutorials"]:
        row.update(checked=9, works=3, broken=4, fixed=1, fixed_unverified=2, cant_verify=5)
    assert result == expected
    assert list(result) == list(original)
    assert list(result["tutorials"][0]) == list(original["tutorials"][0])
    assert path.read_bytes().endswith(b"\n")


def test_keeps_minutes_without_finish_time_and_recomputes_with_both_times(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    path, _, report = fixture(tmp_path)
    save(tmp_path / "checks/first.json", {**report, "finished_at": "2026-12-03T10:02:30Z"})
    rebuild_case_studies(path)
    rows = json.loads(path.read_text(encoding="utf-8"))["tutorials"]
    assert [row["minutes"] for row in rows] == [2.5, 8.7]
    assert "second: kept minutes" in capsys.readouterr().out


@pytest.mark.parametrize(
    "failure", ["missing", "invalid_json", "invalid_model", "wrong_id", "no_score"]
)
def test_invalid_report_names_id_and_writes_nothing(tmp_path: Path, failure: str) -> None:
    path, original, report = fixture(tmp_path)
    bad_id = "absent" if failure == "missing" else "second"
    original["tutorials"][1]["check_id"] = bad_id
    save(path, original)
    if failure == "invalid_json":
        (tmp_path / "checks/second.json").write_text("{", encoding="utf-8")
    elif failure == "invalid_model":
        save(tmp_path / "checks/second.json", {**report, "id": "second", "score": {"works": "bad"}})
    elif failure == "wrong_id":
        save(tmp_path / "checks/second.json", report)
    elif failure == "no_score":
        save(tmp_path / "checks/second.json", {**report, "id": "second", "score": None})
    before = path.read_bytes()
    with pytest.raises(ValueError, match=bad_id):
        rebuild_case_studies(path)
    assert path.read_bytes() == before


def test_rejects_unsafe_check_ids_before_reading_report(tmp_path: Path) -> None:
    path, original, _ = fixture(tmp_path)
    original["tutorials"][0]["check_id"] = "../outside"
    save(path, original)
    before = path.read_bytes()
    with pytest.raises(ValueError, match="Invalid check ID"):
        rebuild_case_studies(path)
    assert path.read_bytes() == before


def test_export_command_rebuilds_cases_after_export(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from scripts import export_showcase

    path, _, report = fixture(tmp_path)
    monkeypatch.setattr(export_showcase, "OUTPUT_DIR", tmp_path)
    client = httpx.Client(
        base_url="http://test",
        transport=httpx.MockTransport(lambda _: httpx.Response(200, json=report)),
    )
    monkeypatch.setattr(export_showcase.httpx, "Client", lambda **kwargs: client)
    assert export_showcase.main(["first"]) == 0
    assert (tmp_path / "index.json").exists()
    assert json.loads(path.read_text(encoding="utf-8"))["tutorial_totals"]["fixed_steps"] == 2
