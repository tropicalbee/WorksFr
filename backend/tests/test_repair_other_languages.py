"""LANG-3b: repair for JavaScript, TypeScript, C and C++, with a mocked LLM and sandbox."""

import json
from collections import deque
from collections.abc import Callable

import httpx
import pytest
from test_pipeline import Cache, Sink

from app.config import Settings
from app.extract.paste import PastedCode
from app.llm import LLMUnavailableError
from app.models import (
    Block,
    Environment,
    ErrorInfo,
    ExecResult,
    Label,
    PatchVerdict,
    ProbeResult,
    RepairProposal,
    StepKind,
)
from app.pipeline import PipelineDeps, run_check
from app.repair.loop import RepairContext, repair_step
from app.sandbox.interface import SandboxError, StepTimeoutError
from app.session import CheckSession
from app.step import Step

NPM = {"lodash": "4.17.21"}
REQUIRE = "const x = require('lodash');"
BROKEN_JS = "x.old([1, 2, 3], 1)"
C_BROKEN = '#include <stdio.h>\nint main(void) { printf("%d\\n", (int)strlen("abc")); return 0; }'
C_FIXED = "#include <string.h>\n" + C_BROKEN


@pytest.fixture(autouse=True)
def stub_dns(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("app.extract.fetch.resolve_host", lambda _: ["93.184.216.34"])


def error(type_: str, message: str) -> ExecResult:
    return ExecResult(
        id="x", status="error", error=ErrorInfo(type=type_, message=message, traceback=message)
    )


def js_behaviour(lang: str, code: str) -> ExecResult:
    for name in ("old", "older", "chunk2"):
        if f"x.{name}(" in code:
            return error("TypeError", f"x.{name} is not a function")
    return ExecResult(id="x", status="ok", stdout="[[1],[2],[3]]")


def c_behaviour(lang: str, code: str) -> ExecResult:
    if "#include <string.h>" in code:
        return ExecResult(id="x", status="ok", stdout="3\n")
    for name in ("strlen", "strnlen"):
        if f"{name}(" in code:
            return error(
                "CompileError",
                f"x.c:2:30: error: implicit declaration of function '{name}' "
                "[-Wimplicit-function-declaration]",
            )
    return ExecResult(id="x", status="ok", stdout="")


class ScriptedSandbox:
    def __init__(self, behaviour: Callable[[str, str], ExecResult]) -> None:
        self.behaviour = behaviour
        self.execs: list[tuple[str, str, str]] = []
        self.probes: list[tuple[str, str, str, str]] = []
        self.restarts: list[list[tuple[StepKind, str]]] = []
        self.probe_error: Exception | None = None

    def start(self, packages: list[str], npm_packages: list[str] | None = None) -> Environment:
        return Environment(npm_versions=NPM)

    def exec(self, step_id: str, code: str, *, lang: str = "python") -> ExecResult:
        self.execs.append((step_id, lang, code))
        return self.behaviour(lang, code).model_copy(update={"id": step_id})

    def probe(
        self, probe_id: str, target: str, name: str, *, lang: str = "python", package: str = ""
    ) -> ProbeResult:
        self.probes.append((lang, package, target, name))
        if self.probe_error is not None:
            raise self.probe_error
        return ProbeResult(
            id=probe_id, status="ok", target_found=True, close_matches=["chunk"], version="4.17.21"
        )

    def restart(self, replay: list[tuple[StepKind, str]]) -> None:
        self.restarts.append(list(replay))

    def close(self) -> None:
        pass


class Proposer:
    def __init__(self, codes: list[str]) -> None:
        self.codes = deque(codes)
        self.messages: list[list[dict[str, str]]] = []

    def propose(self, messages: list[dict[str, str]]) -> tuple[RepairProposal, str]:
        self.messages.append(messages)
        if not self.codes:
            raise LLMUnavailableError(["test provider unavailable"])
        return RepairProposal(
            patched_code=self.codes.popleft(), explanation="test repair", apis_changed=["old"]
        ), "scripted"

    def payload(self, call: int) -> dict:
        return json.loads(self.messages[call][-1]["content"])


class Env:
    def __init__(self, behaviour, *, tavily: bool = False, earlier_code: str = "") -> None:
        self.requests: list[tuple[str, int]] = []
        self.proposer = Proposer([])
        self.sandbox = ScriptedSandbox(behaviour)
        self.settings = Settings(
            _env_file=None, providers=[], tavily_api_key="fake-key" if tavily else ""
        )

        def respond(request: httpx.Request) -> httpx.Response:
            self.requests.append((request.url.host, len(self.proposer.messages)))
            if request.url.host == "api.tavily.com":
                return httpx.Response(200, json={"results": []})
            return httpx.Response(404)

        self.http = httpx.Client(transport=httpx.MockTransport(respond))
        self.session = CheckSession(self.sandbox, self.settings)
        self.session.start([])
        self.context = RepairContext(
            title="Test",
            earlier_code=earlier_code,
            versions={},
            failed_packages=[],
            settings=self.settings,
            http_client=self.http,
            doc_cache=Cache(),
            npm_versions=NPM,
        )

    def run(self, idx: int, kind: StepKind, code: str) -> Step:
        step = Step(Block(idx=idx, kind=kind, code=code, runnable_code=code))
        self.session.run(step)
        return step

    def close(self) -> None:
        self.http.close()


@pytest.fixture
def js():
    env = Env(js_behaviour, earlier_code=REQUIRE)
    env.run(0, StepKind.JAVASCRIPT, REQUIRE)
    yield env
    env.close()


@pytest.fixture
def c():
    env = Env(c_behaviour)
    yield env
    env.close()


def tavily_calls(env: Env) -> list[int]:
    """How many proposals had been made when each Tavily request went out."""
    return [seen for host, seen in env.requests if host == "api.tavily.com"]


def test_javascript_step_fixed_on_first_attempt(js: Env) -> None:
    step = js.run(1, StepKind.JAVASCRIPT, BROKEN_JS)
    assert step.decision.label == Label.BROKEN
    js.proposer.codes.append("x.chunk([1, 2, 3], 1)")
    seen = []
    outcome = repair_step(
        js.session, step, js.context, js.proposer, on_attempt=lambda a: seen.append(a.attempt)
    )
    assert outcome.verdict == PatchVerdict.FIXED
    assert seen == [1]
    assert step.accepted is not None
    assert step.accepted.patched_code == "x.chunk([1, 2, 3], 1)"
    assert step.accepted.provider == "scripted"
    assert step.accepted.result.status == "ok"
    # The patch ran in the JavaScript runner after a restart that replayed the earlier step.
    assert js.sandbox.execs[-1] == ("s1-a1", "javascript", "x.chunk([1, 2, 3], 1)")
    assert js.sandbox.restarts[-1] == [(StepKind.JAVASCRIPT, REQUIRE)]
    # The probe asks about the package named by the step's own import.
    assert js.sandbox.probes == [("javascript", "lodash", "", "old")]
    # Later steps replay the fix.
    assert js.session.ledger[-1] == (1, StepKind.JAVASCRIPT, "x.chunk([1, 2, 3], 1)")
    assert step.to_report().final_code == "x.chunk([1, 2, 3], 1)"
    assert step.to_report().verdict == PatchVerdict.FIXED


def test_javascript_prompt_names_language_toolchain_and_error(js: Env) -> None:
    step = js.run(1, StepKind.JAVASCRIPT, BROKEN_JS)
    js.proposer.codes.append("x.chunk([1, 2, 3], 1)")
    repair_step(js.session, step, js.context, js.proposer)
    system = js.proposer.messages[0][0]["content"]
    payload = js.proposer.payload(0)
    assert "JavaScript" in system and "Node.js 26" in system
    assert "Python" not in system
    assert "patched_code" in system and "apis_changed" in system
    assert payload["language"] == "JavaScript"
    assert payload["versions"] == NPM
    assert payload["earlier_code"] == REQUIRE
    assert payload["error"]["message"] == "x.old is not a function"
    assert "chunk" in payload["evidence"]


def test_typescript_prompt_mentions_tsx() -> None:
    env = Env(js_behaviour, earlier_code=REQUIRE)
    try:
        env.run(0, StepKind.TYPESCRIPT, REQUIRE)
        step = env.run(1, StepKind.TYPESCRIPT, BROKEN_JS)
        env.proposer.codes.append("x.chunk([1, 2, 3], 1)")
        outcome = repair_step(env.session, step, env.context, env.proposer)
        assert outcome.verdict == PatchVerdict.FIXED
        assert "tsx 4" in env.proposer.messages[0][0]["content"]
        assert env.sandbox.execs[-1][1] == "typescript"
    finally:
        env.close()


def test_c_step_fixed_on_second_attempt_with_search_only_from_attempt_two() -> None:
    env = Env(c_behaviour, tavily=True)
    try:
        step = env.run(0, StepKind.C, C_BROKEN)
        assert step.decision.label == Label.BROKEN
        first = C_BROKEN.replace("strlen", "strnlen")
        env.proposer.codes.extend([first, C_FIXED])
        outcome = repair_step(env.session, step, env.context, env.proposer)
        assert outcome.verdict == PatchVerdict.FIXED
        assert [attempt.verdict for attempt in step.attempts] == [
            PatchVerdict.FAILED,
            PatchVerdict.FIXED,
        ]
        assert step.attempts[0].result.error.type == "CompileError"
        assert step.accepted.patched_code == C_FIXED
        # The compiler's text and the GCC 14 note reach the model on attempt 1.
        system = env.proposer.messages[0][0]["content"]
        assert "gcc 14" in system and "-std=c17" in system
        first_payload = env.proposer.payload(0)
        assert first_payload["language"] == "C"
        assert "implicit declaration of function 'strlen'" in first_payload["evidence"]
        assert "Include <string.h> for strlen." in first_payload["evidence"]
        # Attempt 2 sees the failed patch's own compile error.
        second = env.proposer.payload(1)
        assert second["earlier_attempts"][0]["patch"] == first
        assert "strnlen" in second["evidence"]
        assert all(lang == "c" for _, lang, _ in env.sandbox.execs)
        # No search request before the first proposal.
        assert 0 not in tavily_calls(env)
    finally:
        env.close()


def test_tavily_is_used_only_from_attempt_two() -> None:
    js_with_search = Env(js_behaviour, tavily=True, earlier_code=REQUIRE)
    try:
        js_with_search.run(0, StepKind.JAVASCRIPT, REQUIRE)
        step = js_with_search.run(1, StepKind.JAVASCRIPT, BROKEN_JS)
        js_with_search.proposer.codes.extend(["x.older([1])", "x.chunk([1], 1)"])
        outcome = repair_step(
            js_with_search.session, step, js_with_search.context, js_with_search.proposer
        )
        assert outcome.verdict == PatchVerdict.FIXED
        calls = tavily_calls(js_with_search)
        assert calls, "attempt 2 should search"
        # Every search went out after the first proposal and before the second.
        assert set(calls) == {1}
    finally:
        js_with_search.close()


def test_all_attempts_failing_leaves_step_broken_and_saves_nothing(js: Env) -> None:
    step = js.run(1, StepKind.JAVASCRIPT, BROKEN_JS)
    ledger = js.session.ledger
    js.proposer.codes.extend(["x.older([1])", "x.chunk2([1])", "x.old([2], 1)"])
    outcome = repair_step(js.session, step, js.context, js.proposer)
    assert outcome.verdict == PatchVerdict.FAILED
    assert len(step.attempts) == 3
    assert all(attempt.verdict == PatchVerdict.FAILED for attempt in step.attempts)
    assert step.accepted is None
    assert step.decision.label == Label.BROKEN
    report = step.to_report()
    assert report.final_code == BROKEN_JS
    assert report.verdict == PatchVerdict.FAILED
    assert report.error.message == "x.old is not a function"
    assert js.session.ledger == ledger
    # The container was reset to the state before the failed attempts.
    assert js.sandbox.restarts[-1] == [(StepKind.JAVASCRIPT, REQUIRE)]


def test_patch_that_looks_right_but_fails_its_run_is_not_saved(js: Env) -> None:
    step = js.run(1, StepKind.JAVASCRIPT, BROKEN_JS)
    proposer = Proposer(["x.chunk2([1, 2, 3], 1)"])
    outcome = repair_step(js.session, step, js.context, proposer, max_attempts=1)
    assert outcome.verdict == PatchVerdict.FAILED
    assert step.accepted is None
    assert step.attempts[0].explanation == "test repair"
    assert step.attempts[0].result.error.message == "x.chunk2 is not a function"
    assert (1, StepKind.JAVASCRIPT, "x.chunk2([1, 2, 3], 1)") not in js.session.ledger


def test_c_patch_that_only_compiles_is_not_a_fix() -> None:
    def behaviour(lang: str, code: str) -> ExecResult:
        if "helper" in code:
            return ExecResult(id="x", status="ok", result="compiled")
        return c_behaviour(lang, code)

    env = Env(behaviour)
    try:
        step = env.run(0, StepKind.C, C_BROKEN)
        proposer = Proposer(["#include <string.h>\nint helper(void) { return 1; }"])
        outcome = repair_step(env.session, step, env.context, proposer, max_attempts=1)
        assert outcome.verdict == PatchVerdict.FAILED
        assert step.accepted is None
        assert "no main()" in step.attempts[0].decision.reason
    finally:
        env.close()


@pytest.mark.parametrize(
    ("patch", "reason"),
    [
        ("", "empty patch"),
        ("// only a comment\n/* another */", "empty patch"),
        (BROKEN_JS, "identical"),
        ("x.old( [1, 2, 3],\n  1 )  // spacing and comment changes only", "identical"),
        ("try { x.old(); } catch (e) {}", "ignores errors"),
        ("x.old().catch(() => {})", "ignores errors"),
    ],
)
def test_sanity_rejects_patch_without_running_it(js: Env, patch: str, reason: str) -> None:
    step = js.run(1, StepKind.JAVASCRIPT, BROKEN_JS)
    execs = len(js.sandbox.execs)
    outcome = repair_step(js.session, step, js.context, Proposer([patch]), max_attempts=1)
    assert outcome.verdict == PatchVerdict.FAILED
    assert step.attempts[0].result is None
    assert reason in step.attempts[0].decision.reason
    assert len(js.sandbox.execs) == execs


def test_patch_that_reads_the_keyboard_is_not_run() -> None:
    env = Env(c_behaviour)
    try:
        step = env.run(0, StepKind.C, C_BROKEN)
        execs = len(env.sandbox.execs)
        patch = '#include <stdio.h>\nint main(void) { int n; scanf("%d", &n); return 0; }'
        outcome = repair_step(env.session, step, env.context, Proposer([patch]), max_attempts=1)
        assert outcome.verdict == PatchVerdict.FAILED
        assert step.attempts[0].result is None
        assert step.attempts[0].decision.reason == "needs keyboard input"
        assert len(env.sandbox.execs) == execs
    finally:
        env.close()


def test_depends_on_step_cascade_is_unchanged(js: Env) -> None:
    def behaviour(lang: str, code: str) -> ExecResult:
        if "console.log(data)" in code:
            return error("ReferenceError", "data is not defined")
        if "boom()" in code:
            return error("ReferenceError", "boom is not defined")
        return js_behaviour(lang, code)

    js.sandbox.behaviour = behaviour
    source = js.run(1, StepKind.JAVASCRIPT, "const data = boom();")
    assert source.decision.label == Label.BROKEN
    dependent = js.run(2, StepKind.JAVASCRIPT, "console.log(data)")
    assert dependent.decision.label == Label.CANT_VERIFY
    assert dependent.decision.reason.startswith("depends on step 2")
    proposer = Proposer(["console.log(1)"])
    assert repair_step(js.session, dependent, js.context, proposer).verdict is None
    assert proposer.messages == []
    assert dependent.attempts == []


def test_fixing_a_step_clears_the_names_later_steps_depended_on(js: Env) -> None:
    def behaviour(lang: str, code: str) -> ExecResult:
        if "boom()" in code:
            return error("ReferenceError", "boom is not defined")
        if "console.log(data)" in code:
            return error("ReferenceError", "data is not defined")
        return ExecResult(id="x", status="ok")

    js.sandbox.behaviour = behaviour
    source = js.run(1, StepKind.JAVASCRIPT, "const data = boom();")
    outcome = repair_step(js.session, source, js.context, Proposer(["const data = [1];"]))
    assert outcome.verdict == PatchVerdict.FIXED
    later = js.run(2, StepKind.JAVASCRIPT, "console.log(data)")
    # Step 2's name is bound again, so this is no longer "depends on step 2".
    assert later.decision.label == Label.BROKEN
    assert later.decision.reason == "ReferenceError: data is not defined"
    js.session.reset()
    assert (StepKind.JAVASCRIPT, "const data = [1];") in js.sandbox.restarts[-1]


def test_llm_unavailable_stops_without_a_reset(js: Env) -> None:
    step = js.run(1, StepKind.JAVASCRIPT, BROKEN_JS)
    restarts = len(js.sandbox.restarts)
    outcome = repair_step(js.session, step, js.context, Proposer([]))
    assert outcome.llm_unavailable
    assert len(js.sandbox.restarts) == restarts


# CheckSession.probe note from LANG-3a


def test_probe_passes_language_and_package_and_keeps_python_request(js: Env) -> None:
    result = js.session.probe("", "old", lang="javascript", package="lodash")
    assert result is not None and result.target_found
    assert js.session.probe("df", "append") is not None
    assert js.sandbox.probes == [
        ("javascript", "lodash", "", "old"),
        ("python", "", "df", "append"),
    ]


def test_probe_timeout_restarts_the_container_and_returns_none(js: Env) -> None:
    js.sandbox.probe_error = StepTimeoutError()
    restarts = len(js.sandbox.restarts)
    assert js.session.probe("", "old", lang="javascript", package="lodash") is None
    assert len(js.sandbox.restarts) == restarts + 1
    assert js.sandbox.restarts[-1] == [(StepKind.JAVASCRIPT, REQUIRE)]
    # The check carries on.
    js.sandbox.probe_error = None
    assert js.session.probe("", "old", lang="javascript", package="lodash") is not None


def test_probe_sandbox_error_returns_none_without_a_restart(js: Env) -> None:
    js.sandbox.probe_error = SandboxError("probe failed")
    restarts = len(js.sandbox.restarts)
    assert js.session.probe("", "old", lang="javascript", package="lodash") is None
    assert len(js.sandbox.restarts) == restarts


def test_hanging_probe_does_not_stop_the_repair(js: Env) -> None:
    js.sandbox.probe_error = StepTimeoutError()
    step = js.run(1, StepKind.JAVASCRIPT, BROKEN_JS)
    js.proposer.codes.append("x.chunk([1, 2, 3], 1)")
    outcome = repair_step(js.session, step, js.context, js.proposer)
    assert outcome.verdict == PatchVerdict.FIXED


# Through the pipeline


def test_pipeline_repairs_a_broken_javascript_step() -> None:
    sandbox = ScriptedSandbox(js_behaviour)
    proposer = Proposer(["x.chunk([1, 2, 3], 1)"])
    sink = Sink()
    settings = Settings(_env_file=None, providers=[])
    with httpx.Client(transport=httpx.MockTransport(lambda _: httpx.Response(404))) as http:
        deps = PipelineDeps(settings, lambda _: sandbox, proposer, http, Cache())
        run_check(
            "js",
            PastedCode(code=f"{REQUIRE}\n\n{BROKEN_JS}", language="javascript"),
            deps,
            sink,
        )
    finals = [event.step for event in sink.events if event.type == "step_final"]
    assert [step.label for step in finals] == [Label.WORKS, Label.BROKEN]
    assert finals[1].verdict == PatchVerdict.FIXED
    assert finals[1].final_code == "x.chunk([1, 2, 3], 1)"
    assert finals[1].explanation == "test repair"
    attempts = [event for event in sink.events if event.type == "repair_attempt"]
    assert [event.idx for event in attempts] == [1]
    assert proposer.payload(0)["earlier_code"] == REQUIRE
    assert proposer.payload(0)["versions"] == NPM
    assert sink.events[-1].type == "done"
