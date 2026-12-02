from pathlib import Path
from unittest.mock import Mock

import pytest
from support.local_sandbox import LocalRunnerSandbox

from app.config import Settings
from app.labels import REASON_BACKGROUND_THREAD, REASON_TAMPERING
from app.models import (
    Block,
    Environment,
    ErrorInfo,
    ExecResult,
    Label,
    PatchVerdict,
    RepairAttempt,
    StepKind,
)
from app.sandbox.interface import (
    Sandbox,
    SandboxDiskLimit,
    SandboxError,
    SandboxTampering,
    StepTimeoutError,
)
from app.session import CheckSession, CheckTimeoutError
from app.step import Step

ROOT = Path(__file__).resolve().parents[2]


def step(idx: int, code: str, kind: StepKind = StepKind.PYTHON) -> Step:
    return Step(Block(idx=idx, kind=kind, code=code, runnable_code=code))


@pytest.fixture
def session() -> CheckSession:
    settings = Settings(_env_file=None, step_timeout_seconds=5)
    sandbox = LocalRunnerSandbox(settings, runner_path=ROOT / "sandbox/runner.py")
    with CheckSession(sandbox, settings) as session:
        session.start([])
        yield session


def test_persistence_and_precheck(session: CheckSession) -> None:
    assert session.run(step(0, "x = 42")).label == Label.WORKS
    later = step(1, "x")
    session.run(later)
    assert later.result.result == "42"
    assert session.run(step(2, "input()")).label == Label.CANT_VERIFY
    assert len(session.ledger) == 2


def test_timeout_restarts_and_replays(session: CheckSession) -> None:
    session.run(step(0, "x = 42"))
    assert session.run(step(1, "import time\ntime.sleep(15)")).label == Label.CANT_VERIFY
    later = step(2, "x")
    session.run(later)
    assert later.result.result == "42"


@pytest.mark.parametrize("gpus", ["", "all"])
def test_gpu_precheck_only_skips_when_disabled(gpus: str) -> None:
    sandbox = Mock(spec=Sandbox)
    sandbox.start.return_value = Environment()
    message = "CUDA error: out of memory"
    sandbox.exec.return_value = ExecResult(
        id="s0", status="error", error=ErrorInfo(type="RuntimeError", message=message)
    )
    with CheckSession(sandbox, Settings(_env_file=None, sandbox_gpus=gpus)) as current:
        current.start([])
        decision = current.run(step(0, "tensor.cuda()"))

    assert decision.label == Label.CANT_VERIFY
    assert decision.reason_code == "needs_gpu"
    if gpus:
        sandbox.exec.assert_called_once_with("s0", "tensor.cuda()", lang="python")
        assert message in decision.reason
    else:
        sandbox.exec.assert_not_called()
        assert decision.reason == "needs a GPU"


def test_tampering_restarts_and_replays_earlier_steps() -> None:
    sandbox = Mock(spec=Sandbox)
    sandbox.start.return_value = Environment()
    sandbox.exec.side_effect = [ExecResult(id="s0", status="ok"), SandboxTampering()]
    with CheckSession(sandbox, Settings(_env_file=None)) as current:
        current.start([])
        current.run(step(0, "x = 42"))
        decision = current.run(step(1, "x"))
        assert (decision.label, decision.reason) == (Label.CANT_VERIFY, REASON_TAMPERING)
        assert decision.reason_code == "other"
        sandbox.restart.assert_called_once_with([(StepKind.PYTHON, "x = 42")])


def test_tampered_patch_has_other_reason_code() -> None:
    sandbox = Mock(spec=Sandbox)
    sandbox.start.return_value = Environment()
    sandbox.exec.side_effect = [
        ExecResult(id="s0", status="error", error=ErrorInfo(type="ValueError", message="bad")),
        SandboxTampering(),
    ]
    with CheckSession(sandbox, Settings(_env_file=None)) as current:
        current.start([])
        broken = step(0, "int('bad')")
        current.run(broken)
        result, decision, verdict = current.try_patch(broken, "int('42')", 1)
    assert result is None
    assert decision.label == Label.CANT_VERIFY
    assert decision.reason == REASON_TAMPERING
    assert decision.reason_code == "other"
    assert verdict.value == "failed"


def test_clean_patch_accept_and_reset(session: CheckSession) -> None:
    session.run(step(0, "values = []"))
    broken = step(1, "values.append(1)\nraise ValueError('broken')")
    session.run(broken)
    result, decision, verdict = session.try_patch(broken, "assert values == []\nx = 42", 1)
    proposal = RepairAttempt(
        attempt=1,
        patched_code="assert values == []\nx = 42",
        explanation="fixed",
        result=result,
        decision=decision,
        verdict=verdict,
    )
    broken.record_attempt(proposal)
    session.accept(broken, proposal)
    session.reset()
    later = step(2, "x")
    session.run(later)
    assert later.result.result == "42"


def test_failed_patch_reset_and_cascade(session: CheckSession) -> None:
    broken = step(0, "x = missing()")
    session.run(broken)
    session.try_patch(broken, "leaked = 1\nraise ValueError('bad')", 1)
    session.reset()
    check = step(1, "'leaked' in globals()")
    session.run(check)
    assert check.result.result == "False"
    assert session.run(step(2, "print(x)")).reason == "depends on step 1, which is still broken"


def test_deadline_and_protocol_failure() -> None:
    class Fake:
        def start(self, packages: list[str], npm_packages: list[str] | None = None) -> Environment:
            return Environment()

        def exec(self, step_id: str, code: str, *, lang: str = "python") -> ExecResult:
            return ExecResult(
                id=step_id, status="error", error=ErrorInfo(type="ProtocolError", message="bad")
            )

        def close(self):
            pass

    now = [0.0]
    with CheckSession(Fake(), Settings(_env_file=None), clock=lambda: now[0]) as session:
        session.start([])
        with pytest.raises(SandboxError):
            session.run(step(0, "42"))
        now[0] = 1000
        with pytest.raises(CheckTimeoutError):
            session.run(step(1, "42"))
        assert session.probe("json", "dump") is None


def test_replay_carries_kinds_and_prechecks_do_not_run() -> None:
    class MixedSandbox:
        requests: list[tuple[str, str, str]] = []
        replays: list[list[tuple[StepKind, str]]] = []

        def start(self, packages: list[str], npm_packages: list[str] | None = None) -> Environment:
            assert packages == ["pandas"]
            assert npm_packages == ["example"]
            return Environment(failed_npm_packages=["example"])

        def exec(self, step_id: str, code: str, *, lang: str = "python") -> ExecResult:
            self.requests.append((step_id, code, lang))
            if step_id == "s6":
                raise StepTimeoutError("timed out")
            if step_id == "s3":
                return ExecResult(
                    id=step_id,
                    status="error",
                    error=ErrorInfo(type="Error", message="Cannot find module 'example'"),
                )
            if step_id == "s5":
                return ExecResult(
                    id=step_id, status="error", error=ErrorInfo(type="ExitStatus", message="exit 1")
                )
            return ExecResult(id=step_id, status="ok")

        def restart(self, replay: list[tuple[StepKind, str]]) -> None:
            self.replays.append(replay)

        def close(self) -> None:
            pass

    sandbox = MixedSandbox()
    with CheckSession(
        sandbox, Settings(_env_file=None), c_system_headers=["curl/curl.h"]
    ) as session:
        session.start(["pandas"], ["example"])
        assert session.run(step(0, "const x = 1;", StepKind.JAVASCRIPT)).label == Label.WORKS
        assert session.run(step(1, "x = 2", StepKind.REPL)).label == Label.WORKS
        header = session.run(step(2, "#include <curl/curl.h>", StepKind.C))
        assert header.reason == "needs the system library curl/curl.h"
        missing = session.run(step(3, "require('example')", StepKind.JAVASCRIPT))
        assert missing.reason == "example didn't install in the sandbox, so this step couldn't run."
        assert session.run(step(4, "int f(void) { return 1; }", StepKind.C)).label == Label.WORKS
        assert session.run(step(5, "int main() { return f(); }", StepKind.C)).label == Label.BROKEN
        timeout = session.run(step(6, "while (true) {}", StepKind.TYPESCRIPT))
        assert timeout.label == Label.CANT_VERIFY
    assert sandbox.requests == [
        ("s0", "const x = 1;", "javascript"),
        ("s1", "x = 2", "python"),
        ("s3", "require('example')", "javascript"),
        ("s4", "int f(void) { return 1; }", "c"),
        ("s5", "int main() { return f(); }", "c"),
        ("s6", "while (true) {}", "typescript"),
    ]
    assert sandbox.replays == [
        [
            (StepKind.JAVASCRIPT, "const x = 1;"),
            (StepKind.REPL, "x = 2"),
            (StepKind.C, "int f(void) { return 1; }"),
        ]
    ]


def test_python_cascade_stays_isolated_from_other_languages() -> None:
    class FailingSandbox:
        def start(self, packages: list[str], npm_packages: list[str] | None = None) -> Environment:
            return Environment()

        def exec(self, step_id: str, code: str, *, lang: str = "python") -> ExecResult:
            return ExecResult(
                id=step_id,
                status="error",
                error=ErrorInfo(type="NameError", message="name 'value' is not defined"),
            )

        def close(self) -> None:
            pass

    with CheckSession(FailingSandbox(), Settings(_env_file=None)) as session:
        session.start([])
        session.run(step(0, "value = missing()", StepKind.JAVASCRIPT))
        decision = session.run(step(1, "print(value)"))
        assert decision.reason == "NameError: name 'value' is not defined"
        session.run(step(2, "value = missing()"))
        decision = session.run(step(3, "value", StepKind.JAVASCRIPT))
        assert decision.reason == "NameError: name 'value' is not defined"
        assert session.run(step(4, "value")).reason == "depends on step 3, which is still broken"


@pytest.mark.parametrize(
    ("kind", "source", "dependent", "error", "source_label", "reason"),
    [
        (
            StepKind.JAVASCRIPT,
            "const value = missing();",
            "console.log(value);",
            ErrorInfo(type="ReferenceError", message="value is not defined"),
            Label.BROKEN,
            "is still broken",
        ),
        (
            StepKind.TYPESCRIPT,
            "const value: string = prompt();",
            "console.log(value);",
            ErrorInfo(type="ReferenceError", message="value is not defined"),
            Label.CANT_VERIFY,
            "couldn't be verified",
        ),
        (
            StepKind.C,
            "static int value = missing;",
            "int main(void) { return value; }",
            ErrorInfo(type="CompileError", message="step.c:2:3: error: ‘value’ undeclared"),
            Label.BROKEN,
            "is still broken",
        ),
        (
            StepKind.CPP,
            "int value() { return missing; }",
            "int main() { return value(); }",
            ErrorInfo(type="CompileError", message="error: 'value' was not declared in this scope"),
            Label.BROKEN,
            "is still broken",
        ),
    ],
)
def test_non_python_cascade_labels_dependents_unverifiable(
    kind: StepKind,
    source: str,
    dependent: str,
    error: ErrorInfo,
    source_label: Label,
    reason: str,
) -> None:
    sandbox = Mock(spec=Sandbox)
    sandbox.start.return_value = Environment()
    sandbox.exec.side_effect = [
        *(
            [ExecResult(id="s0", status="error", error=ErrorInfo(type="Error", message="oops"))]
            if source_label == Label.BROKEN
            else []
        ),
        ExecResult(id="s1", status="error", error=error),
    ]
    with CheckSession(sandbox, Settings(_env_file=None)) as session:
        session.start([])
        assert session.run(step(0, source, kind)).label == source_label
        decision = session.run(step(1, dependent, kind))
    assert decision.label == Label.CANT_VERIFY
    assert decision.reason == f"depends on step 1, which {reason}"
    assert decision.reason_code == "depends_on_unverified_step"


@pytest.mark.parametrize(
    ("source", "dependent_kind", "error_type"),
    [
        ("const value = missing();", StepKind.TYPESCRIPT, "ReferenceError"),
        ("const other = missing();", StepKind.JAVASCRIPT, "ReferenceError"),
        ("/* const value = 1; */ missing();", StepKind.JAVASCRIPT, "ReferenceError"),
        ("'const value = 1'; missing();", StepKind.JAVASCRIPT, "ReferenceError"),
        ("const value = missing();", StepKind.JAVASCRIPT, "TypeError"),
    ],
)
def test_non_python_cascade_requires_a_matching_error_and_declaration(
    source: str, dependent_kind: StepKind, error_type: str
) -> None:
    sandbox = Mock(spec=Sandbox)
    sandbox.start.return_value = Environment()
    sandbox.exec.side_effect = [
        ExecResult(id="s0", status="error", error=ErrorInfo(type="Error", message="oops")),
        ExecResult(
            id="s1",
            status="error",
            error=ErrorInfo(type=error_type, message="value is not defined"),
        ),
    ]
    with CheckSession(sandbox, Settings(_env_file=None)) as session:
        session.start([])
        assert session.run(step(0, source, StepKind.JAVASCRIPT)).label == Label.BROKEN
        decision = session.run(step(1, "console.log(value);", dependent_kind))
    assert decision.label == Label.BROKEN
    assert decision.reason == f"{error_type}: value is not defined"


def test_compiled_native_step_clears_missing_binding_and_stays_in_ledger() -> None:
    source = "int value = 1;"
    kind = StepKind.C
    failure = ErrorInfo(type="CompileError", message="error: 'value' undeclared")
    sandbox = Mock(spec=Sandbox)
    sandbox.start.return_value = Environment()
    sandbox.exec.side_effect = [
        ExecResult(id="s0", status="error", error=failure),
        ExecResult(id="s1", status="ok", result="compiled"),
        ExecResult(id="s2", status="error", error=failure),
    ]
    with CheckSession(sandbox, Settings(_env_file=None)) as session:
        session.start([])
        assert session.run(step(0, "int value = missing;", kind)).label == Label.BROKEN
        session.run(step(1, source, kind))
        assert session.ledger == [(1, kind, source)]
        decision = session.run(step(2, "int main(void) { return value; }", kind))
    assert decision.label == Label.BROKEN
    assert "undeclared" in decision.reason


@pytest.mark.parametrize(
    "source",
    [
        "train_data = open('missing-cascade-data.csv').read()",
        "train_data = input()",
        "import time\ntime.sleep(10)\ntrain_data = 1",
    ],
)
def test_unverified_source_and_transitive_dependents(session: CheckSession, source: str) -> None:
    assert session.run(step(0, source)).label == Label.CANT_VERIFY
    dependent = session.run(step(1, "processed = train_data.copy()"))
    assert dependent.label == Label.CANT_VERIFY
    assert dependent.reason == "depends on step 1, which couldn't be verified"
    assert dependent.reason_code == "depends_on_unverified_step"
    transitive = session.run(step(2, "print(processed)"))
    assert transitive.label == Label.CANT_VERIFY
    assert transitive.reason == "depends on step 2, which couldn't be verified"
    assert transitive.reason_code == "depends_on_unverified_step"


@pytest.mark.parametrize("kind", [StepKind.C, StepKind.CPP])
def test_compile_only_step_is_cant_verify_but_stays_in_ledger(kind: StepKind) -> None:
    source = "int value(void) { return 42; }"
    sandbox = Mock(spec=Sandbox)
    sandbox.start.return_value = Environment()
    sandbox.exec.side_effect = [
        ExecResult(id="s0", status="ok", result="compiled"),
        ExecResult(id="s1", status="ok"),
    ]
    with CheckSession(sandbox, Settings(_env_file=None)) as session:
        session.start([])
        decision = session.run(step(0, source, kind))
        assert decision.label == Label.CANT_VERIFY
        assert decision.reason == "Compiled without errors, but it has no main(), so nothing ran."
        assert session.ledger == [(0, kind, source)]
        later = session.run(step(1, "int main(void) { return value() == 42 ? 0 : 1; }", kind))
    assert later.label == Label.WORKS


def test_non_python_cascade_is_limited_to_names_a_failed_step_declares() -> None:
    sandbox = Mock(spec=Sandbox)
    sandbox.start.return_value = Environment()
    reference = ErrorInfo(type="ReferenceError", message="total is not defined")
    sandbox.exec.side_effect = [
        ExecResult(id="s0", status="error", error=ErrorInfo(type="Error", message="oops")),
        ExecResult(id="s1", status="ok"),
        ExecResult(id="s2", status="error", error=reference),
        ExecResult(id="s3", status="error", error=reference),
    ]
    with CheckSession(sandbox, Settings(_env_file=None)) as session:
        session.start([])
        kind = StepKind.JAVASCRIPT
        assert session.run(step(0, "const total = missing();", kind)).label == Label.BROKEN
        # A later successful step that declares the name again ends the dependency.
        assert session.run(step(1, "const total = 1;", kind)).label == Label.WORKS
        assert session.run(step(2, "console.log(total);", kind)).label == Label.BROKEN
        # Without a failed step that declares the name there is no cascade at all.
        assert session.run(step(3, "console.log(total);", kind)).label == Label.BROKEN


def forging_sandbox(*replies: object) -> Mock:
    sandbox = Mock(spec=Sandbox)
    sandbox.start.return_value = Environment()
    sandbox.exec.side_effect = list(replies)
    return sandbox


def ok(step_id: str) -> ExecResult:
    return ExecResult(id=step_id, status="ok")


def test_forgery_blames_the_earlier_step_that_left_threads() -> None:
    sandbox = forging_sandbox(ok("s0"), ok("s1"), SandboxTampering(background_step="s1"), ok("s2"))
    with CheckSession(sandbox, Settings(_env_file=None)) as current:
        current.start([])
        first, culprit, innocent = step(0, "a = 1"), step(1, "b = 2"), step(2, "a + 1")
        current.run(first)
        assert current.run(culprit).label == Label.WORKS
        decision = current.run(innocent)
        # The innocent step gets a normal run after the restart and replay.
        assert decision.label == Label.WORKS
        assert innocent.result == ok("s2")
        sandbox.restart.assert_called_once_with([(StepKind.PYTHON, "a = 1")])
        assert [call.args[0] for call in sandbox.exec.call_args_list] == ["s0", "s1", "s2", "s2"]
        # The step that left the thread is now Can't verify, with a clear reason.
        assert culprit.decision.label == Label.CANT_VERIFY
        assert culprit.decision.reason == REASON_BACKGROUND_THREAD
        assert culprit.decision.reason_code == "other"
        assert first.decision.label == Label.WORKS
        assert current.take_relabeled() == [culprit]
        assert current.take_relabeled() == []
        # Its code no longer runs in replays, and steps that need its names cascade.
        assert [idx for idx, _, _ in current.ledger] == [0, 2]


def test_forgery_without_an_earlier_thread_keeps_blaming_the_step() -> None:
    sandbox = forging_sandbox(ok("s0"), SandboxTampering(background_step=None))
    with CheckSession(sandbox, Settings(_env_file=None)) as current:
        current.start([])
        current.run(step(0, "x = 42"))
        decision = current.run(step(1, "x"))
        assert (decision.label, decision.reason) == (Label.CANT_VERIFY, REASON_TAMPERING)
        assert current.take_relabeled() == []
        sandbox.restart.assert_called_once_with([(StepKind.PYTHON, "x = 42")])


def test_second_forgery_after_the_blamed_replay_labels_the_current_step() -> None:
    sandbox = forging_sandbox(
        ok("s0"),
        SandboxTampering(background_step="s0"),
        SandboxTampering(background_step=None),
    )
    with CheckSession(sandbox, Settings(_env_file=None)) as current:
        current.start([])
        culprit, forger = step(0, "a = 1"), step(1, "b = 2")
        current.run(culprit)
        decision = current.run(forger)
        assert (decision.label, decision.reason) == (Label.CANT_VERIFY, REASON_TAMPERING)
        assert culprit.decision.reason == REASON_BACKGROUND_THREAD
        assert sandbox.restart.call_count == 2


def test_replay_and_patch_ids_map_back_to_steps() -> None:
    sandbox = forging_sandbox(
        ok("s0"), ok("s1"), ok("s2"), SandboxTampering(background_step="replay-1"), ok("s3")
    )
    with CheckSession(sandbox, Settings(_env_file=None)) as current:
        current.start([])
        steps = [step(0, "a = 1"), step(1, "b = 2"), step(2, "c = 3")]
        for item in steps:
            current.run(item)
        current.reset()
        current.run(step(3, "d = 4"))
        assert steps[1].decision.reason == REASON_BACKGROUND_THREAD
        assert steps[0].decision.label == steps[2].decision.label == Label.WORKS

    sandbox = forging_sandbox(ok("s0"), SandboxTampering(background_step="s0-a2"), ok("s1"))
    with CheckSession(sandbox, Settings(_env_file=None)) as current:
        current.start([])
        culprit = step(0, "a = 1")
        current.run(culprit)
        current.run(step(1, "b = 2"))
        assert culprit.decision.reason == REASON_BACKGROUND_THREAD


@pytest.mark.parametrize("named", ["s1", "s9", "replay-7", "garbage"])
def test_a_step_never_blames_itself_or_unknown_ids(named: str) -> None:
    sandbox = forging_sandbox(ok("s0"), SandboxTampering(background_step=named), SandboxTampering())
    with CheckSession(sandbox, Settings(_env_file=None)) as current:
        current.start([])
        current.run(step(0, "x = 42"))
        decision = current.run(step(1, "x"))
        assert (decision.label, decision.reason) == (Label.CANT_VERIFY, REASON_TAMPERING)
        assert current.take_relabeled() == []


def test_other_language_step_runs_normally_after_a_blamed_python_step() -> None:
    sandbox = forging_sandbox(ok("s0"), ok("s1"), SandboxTampering(background_step="s0"), ok("s2"))
    with CheckSession(sandbox, Settings(_env_file=None)) as current:
        current.start([])
        culprit, kept = step(0, "a = 1"), step(1, "const x = 1;", StepKind.JAVASCRIPT)
        later = step(2, "console.log(x);", StepKind.JAVASCRIPT)
        current.run(culprit)
        current.run(kept)
        decision = current.run(later)
        assert decision.label == Label.WORKS
        assert culprit.decision.reason == REASON_BACKGROUND_THREAD
        sandbox.restart.assert_called_once_with([(StepKind.JAVASCRIPT, "const x = 1;")])
        assert sandbox.exec.call_args_list[-1].kwargs == {"lang": "javascript"}
        assert sandbox.exec.call_args_list[-1].args[0] == "s2"
        assert [idx for idx, _, _ in current.ledger] == [1, 2]


def test_disk_limit_stop_is_cant_verify_with_the_disk_reason_not_too_slow() -> None:
    class DiskFull:
        restarts = 0

        def start(self, packages: list[str], npm_packages: list[str] | None = None) -> Environment:
            return Environment()

        def exec(self, step_id: str, code: str, *, lang: str = "python") -> ExecResult:
            if step_id == "s1":
                return ExecResult(id=step_id, status="ok")
            raise SandboxDiskLimit("The sandbox used more than 8192 MB of disk and was stopped.")

        def restart(self, replay: list[tuple[StepKind, str]]) -> None:
            self.restarts += 1

        def close(self) -> None:
            pass

    sandbox = DiskFull()
    with CheckSession(sandbox, Settings(_env_file=None)) as session:
        session.start([])
        decision = session.run(step(0, "open('big', 'wb').write(b'x')"))
        assert decision.label == Label.CANT_VERIFY
        assert decision.reason == "The sandbox used more than 8192 MB of disk and was stopped."
        patched = step(1, "x = 1")
        session.run(patched)
        _, decision, verdict = session.try_patch(patched, "y = 2", 1)
        assert decision.label == Label.CANT_VERIFY
        assert "of disk" in decision.reason
        assert verdict == PatchVerdict.FAILED
    assert sandbox.restarts >= 2
