import json
from datetime import date
from pathlib import Path
from typing import Any

import httpx
import pytest

from app.llm import LLMUnavailableError
from app.llm.client import LLMResult
from app.models import CheckReport, Environment, ErrorInfo, ExecResult, RepairProposal, StepKind
from app.sandbox.interface import SandboxError
from scripts import bench_baseline
from scripts.bench_baseline import collect_reports, render_summary, run_benchmark, write_summary

FIXTURES = Path(__file__).parent / "fixtures" / "bench_baseline"
TUTORIALS = FIXTURES / "tutorials.json"
REPORTS = FIXTURES / "reports"
TODAY = date(2026, 12, 18)
PATCHES = {
    "df = pd.DataFrame()\ndf.append(1)": "good_df()",
    "x = old_api()": "BAD_x()",
    "y = gone()": "good_y()",
    "z = bad()": "z = bad()",
    "w = bad2()": "try:\n    w = bad2()\nexcept Exception:\n    pass",
    "const _ = require('lodash'); _.old()": "good_js()",
}


class FakeLLM:
    def __init__(self, patches: dict[str, str] | None = None) -> None:
        self.patches = PATCHES if patches is None else patches
        self.calls: list[list[dict[str, str]]] = []

    def complete_json(
        self, messages: list[dict[str, str]], schema: type[RepairProposal]
    ) -> LLMResult[RepairProposal]:
        self.calls.append(messages)
        code = json.loads(messages[1]["content"])["code"]
        if code not in self.patches:
            raise LLMUnavailableError(["fake: down"])
        proposal = RepairProposal(patched_code=self.patches[code], explanation="x")
        return LLMResult(value=proposal, provider="fakeprov")


class FakeSandbox:
    def __init__(self, events: list[tuple[Any, ...]], fail_start: bool = False) -> None:
        self.events = events
        self.fail_start = fail_start

    def start(self, packages: list[str], npm_packages: list[str] | None = None) -> Environment:
        self.events.append(("start", packages, npm_packages))
        if self.fail_start:
            raise SandboxError("no docker")
        return Environment(versions={"pandas": "3.1.2"})

    def restart(self, replay: list[tuple[StepKind, str]]) -> None:
        self.events.append(("restart", replay))

    def exec(self, step_id: str, code: str, *, lang: str = "python") -> ExecResult:
        self.events.append(("exec", code, lang))
        if code.startswith("BAD"):
            error = ErrorInfo(type="NameError", message="name 'x' is not defined")
            return ExecResult(id=step_id, status="error", error=error)
        return ExecResult(id=step_id, status="ok")

    def close(self) -> None:
        self.events.append(("close",))


def run(
    tmp_path: Path, llm: FakeLLM | None = None, *, fail_start: bool = False, **kwargs: Any
) -> tuple[dict[str, Any], list[tuple[Any, ...]], FakeLLM]:
    events: list[tuple[Any, ...]] = []
    llm = llm or FakeLLM()
    results = run_benchmark(
        TUTORIALS,
        REPORTS,
        tmp_path,
        llm,
        lambda check_id: FakeSandbox(events, fail_start),
        today=TODAY,
        echo=lambda _text: None,
        **kwargs,
    )
    assert results is not None
    return results, events, llm


def by_idx(results: dict[str, Any], check_id: str = "aaaa") -> dict[int, dict[str, Any]]:
    return {s["idx"]: s for s in results["steps"] if s["check_id"] == check_id}


def test_prompt_holds_only_code_and_error(tmp_path: Path) -> None:
    _, _, llm = run(tmp_path)
    assert len(llm.calls) == 6
    first = llm.calls[0]
    assert [m["role"] for m in first] == ["system", "user"]
    assert first[0]["content"].startswith("Fix this Python code so it runs.")
    assert json.loads(first[1]["content"]) == {
        "code": "df = pd.DataFrame()\ndf.append(1)",
        "error": "AttributeError: 'DataFrame' object has no attribute 'append'",
    }
    text = json.dumps(llm.calls)
    for leftover in ("3.1.1", "Tutorial A", "import pandas as pd", "evidence"):
        assert leftover not in text
    # An error with no saved ErrorInfo falls back to the step reason.
    assert json.loads(llm.calls[1][1]["content"])["error"] == "NameError: old_api"


def test_clean_failed_and_skipped_status(tmp_path: Path) -> None:
    results, _, _ = run(tmp_path)
    steps = by_idx(results)
    assert steps[1]["baseline_status"] == "clean"
    assert steps[2]["baseline_status"] == "failed"
    assert "NameError" in steps[2]["baseline_error"]
    assert steps[3]["baseline_status"] == "clean"
    assert steps[4]["baseline_status"] == "skipped"
    assert steps[4]["baseline_error"] == "not a runnable language"
    assert 0 not in steps


def test_rejected_patches_fail_without_running(tmp_path: Path) -> None:
    results, events, _ = run(tmp_path)
    steps = by_idx(results)
    assert steps[5]["baseline_status"] == "failed"
    assert steps[5]["baseline_error"] == (
        "patch rejected: identical to original or an earlier attempt"
    )
    assert steps[6]["baseline_error"] == "patch rejected: broad exception handler ignores errors"
    executed = [e[1] for e in events if e[0] == "exec"]
    assert PATCHES["z = bad()"] not in executed
    assert PATCHES["w = bad2()"] not in executed


def test_javascript_step_runs_with_npm_packages_and_language(tmp_path: Path) -> None:
    results, events, llm = run(tmp_path, only=["bbbb"])
    step = by_idx(results, "bbbb")[0]
    assert (step["baseline_status"], step["language"]) == ("clean", "javascript")
    assert llm.calls[0][0]["content"].startswith("Fix this JavaScript code so it runs.")
    assert events[0] == ("start", [], ["lodash"])
    assert events[-2] == ("exec", "good_js()", "javascript")


def test_worksfr_side_from_saved_report(tmp_path: Path) -> None:
    steps = by_idx(run(tmp_path)[0])
    assert (steps[1]["worksfr_verdict"], steps[1]["worksfr_attempt"]) == ("fixed", 1)
    assert (steps[2]["worksfr_verdict"], steps[2]["worksfr_attempt"]) == ("fixed", 2)
    assert (steps[3]["worksfr_verdict"], steps[3]["worksfr_attempt"]) == ("failed", None)


def test_llm_error_is_recorded_and_run_continues(tmp_path: Path) -> None:
    llm = FakeLLM(
        {"x = old_api()": "good_x()", "const _ = require('lodash'); _.old()": "good_js()"}
    )
    results, _, _ = run(tmp_path, llm)
    steps = by_idx(results)
    assert steps[1]["baseline_status"] == "llm_error"
    assert steps[2]["baseline_status"] == "clean"
    assert by_idx(results, "bbbb")[0]["baseline_status"] == "clean"


def test_earlier_steps_replayed_in_order_before_patch(tmp_path: Path) -> None:
    _, events, _ = run(tmp_path, only=["aaaa"])
    steps = [e for e in events if e[0] in ("restart", "exec")]
    assert steps[0] == ("restart", [(StepKind.PYTHON, "import pandas as pd")])
    assert steps[1] == ("exec", "good_df()", "python")
    # Step 3 replays the works step, then the accepted fixes of steps 1 and 2.
    assert steps[4] == (
        "restart",
        [
            (StepKind.PYTHON, "import pandas as pd"),
            (StepKind.PYTHON, "df = pd.concat([])"),
            (StepKind.PYTHON, "x = new_api()"),
        ],
    )
    assert steps[5] == ("exec", "good_y()", "python")
    assert events[0] == ("start", ["pandas"], [])


def test_one_sandbox_per_tutorial_and_always_closed(tmp_path: Path) -> None:
    _, events, _ = run(tmp_path)
    assert [e[0] for e in events].count("start") == 2
    assert [e[0] for e in events].count("close") == 2


def test_sandbox_closed_when_exec_raises(tmp_path: Path) -> None:
    events: list[tuple[Any, ...]] = []

    class Exploding(FakeSandbox):
        def exec(self, step_id: str, code: str, *, lang: str = "python") -> ExecResult:
            raise RuntimeError("boom")

    with pytest.raises(RuntimeError):
        run_benchmark(
            TUTORIALS,
            REPORTS,
            tmp_path,
            FakeLLM(),
            lambda _id: Exploding(events),
            only=["aaaa"],
            echo=lambda _text: None,
        )
    assert events[-1] == ("close",)


def test_sandbox_error_retries_once_then_is_left_out(tmp_path: Path) -> None:
    results, events, _ = run(tmp_path, fail_start=True, only=["bbbb"])
    step = by_idx(results, "bbbb")[0]
    assert step["baseline_status"] == "sandbox_error"
    assert step["baseline_error"] == "sandbox error: no docker"
    assert [e[0] for e in events].count("start") == 2
    assert [e[0] for e in events].count("close") == 2
    text = render_summary(results)
    assert "| Plain LLM (one shot, code + error) | 0 of 0 | n/a |" in text
    assert "1 steps hit a sandbox error and are left out of both rows:" in text
    assert "- Tutorial B, step 0: sandbox error: no docker" in text


def test_sandbox_error_recovers_on_a_fresh_sandbox(tmp_path: Path) -> None:
    events: list[tuple[Any, ...]] = []
    made: list[FakeSandbox] = []

    def factory(_check_id: str) -> FakeSandbox:
        made.append(FakeSandbox(events, fail_start=not made))
        return made[-1]

    results = run_benchmark(
        TUTORIALS, REPORTS, tmp_path, FakeLLM(), factory, only=["bbbb"], echo=lambda _text: None
    )
    assert results is not None
    assert by_idx(results, "bbbb")[0]["baseline_status"] == "clean"
    assert len(made) == 2


def test_results_json_shape_and_no_report_entry(tmp_path: Path) -> None:
    run(tmp_path, only=["aaaa"])
    data = json.loads((tmp_path / "results.json").read_text(encoding="utf-8"))
    assert set(data) == {"run_date", "providers", "tutorials", "no_report", "steps"}
    assert data["run_date"] == "2026-12-18"
    assert data["providers"] == ["fakeprov"]
    assert data["tutorials"][0]["versions"] == {"pandas": "3.1.1"}
    assert data["no_report"] == [
        {"rank": 3, "url": "https://c.example/none", "language": "c", "error": "no saved report"}
    ]
    assert set(data["steps"][0]) == {
        "check_id",
        "tutorial",
        "idx",
        "language",
        "error",
        "baseline_status",
        "baseline_code",
        "baseline_error",
        "worksfr_verdict",
        "worksfr_attempt",
    }


def test_only_limits_reports(tmp_path: Path) -> None:
    results, _, _ = run(tmp_path, only=["bbbb"])
    assert {s["check_id"] for s in results["steps"]} == {"bbbb"}


def test_dry_run_lists_steps_without_llm_or_sandbox(tmp_path: Path) -> None:
    lines: list[str] = []
    result = run_benchmark(
        TUTORIALS, REPORTS, tmp_path, None, None, dry_run=True, echo=lines.append
    )
    assert result is None
    assert lines == [
        "rank 3: no report (no saved report)",
        "aaaa step 1 (python): would run",
        "aaaa step 2 (python): would run",
        "aaaa step 3 (python): would run",
        "aaaa step 4: skipped (shell)",
        "aaaa step 5 (python): would run",
        "aaaa step 6 (python): would run",
        "bbbb step 0 (javascript): would run",
    ]
    assert not (tmp_path / "results.json").exists()


EXPECTED_SUMMARY = """# Plain LLM baseline

Run date: 2026-12-18
Provider: fakeprov

## Result

| Approach | Steps fixed | Rate |
| --- | --- | --- |
| Plain LLM (one shot, code + error) | 3 of 6 | 50% |
| WorksFr (evidence + up to 3 tries) | 3 of 6 | 50% |

1 broken steps of other kinds (shell, output, other) are left out of both rows.

## By language

| Language | Broken steps | Plain LLM clean | WorksFr fixed |
| --- | --- | --- | --- |
| python | 5 | 2 | 2 |
| javascript | 1 | 1 | 1 |

## By tutorial

| Tutorial | Broken steps | Plain LLM clean | WorksFr fixed |
| --- | --- | --- | --- |
| Tutorial A | 5 | 2 | 2 |
| Tutorial B | 1 | 1 | 1 |

## WorksFr attempts

WorksFr ran clean on attempt 1: 2, attempt 2: 1, attempt 3: 0.

## Library versions

- Tutorial A: pandas 3.1.1
- Tutorial B: lodash 4.17.21

## No report

- Rank 3 (c) https://c.example/none: no saved report

## Method

Both sides ran on the same day with the same LLM providers and the same sandbox. The tutorial list came from the pre-registered rule in bench/PROTOCOL.md, and WorksFr checked each tutorial fresh for this run. The plain LLM got one request per broken step in Python, JavaScript, TypeScript, C or C++ with only the original code and the error text: no library versions, no documentation or changelog evidence, no earlier code and no tutorial title. It had one reply and no retry. Its patch first went through the same checks the WorksFr repair loop applies before running a patch (valid syntax, not empty, not identical to the original, no error swallowing). It then ran in the same sandbox after the earlier steps of the tutorial were replayed with their final code. A fix counts only when the sandbox run finished without an error, judged by the same function the repair loop uses. One check is left out: the repair loop also requires a patch to keep the names on the failing line, which needs the live step, so the plain LLM is judged slightly more leniently than WorksFr.
"""  # noqa: E501


def test_summary_text_is_exact(tmp_path: Path) -> None:
    results, _, _ = run(tmp_path)
    assert render_summary(results) == EXPECTED_SUMMARY


def test_summary_command_touches_no_network(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    run(tmp_path)

    def refuse(*_args: Any, **_kwargs: Any) -> httpx.Response:
        raise AssertionError("network used")

    monkeypatch.setattr(httpx.Client, "send", refuse)
    monkeypatch.setattr(httpx.AsyncClient, "send", refuse)
    monkeypatch.setattr(bench_baseline, "OUTPUT_DIR", tmp_path)
    assert bench_baseline.main(["summary"]) == 0
    assert (tmp_path / "SUMMARY.md").read_text(encoding="utf-8") == EXPECTED_SUMMARY
    assert "Plain LLM baseline" in capsys.readouterr().out
    write_summary(tmp_path, echo=lambda _text: None)


ENTRIES = [
    {"url": "https://ok.example/a", "language": "python", "query": "q1", "rank": 1},
    {"url": "https://reject.example/b", "language": "c", "query": "q2", "rank": 2},
    {"url": "https://fail.example/c", "language": "python", "query": "q3", "rank": 3},
    {"url": "https://slow.example/d", "language": "python", "query": "q4", "rank": 4},
]


def fake_api(seen: list[httpx.Request]) -> httpx.MockTransport:
    def handle(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        if request.method == "POST":
            url = json.loads(request.content)["url"]
            if "reject" in url:
                return httpx.Response(422, json={"detail": "bad url"})
            return httpx.Response(200, json={"check_id": url.split("//")[1].split(".")[0]})
        check_id = request.url.path.rsplit("/", 1)[-1]
        status = {"ok": "done", "fail": "failed", "slow": "running"}[check_id]
        report = {"id": check_id, "status": status, "error": "boom" if status == "failed" else None}
        return httpx.Response(200, json=report)

    return httpx.MockTransport(handle)


def test_worksfr_command_saves_every_entry_in_order(tmp_path: Path) -> None:
    seen: list[httpx.Request] = []
    now = [0.0]
    lines: list[str] = []
    with httpx.Client(base_url="http://api", transport=fake_api(seen)) as client:
        collect_reports(
            ENTRIES,
            tmp_path,
            client,
            timeout_minutes=1,
            sleep=lambda seconds: now.__setitem__(0, now[0] + seconds),
            clock=lambda: now[0],
            echo=lines.append,
        )
    posts = [json.loads(r.content)["url"] for r in seen if r.method == "POST"]
    assert posts == [e["url"] for e in ENTRIES]
    saved = {
        p.name: json.loads(p.read_text(encoding="utf-8")) for p in sorted(tmp_path.glob("*.json"))
    }
    assert list(saved) == [
        "001-ok-example-a.json",
        "002-reject-example-b.json",
        "003-fail-example-c.json",
        "004-slow-example-d.json",
    ]
    ok, rejected, failed, slow = saved.values()
    assert ok["error"] is None and ok["report"]["status"] == "done"
    assert rejected["error"].startswith("submit rejected: HTTP 422") and rejected["report"] is None
    assert failed["error"] == "check failed: boom" and failed["report"]["status"] == "failed"
    assert slow["error"] == "timeout" and slow["seconds"] >= 60
    assert (ok["url"], ok["language"], ok["query"], ok["rank"]) == (
        "https://ok.example/a",
        "python",
        "q1",
        1,
    )
    assert lines[0] == "rank 1: done"


def test_worksfr_command_sends_token_only_when_set(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    seen: list[httpx.Request] = []
    clients: list[dict[str, Any]] = []
    real_client = httpx.Client

    def make_client(**kwargs: Any) -> httpx.Client:
        clients.append(kwargs)
        return real_client(transport=fake_api(seen), **kwargs)

    monkeypatch.setattr(bench_baseline.httpx, "Client", make_client)
    monkeypatch.setattr(bench_baseline, "REPORTS_DIR", tmp_path)
    tutorials = tmp_path / "tutorials.json"
    tutorials.write_text(json.dumps(ENTRIES[:1]), encoding="utf-8")
    monkeypatch.setattr(bench_baseline, "TUTORIALS_PATH", tutorials)
    monkeypatch.delenv("API_TOKEN", raising=False)
    assert bench_baseline.main(["worksfr"]) == 0
    assert clients[-1]["headers"] is None
    assert "authorization" not in seen[-1].headers
    monkeypatch.setenv("API_TOKEN", "secret-token")
    assert bench_baseline.main(["worksfr"]) == 0
    assert clients[-1]["headers"] == {"Authorization": "Bearer secret-token"}
    assert "secret-token" not in (tmp_path / "001-ok-example-a.json").read_text(encoding="utf-8")


def test_packages_strip_size_note_from_failed_packages() -> None:
    saved = json.loads((REPORTS / "001-a-example-py.json").read_text(encoding="utf-8"))
    report = CheckReport.model_validate(
        saved["report"]
        | {"failed_packages": ["torch (800 MB, too large for the sandbox)", "mylocal"]}
    )
    assert bench_baseline._packages(report) == (["pandas", "torch", "mylocal"], [])


def retry_api(errors: list[str], posts: list[str]) -> httpx.MockTransport:
    """Each submit gets the next scripted outcome: an error text, or "" for a done check."""

    def handle(request: httpx.Request) -> httpx.Response:
        if request.method == "POST":
            posts.append(json.loads(request.content)["url"])
            return httpx.Response(200, json={"check_id": f"c{len(posts)}"})
        error = errors[int(request.url.path.rsplit("/", 1)[-1][1:]) - 1]
        report = {"id": "c", "status": "failed" if error else "done", "error": error or None}
        return httpx.Response(200, json=report)

    return httpx.MockTransport(handle)


@pytest.mark.parametrize(
    ("errors", "submits", "error", "retried"),
    [
        (["The sandbox couldn't start. See the log.", ""], 2, None, True),
        (["The sandbox couldn't start.", "The sandbox couldn't start."], 2, True, True),
        (["This site blocks automated reading."], 1, True, False),
    ],
)
def test_worksfr_command_retries_only_sandbox_start_failures(
    tmp_path: Path, errors: list[str], submits: int, error: bool | None, retried: bool
) -> None:
    posts: list[str] = []
    lines: list[str] = []
    with httpx.Client(base_url="http://api", transport=retry_api(errors, posts)) as client:
        collect_reports(ENTRIES[:1], tmp_path, client, echo=lines.append)
    saved = json.loads((tmp_path / "001-ok-example-a.json").read_text(encoding="utf-8"))
    assert len(posts) == submits
    assert saved["retried"] is retried
    assert (saved["error"] is not None) is bool(error)
    assert ("rank 1: retried after sandbox start failure" in lines) is retried


REPL_BROKEN = ">>> x = old_api()\n>>> print(x)\n3"


def repl_fixture(tmp_path: Path, count: int = 1) -> tuple[Path, Path]:
    """Tutorials whose reports hold a works REPL step then a broken REPL step."""
    saved = json.loads((REPORTS / "001-a-example-py.json").read_text(encoding="utf-8"))
    reports = tmp_path / "reports"
    reports.mkdir()
    entries = []
    for n in range(count):
        entry = {"url": f"https://r{n}.example/repl", "language": "python", "query": "q", "rank": n}
        entries.append(entry)
        step = saved["report"]["steps"][1]
        works = step | {"idx": 1, "kind": "repl", "label": "works", "verdict": None}
        works |= {"original_code": ">>> a = 1\n>>> a\n1", "final_code": ">>> a = 1\n>>> a\n1"}
        broken = step | {"idx": 2, "kind": "repl", "label": "broken", "repair_attempts": []}
        broken |= {"original_code": REPL_BROKEN, "final_code": REPL_BROKEN, "verdict": "failed"}
        report = saved["report"] | {"id": f"r{n}", "steps": [works, broken]}
        path = bench_baseline.report_path(reports, entry)
        path.write_text(json.dumps(saved | entry | {"report": report}), encoding="utf-8")
    tutorials = tmp_path / "tutorials.json"
    tutorials.write_text(json.dumps(entries), encoding="utf-8")
    return tutorials, reports


def run_repl(tmp_path: Path, count: int = 1, **kwargs: Any) -> tuple[dict[str, Any], list[Any]]:
    tutorials, reports = repl_fixture(tmp_path, count)
    events: list[tuple[Any, ...]] = []
    llm = FakeLLM({"x = old_api()\nprint(x)": "good_x()"})
    results = run_benchmark(
        tutorials,
        reports,
        tmp_path / "out",
        llm,
        lambda _id: FakeSandbox(events),
        echo=lambda _text: None,
        **kwargs,
    )
    assert results is not None
    return results, [events, llm]


def test_repl_step_runs_as_python_with_stripped_code(tmp_path: Path) -> None:
    results, (events, llm) = run_repl(tmp_path)
    step = by_idx(results, "r0")[2]
    assert step["baseline_status"] == "clean"
    assert step["language"] == "repl"
    assert llm.calls[0][0]["content"].startswith("Fix this Python code so it runs.")
    assert json.loads(llm.calls[0][1]["content"])["code"] == "x = old_api()\nprint(x)"
    # The earlier REPL step is replayed without prompts or output, still as a repl step.
    assert ("restart", [(StepKind.REPL, "a = 1\na")]) in events
    assert ("exec", "good_x()", "python") in events


def test_run_writes_results_after_each_tutorial_and_resumes(tmp_path: Path) -> None:
    first, _ = run_repl(tmp_path, 2, only=["r0"])
    assert {t["check_id"] for t in first["tutorials"]} == {"r0"}
    kept = json.loads((tmp_path / "out" / "results.json").read_text(encoding="utf-8"))
    kept["steps"][0]["baseline_status"] = "kept-marker"
    (tmp_path / "out" / "results.json").write_text(json.dumps(kept), encoding="utf-8")
    again = run_benchmark(
        tmp_path / "tutorials.json",
        tmp_path / "reports",
        tmp_path / "out",
        FakeLLM({"x = old_api()\nprint(x)": "good_x()"}),
        lambda _id: FakeSandbox([]),
        resume=True,
        echo=lambda _text: None,
    )
    assert again is not None
    assert [t["check_id"] for t in again["tutorials"]] == ["r0", "r1"]
    assert [s["baseline_status"] for s in again["steps"]] == ["kept-marker", "clean"]
    assert again["providers"] == ["fakeprov"]


def test_results_survive_a_crash_in_the_second_tutorial(tmp_path: Path) -> None:
    tutorials, reports = repl_fixture(tmp_path, 2)

    class Boom(FakeLLM):
        def complete_json(self, messages: list[dict[str, str]], schema: Any) -> Any:
            if self.calls:
                raise KeyboardInterrupt
            return super().complete_json(messages, schema)

    with pytest.raises(KeyboardInterrupt):
        run_benchmark(
            tutorials,
            reports,
            tmp_path / "out",
            Boom({"x = old_api()\nprint(x)": "good_x()"}),
            lambda _id: FakeSandbox([]),
            echo=lambda _text: None,
        )
    saved = json.loads((tmp_path / "out" / "results.json").read_text(encoding="utf-8"))
    assert [t["check_id"] for t in saved["tutorials"]] == ["r0"]
    assert len(saved["steps"]) == 1


def test_worksfr_command_rank_filters(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    posts: list[str] = []
    real_client = httpx.Client
    monkeypatch.setattr(
        bench_baseline.httpx,
        "Client",
        lambda **kw: real_client(transport=retry_api([""] * 4, posts), **kw),
    )
    monkeypatch.setattr(bench_baseline, "REPORTS_DIR", tmp_path)
    tutorials = tmp_path / "tutorials.json"
    tutorials.write_text(json.dumps(ENTRIES), encoding="utf-8")
    monkeypatch.setattr(bench_baseline, "TUTORIALS_PATH", tutorials)
    assert bench_baseline.main(["worksfr", "--rank", "2", "--rank", "4"]) == 0
    assert posts == [ENTRIES[1]["url"], ENTRIES[3]["url"]]
    posts.clear()
    assert bench_baseline.main(["worksfr", "--from-rank", "3"]) == 0
    assert posts == [ENTRIES[2]["url"], ENTRIES[3]["url"]]


def _row(idx: int, error: str, plain: str, verdict: str, attempt: int | None) -> dict[str, Any]:
    return {
        "check_id": "t1", "idx": idx, "language": "python", "error": error,
        "baseline_status": plain, "worksfr_verdict": verdict, "worksfr_attempt": attempt,
    }  # fmt: skip


def test_summary_second_table_leaves_out_outside_data_and_not_attempted() -> None:
    steps = [
        _row(1, "KeyError: 0", "clean", "fixed", 1),
        _row(2, "KeyError: 1", "failed", "fixed", 2),
        _row(3, "FileNotFoundError: data.csv", "clean", "fixed_unverified", None),
        _row(4, "urllib.error.URLError: name resolution", "failed", "fixed_unverified", None),
        _row(5, "NameError: x", "clean", "not_attempted", None),
    ]
    results = {
        "run_date": "2026-12-19", "providers": [], "no_report": [], "steps": steps,
        "tutorials": [{"check_id": "t1", "title": "T", "versions": {}}],
    }  # fmt: skip
    text = render_summary(results)
    assert "| Plain LLM (one shot, code + error) | 3 of 5 | 60% |" in text
    assert "| WorksFr (evidence + up to 3 tries) | 2 of 5 | 40% |" in text
    assert "Without steps that need outside data or were never attempted:" in text
    assert "| Plain LLM (one shot, code + error) | 1 of 2 | 50% |" in text
    assert "| WorksFr (evidence + up to 3 tries) | 2 of 2 | 100% |" in text
    assert "It leaves out 2 steps that read a data file" in text
    assert "and 1 steps WorksFr never attempted because its check ran out of time." in text
    assert "On 1 of those 2 steps the plain LLM's patch ran only" in text
    assert "WorksFr marked all 2 as fixed but unverified." in text
