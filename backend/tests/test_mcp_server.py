import asyncio
import json

import httpx
import pytest
from mcp.server.mcpserver.exceptions import ToolError, UnexpectedToolError

from app import mcp_server
from app.models import OutputMatch

REPORT_DONE = {
    "id": "abc",
    "source_kind": "url",
    "source": "https://example.com/tutorial",
    "title": "Pandas tutorial",
    "status": "done",
    "created_at": "2026-11-24T10:00:00",
    "score": {"works": 1, "broken": 1, "fixed": 1},
    "versions": {"pandas": "2.2.0"},
    "failed_packages": ["oldlib"],
    "steps": [
        {
            "idx": 1,
            "kind": "python",
            "original_code": "print(1)",
            "final_code": "print(1)",
            "label": "works",
            "reason": "Ran with no error.",
        },
        {
            "idx": 2,
            "kind": "python",
            "original_code": "df.append(x)",
            "final_code": "pd.concat([df, x])",
            "label": "broken",
            "reason": "DataFrame.append was removed.",
            "verdict": "fixed",
            "explanation": "Use concat.",
        },
    ],
}


@pytest.fixture(autouse=True)
def no_sleep(monkeypatch):
    async def instant(_seconds: float) -> None:
        return None

    monkeypatch.setattr(mcp_server, "_sleep", instant)


def use_backend(monkeypatch, handler):
    monkeypatch.setattr(mcp_server, "_transport", httpx.MockTransport(handler))


def run(coro):
    return asyncio.run(coro)


def test_check_tutorial_polls_until_done(monkeypatch):
    polls = {"n": 0}

    def handler(request: httpx.Request) -> httpx.Response:
        if request.method == "POST":
            assert request.url.path == "/api/checks"
            assert json.loads(request.content) == {"url": "https://example.com/tutorial"}
            return httpx.Response(200, json={"check_id": "abc"})
        polls["n"] += 1
        if polls["n"] < 3:
            return httpx.Response(200, json={**REPORT_DONE, "status": "running", "steps": []})
        return httpx.Response(200, json=REPORT_DONE)

    use_backend(monkeypatch, handler)
    summary = run(mcp_server.check_tutorial("https://example.com/tutorial"))
    assert polls["n"] == 3
    assert summary["status"] == "done"
    assert summary["title"] == "Pandas tutorial"
    assert summary["library_versions"] == {"pandas": "2.2.0"}
    assert summary["failed_packages"] == ["oldlib"]


def test_summary_has_fixed_code_and_no_score(monkeypatch):
    use_backend(monkeypatch, lambda request: httpx.Response(200, json=REPORT_DONE))
    summary = run(mcp_server.get_report("abc"))
    text = json.dumps(summary).lower()
    assert "score" not in text
    assert "grade" not in text
    works, broken = summary["steps"]
    assert works["label"] == "works"
    assert works["kind"] == "python"
    assert "replacement" not in works
    assert broken["step"] == 3
    assert broken["verdict"] == "fixed"
    assert broken["replacement"] == "pd.concat([df, x])"
    assert broken["reason"] == "DataFrame.append was removed."


def _summary_with_output(monkeypatch, output):
    step = {**REPORT_DONE["steps"][0]}
    if output is not None:
        step["output"] = output
    report = {**REPORT_DONE, "steps": [step]}
    use_backend(monkeypatch, lambda request: httpx.Response(200, json=report))
    return run(mcp_server.get_report("abc"))["steps"][0]


def test_step_output_included_when_present(monkeypatch):
    row = _summary_with_output(monkeypatch, "RMSE: 3.14\n")
    assert row["output"] == "RMSE: 3.14\n"


def test_step_output_omitted_when_empty(monkeypatch):
    assert "output" not in _summary_with_output(monkeypatch, "")
    assert "output" not in _summary_with_output(monkeypatch, None)


def test_step_output_truncated_past_cap(monkeypatch):
    cap = mcp_server.MAX_OUTPUT_CHARS
    row = _summary_with_output(monkeypatch, "x" * (cap + 500))
    assert row["output"] == "x" * cap + "\n... (output truncated)"
    exact = _summary_with_output(monkeypatch, "y" * cap)
    assert exact["output"] == "y" * cap


@pytest.mark.parametrize("status", list(OutputMatch))
@pytest.mark.parametrize("excess", [0, 1])
def test_summary_includes_output_comparison(
    monkeypatch: pytest.MonkeyPatch, status: OutputMatch, excess: int
) -> None:
    cap = mcp_server.MAX_OUTPUT_CHARS
    check = {"status": status, "reason": "Comparison detail.", "shown": "x" * (cap + excess)}
    step = {
        **REPORT_DONE["steps"][0],
        "output_check": {**check, "actual": "Actual output", "ignored": []},
    }
    report = {**REPORT_DONE, "steps": [step]}
    use_backend(monkeypatch, lambda request: httpx.Response(200, json=report))
    if excess:
        check["shown"] = "x" * cap + "\n... (output truncated)"
    assert run(mcp_server.get_report("abc"))["steps"][0]["output_check"] == check


@pytest.mark.parametrize(
    ("seconds", "time"),
    [(0, "0:00"), (59, "0:59"), (60, "1:00"), (3599, "59:59"), (3600, "1:00:00")],
)
def test_summary_includes_video_details(
    monkeypatch: pytest.MonkeyPatch, seconds: int, time: str
) -> None:
    step = {
        **REPORT_DONE["steps"][0],
        "video_timestamp": seconds,
        "low_confidence": True,
        "read_agreement": 1,
    }
    report = {**REPORT_DONE, "steps": [step]}
    use_backend(monkeypatch, lambda request: httpx.Response(200, json=report))
    row = run(mcp_server.get_report("abc"))["steps"][0]
    assert row["video_time"] == time
    assert row["video_seconds"] == seconds
    assert row["low_confidence"] is True
    assert row["read_agreement"] == 1


@pytest.mark.parametrize(
    "metadata",
    [
        {"published": "2025-10-01", "date_source": "page"},
        {"published_before": "2025-10-01", "date_source": "estimate"},
    ],
)
def test_summary_includes_publication_metadata(
    monkeypatch: pytest.MonkeyPatch, metadata: dict[str, str]
) -> None:
    use_backend(monkeypatch, lambda request: httpx.Response(200, json={**REPORT_DONE, **metadata}))
    summary = run(mcp_server.get_report("abc"))
    assert {key: summary[key] for key in metadata} == metadata


@pytest.mark.parametrize("explicit_nulls", [False, True])
def test_summary_omits_missing_optional_metadata(
    monkeypatch: pytest.MonkeyPatch, explicit_nulls: bool
) -> None:
    step_fields = ("kind", "output_check", "video_timestamp", "read_agreement")
    report_fields = ("published", "published_before", "date_source")
    step = {"idx": 0}
    report = {**REPORT_DONE, "steps": [step]}
    if explicit_nulls:
        step.update(dict.fromkeys(step_fields))
        step["low_confidence"] = False
        report.update(dict.fromkeys(report_fields))
    use_backend(monkeypatch, lambda request: httpx.Response(200, json=report))
    summary = run(mcp_server.get_report("abc"))
    assert set(report_fields).isdisjoint(summary)
    assert {
        "kind",
        "output_check",
        "video_time",
        "video_seconds",
        "low_confidence",
        "read_agreement",
    }.isdisjoint(summary["steps"][0])


def test_failed_check_returns_message(monkeypatch):
    failed = {**REPORT_DONE, "status": "failed", "error": "Page could not be fetched", "steps": []}
    use_backend(monkeypatch, lambda request: httpx.Response(200, json=failed))
    summary = run(mcp_server.get_report("abc"))
    assert summary["status"] == "failed"
    assert summary["error"] == "Page could not be fetched"


@pytest.mark.parametrize(
    "language", [None, "auto", "python", "javascript", "typescript", "c", "cpp"]
)
def test_check_code_posts_code_title_and_language(
    monkeypatch: pytest.MonkeyPatch, language: str | None
) -> None:
    seen = {}

    def handler(request: httpx.Request) -> httpx.Response:
        if request.method == "POST":
            seen["path"] = request.url.path
            seen["body"] = json.loads(request.content)
            return httpx.Response(200, json={"check_id": "abc"})
        return httpx.Response(200, json=REPORT_DONE)

    use_backend(monkeypatch, handler)
    arguments = {"code": "print(1)", "title": "My snippet"}
    if language is not None:
        arguments["language"] = language
    run(mcp_server.mcp.call_tool("check_code", arguments))
    assert seen["path"] == "/api/checks/code"
    assert seen["body"] == {**arguments, "language": language or "auto"}


def test_unreachable_backend_gives_clear_error(monkeypatch):
    def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("refused")

    use_backend(monkeypatch, handler)
    with pytest.raises(mcp_server.WorksFrUnavailable) as info:
        run(mcp_server.recent_checks())
    assert "isn't reachable at" in str(info.value)
    assert "uvicorn app.main:app" in str(info.value)


def test_http_error_surfaces_detail(monkeypatch):
    use_backend(
        monkeypatch, lambda request: httpx.Response(422, json={"detail": "That is not a URL"})
    )
    with pytest.raises(mcp_server.WorksFrUnavailable) as info:
        run(mcp_server.check_tutorial("nope"))
    assert "That is not a URL" in str(info.value)


def test_recent_checks_is_compact(monkeypatch):
    seen = {}

    def handler(request: httpx.Request) -> httpx.Response:
        seen["path"] = request.url.path
        return httpx.Response(200, json=[REPORT_DONE, {**REPORT_DONE, "id": "def"}])

    use_backend(monkeypatch, handler)
    rows = run(mcp_server.recent_checks(limit=1))
    assert seen["path"] == "/api/checks"
    assert rows == [
        {
            "id": "abc",
            "title": "Pandas tutorial",
            "status": "done",
            "created_at": "2026-11-24T10:00:00",
        }
    ]


def test_tools_are_registered():
    names = {tool.name for tool in run(mcp_server.mcp.list_tools())}
    assert names == {"start_check", "check_tutorial", "check_code", "get_report", "recent_checks"}


def test_replacement_tool_descriptions_include_sandbox_note() -> None:
    descriptions = {tool.name: tool.description for tool in run(mcp_server.mcp.list_tools())}
    for name in ("check_tutorial", "check_code", "get_report"):
        assert "A fix counts only because it ran in the sandbox." in descriptions[name]
        assert "Read the output before you run the code." in descriptions[name]
        assert "There is no score or grade." in descriptions[name]
        assert "output_check" in descriptions[name]


def test_unreachable_backend_message_reaches_the_client(monkeypatch):
    def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("refused")

    use_backend(monkeypatch, handler)
    with pytest.raises(ToolError) as info:
        run(mcp_server.mcp.call_tool("recent_checks", {}))
    assert not isinstance(info.value, UnexpectedToolError)
    assert "isn't reachable" in str(info.value)


@pytest.mark.parametrize("code", [None, "needs_api_key", "other"])
def test_summary_includes_reason_code_only_when_set(
    monkeypatch: pytest.MonkeyPatch, code: str | None
) -> None:
    step = {**REPORT_DONE["steps"][0], "label": "cant_verify", "reason_code": code}
    use_backend(
        monkeypatch, lambda request: httpx.Response(200, json={**REPORT_DONE, "steps": [step]})
    )
    row = run(mcp_server.get_report("abc"))["steps"][0]
    if code is None:
        assert "reason_code" not in row
    else:
        assert row["reason_code"] == code


def test_reason_code_help_lists_all_codes() -> None:
    from app.models import CantVerifyCode

    for code in CantVerifyCode:
        assert code.value in mcp_server.LABEL_HELP


def test_start_check_posts_url_without_waiting(monkeypatch: pytest.MonkeyPatch) -> None:
    requests: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        requests.append(request)
        assert request.method == "POST"
        assert request.url.path == "/api/checks"
        assert json.loads(request.content) == {"url": "https://example.com/tutorial"}
        return httpx.Response(200, json={"check_id": "new-url"})

    use_backend(monkeypatch, handler)
    reply = run(mcp_server.start_check(url="https://example.com/tutorial"))
    assert reply == {"check_id": "new-url", "status": "running", "poll_after_seconds": 10}
    assert len(requests) == 1


@pytest.mark.parametrize("language", ["auto", "python", "javascript", "typescript", "c", "cpp"])
def test_start_check_posts_code_with_language_without_waiting(
    monkeypatch: pytest.MonkeyPatch, language: str
) -> None:
    requests: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        requests.append(request)
        assert request.method == "POST"
        assert request.url.path == "/api/checks/code"
        assert json.loads(request.content) == {
            "code": "print(1)",
            "title": "Snippet",
            "language": language,
        }
        return httpx.Response(200, json={"check_id": "new-code"})

    use_backend(monkeypatch, handler)
    reply = run(mcp_server.start_check(code="print(1)", title="Snippet", language=language))
    assert reply == {"check_id": "new-code", "status": "running", "poll_after_seconds": 10}
    assert len(requests) == 1


@pytest.mark.parametrize(
    "arguments",
    [{"url": "https://example.com/tutorial", "code": "print(1)"}, {}],
)
def test_start_check_requires_exactly_one_input(
    monkeypatch: pytest.MonkeyPatch, arguments: dict[str, str]
) -> None:
    requests: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        requests.append(request)
        return httpx.Response(200, json={"check_id": "invalid"})

    use_backend(monkeypatch, handler)
    with pytest.raises(mcp_server.WorksFrUnavailable) as error:
        run(mcp_server.start_check(**arguments))
    assert "exactly one" in str(error.value).lower()
    assert "url" in str(error.value).lower() and "code" in str(error.value).lower()
    assert requests == []


def test_get_report_returns_partial_steps_and_poll_delay(monkeypatch: pytest.MonkeyPatch) -> None:
    requests: list[httpx.Request] = []
    report = {**REPORT_DONE, "status": "running", "steps": REPORT_DONE["steps"][:1]}

    def handler(request: httpx.Request) -> httpx.Response:
        requests.append(request)
        assert request.method == "GET"
        assert request.url.path == "/api/checks/abc"
        return httpx.Response(200, json=report)

    use_backend(monkeypatch, handler)
    reply = run(mcp_server.get_report("abc"))
    assert reply["status"] == "running"
    assert reply["poll_after_seconds"] == 10
    assert reply["library_versions"] == {"pandas": "2.2.0"}
    assert reply["failed_packages"] == ["oldlib"]
    assert reply["steps"] == [
        {
            "step": 2,
            "kind": "python",
            "label": "works",
            "reason": "Ran with no error.",
            "verdict": None,
        }
    ]
    assert len(requests) == 1


@pytest.mark.parametrize("status", ["done", "failed"])
def test_terminal_report_omits_poll_delay(monkeypatch: pytest.MonkeyPatch, status: str) -> None:
    use_backend(
        monkeypatch, lambda request: httpx.Response(200, json={**REPORT_DONE, "status": status})
    )
    reply = run(mcp_server.get_report("abc"))
    assert reply["status"] == status
    assert "poll_after_seconds" not in reply


def test_blocking_tool_help_points_short_timeout_clients_to_start_check() -> None:
    descriptions = {tool.name: tool.description for tool in run(mcp_server.mcp.list_tools())}
    for name in ("check_tutorial", "check_code"):
        description = descriptions[name].lower()
        assert "wait" in description and "many minutes" in description
        assert "start_check" in description and "get_report" in description
        assert "short" in description
    instructions = (mcp_server.mcp.instructions or "").lower()
    assert "start_check" in instructions and "get_report" in instructions
    assert "short" in instructions and "wait" in instructions


@pytest.mark.parametrize("verdict", ["fixed", "fixed_unverified"])
def test_fixed_summary_includes_diff_and_last_matching_attempt_evidence(
    monkeypatch: pytest.MonkeyPatch, verdict: str
) -> None:
    accepted_urls = ["https://docs.example.test/migration", "https://docs.example.test/releases"]
    step = {
        **REPORT_DONE["steps"][1],
        "original_code": "print(1)\n",
        "final_code": "print(2)\n",
        "verdict": verdict,
        "repair_attempts": [
            {"verdict": verdict, "evidence_urls": ["https://docs.example.test/earlier"]},
            {"verdict": verdict, "evidence_urls": accepted_urls},
            {"verdict": "failed", "evidence_urls": ["https://docs.example.test/rejected"]},
        ],
    }
    use_backend(
        monkeypatch, lambda request: httpx.Response(200, json={**REPORT_DONE, "steps": [step]})
    )
    row = run(mcp_server.get_report("abc"))["steps"][0]
    assert row["diff"] == "--- tutorial\n+++ fixed\n@@ -1 +1 @@\n-print(1)\n+print(2)"
    assert row["evidence"] == accepted_urls
    assert row["replacement"] == "print(2)\n"
    assert row["explanation"] == "Use concat."


@pytest.mark.parametrize(
    "attempts",
    [
        None,
        [],
        [{"verdict": "fixed"}],
        [{"verdict": "fixed", "evidence_urls": []}],
        [{"verdict": "failed", "evidence_urls": ["https://docs.example.test/rejected"]}],
        [
            {"verdict": "fixed", "evidence_urls": ["https://docs.example.test/earlier"]},
            {"verdict": "fixed", "evidence_urls": []},
        ],
    ],
)
def test_fixed_summary_omits_evidence_without_accepted_urls(
    monkeypatch: pytest.MonkeyPatch, attempts: list[dict[str, object]] | None
) -> None:
    step = {**REPORT_DONE["steps"][1]}
    if attempts is not None:
        step["repair_attempts"] = attempts
    use_backend(
        monkeypatch, lambda request: httpx.Response(200, json={**REPORT_DONE, "steps": [step]})
    )
    row = run(mcp_server.get_report("abc"))["steps"][0]
    assert "evidence" not in row
    assert "diff" in row


@pytest.mark.parametrize("verdict", [None, "failed"])
def test_unfixed_summary_omits_diff_and_evidence(
    monkeypatch: pytest.MonkeyPatch, verdict: str | None
) -> None:
    step = {
        **REPORT_DONE["steps"][1],
        "verdict": verdict,
        "repair_attempts": [
            {"verdict": "fixed", "evidence_urls": ["https://docs.example.test/rejected"]}
        ],
    }
    use_backend(
        monkeypatch, lambda request: httpx.Response(200, json={**REPORT_DONE, "steps": [step]})
    )
    row = run(mcp_server.get_report("abc"))["steps"][0]
    assert "diff" not in row
    assert "evidence" not in row
