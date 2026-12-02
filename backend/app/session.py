"""Run and replay steps while keeping sandbox mechanics out of the pipeline."""

import re
import time
from collections.abc import Callable, Collection
from dataclasses import dataclass
from types import TracebackType
from typing import Self

from app.config import Settings
from app.labels import (
    CASCADE_PREFIX,
    REASON_BACKGROUND_THREAD,
    REASON_GPU,
    REASON_TAMPERING,
    cascade_decision,
    cascade_source,
    declared_names,
    judge_patch,
    label_step,
    missing_name,
    precheck,
    replaced_error_name,
)
from app.models import (
    CantVerifyCode,
    Environment,
    ErrorInfo,
    ExecResult,
    Label,
    LabelDecision,
    PatchVerdict,
    ProbeResult,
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
from app.step import Step

# Exec ids the sandbox reports for a step that left threads running: a normal run, a repair
# attempt, or the position of a step in a replay.
STEP_REQUEST_ID = re.compile(r"s(\d+)(?:-a\d+)?")
REPLAY_REQUEST_ID = re.compile(r"replay-(\d+)")


class CheckTimeoutError(Exception):
    """The whole-check time budget has expired."""


@dataclass(frozen=True)
class ReplacedBindings:
    idx: int
    names: tuple[str, ...]
    code: str


class CheckSession:
    def __init__(
        self,
        sandbox: Sandbox,
        settings: Settings,
        *,
        clock: Callable[[], float] = time.monotonic,
        guessed_packages: Collection[str] = (),
        c_system_headers: Collection[str] = (),
    ) -> None:
        self.sandbox, self.settings, self._clock = sandbox, settings, clock
        self._guessed_packages = tuple(guessed_packages)
        self._c_system_headers = frozenset(c_system_headers)
        self._environment: Environment | None = None
        self._deadline: float | None = None
        self._ledger: list[tuple[int, StepKind, str]] = []
        self._unbound: dict[str, int] = {}
        self._replaced: dict[str, ReplacedBindings] = {}
        self._other_unbound: dict[tuple[StepKind, str], int] = {}
        self._unverified_sources: set[int] = set()
        self._probe_id = 0
        self._closed = False
        self._steps: dict[int, Step] = {}
        self._replayed: list[int] = []
        self._relabeled: list[Step] = []

    @property
    def environment(self) -> Environment:
        if self._environment is None:
            raise SandboxError("Session has not started")
        return self._environment

    @property
    def ledger(self) -> list[tuple[int, StepKind, str]]:
        return list(self._ledger)

    def _check_deadline(self) -> None:
        if self._deadline is not None and self._clock() >= self._deadline:
            raise CheckTimeoutError("The check exceeded its time limit")

    def seconds_left(self) -> float | None:
        """Seconds until the check deadline, or None before the session has started."""
        if self._deadline is None:
            return None
        return self._deadline - self._clock()

    def start(self, packages: list[str], npm_packages: list[str] | None = None) -> Environment:
        self._check_deadline()
        self._deadline = self._clock() + self.settings.check_timeout_seconds
        self._environment = self.sandbox.start(packages, npm_packages=npm_packages)
        self._check_deadline()
        return self.environment

    def _restart(self, ledger: list[tuple[int, StepKind, str]]) -> None:
        self._check_deadline()
        self._replayed = [idx for idx, _, _ in ledger]
        self.sandbox.restart([(kind, code) for _, kind, code in ledger])
        self._check_deadline()

    def take_relabeled(self) -> list[Step]:
        """Earlier steps whose label changed after they ran, so the owner can report them again."""
        relabeled, self._relabeled = self._relabeled, []
        return relabeled

    def _background_culprit(self, exc: SandboxTampering, current: Step) -> Step | None:
        """The earlier step that left the thread that most likely wrote the bad reply."""
        named = exc.background_step or ""
        if match := STEP_REQUEST_ID.fullmatch(named):
            idx = int(match[1])
        elif (match := REPLAY_REQUEST_ID.fullmatch(named)) and int(match[1]) < len(self._replayed):
            idx = self._replayed[int(match[1])]
        else:
            return None
        culprit = self._steps.get(idx)
        return culprit if culprit is not None and culprit.idx != current.idx else None

    def _blame_background_thread(self, culprit: Step) -> None:
        decision = LabelDecision(
            label=Label.CANT_VERIFY,
            reason=REASON_BACKGROUND_THREAD,
            reason_code=CantVerifyCode.OTHER,
        )
        culprit.record_run(culprit.result, decision)
        # Its code must not run again: replaying it would start the same thread.
        self._ledger[:] = [entry for entry in self._ledger if entry[0] != culprit.idx]
        self._record_unbound(culprit, decision)
        if culprit not in self._relabeled:
            self._relabeled.append(culprit)

    def _exec(self, step: Step, code: str, lang: str) -> ExecResult:
        request_id = f"s{step.idx}"
        try:
            return self.sandbox.exec(request_id, code, lang=lang)
        except SandboxTampering as exc:
            culprit = self._background_culprit(exc, step)
            if culprit is None:
                raise
        # The forged reply came from a thread an earlier step left behind, so this step is
        # innocent. The container is already replaced; run this step again after a replay
        # that leaves the blamed step out. A second forgery is blamed on this step.
        self._blame_background_thread(culprit)
        self._restart(self._ledger)
        return self.sandbox.exec(request_id, code, lang=lang)

    def _require_latest(self, step: Step) -> None:
        # Repairs happen right after a step runs, so its entry is the last in the ledger.
        # A real check, not an assert, so it survives `python -O`.
        if step.is_python:
            latest = bool(self._ledger) and self._ledger[-1][0] == step.idx
        else:
            # A failed JavaScript, TypeScript, C or C++ step leaves no ledger entry.
            latest = all(idx < step.idx for idx, _, _ in self._ledger)
        if not latest:
            raise RuntimeError("Only the most recently run step can be repaired")

    @staticmethod
    def _check_protocol(result: ExecResult | ProbeResult) -> None:
        if result.error is not None and result.error.type == "ProtocolError":
            raise SandboxError("Runner protocol error")

    def _record_unbound(
        self, step: Step, decision: LabelDecision, result: ExecResult | None = None
    ) -> None:
        if not step.is_python:
            self._record_other_unbound(step, decision, result)
            return
        if decision.label not in (Label.BROKEN, Label.CANT_VERIFY):
            return
        for name in step.bound_names():
            self._unbound.setdefault(name, step.idx)
        if decision.label == Label.CANT_VERIFY:
            self._unverified_sources.add(step.idx)

    def _record_other_unbound(
        self, step: Step, decision: LabelDecision, result: ExecResult | None
    ) -> None:
        kind = step.block.kind
        names = declared_names(step.executed_code or "", kind)
        if result is not None and result.status == "ok":
            # The code ran or compiled, so its names exist again for later steps.
            for name in names:
                self._other_unbound.pop((kind, name), None)
            return
        if decision.label not in (Label.BROKEN, Label.CANT_VERIFY):
            return
        for name in names:
            self._other_unbound.setdefault((kind, name), step.idx)
        if decision.label == Label.CANT_VERIFY:
            self._unverified_sources.add(step.idx)

    def _cascade(self, step: Step, result: ExecResult) -> LabelDecision | None:
        if step.is_python:
            name = self._replaced_name(step, result.error)
            if name is not None and (replacement := self._replaced.get(name)) is not None:
                return LabelDecision(
                    label=Label.CANT_VERIFY,
                    reason=f"{CASCADE_PREFIX}{replacement.idx + 1}, whose fix replaced {name}",
                    reason_code=CantVerifyCode.DEPENDS_ON_UNVERIFIED_STEP,
                )
            source = cascade_source(result.error, self._unbound)
        else:
            name = missing_name(result.error, step.block.kind)
            source = self._other_unbound.get((step.block.kind, name)) if name else None
        if source is None:
            return None
        return cascade_decision(
            source,
            Label.CANT_VERIFY if source in self._unverified_sources else Label.BROKEN,
            always_unverified=not step.is_python,
        )

    def _replaced_name(self, step: Step, error: ErrorInfo | None) -> str | None:
        return replaced_error_name(error, step.executed_code or "", step.idx, self._replaced)

    def replaced_bindings(self, step: Step) -> ReplacedBindings | None:
        name = self._replaced_name(step, step.result.error) if step.result else None
        return self._replaced.get(name) if name else None

    def run(self, step: Step) -> LabelDecision:
        self._check_deadline()
        if not step.runnable:
            raise ValueError("Step is not runnable")
        code = step.executed_code
        if code is None:
            raise ValueError("Step has no runnable code")
        self._steps[step.idx] = step
        kind = step.block.kind
        gpu_enabled = bool(self.settings.sandbox_gpus)
        decision = precheck(
            code, kind=kind, c_system_headers=self._c_system_headers, gpu_enabled=gpu_enabled
        )
        if decision is not None:
            step.record_run(None, decision)
            self._record_unbound(step, decision)
            return decision
        try:
            lang = StepKind.PYTHON.value if step.is_python else kind.value
            result = self._exec(step, code, lang)
        except (StepTimeoutError, SandboxTampering) as exc:
            self._restart(self._ledger)
            if isinstance(exc, SandboxDiskLimit):
                decision = LabelDecision(
                    label=Label.CANT_VERIFY, reason=str(exc), reason_code=CantVerifyCode.OTHER
                )
            elif isinstance(exc, SandboxTampering):
                decision = LabelDecision(
                    label=Label.CANT_VERIFY,
                    reason=REASON_TAMPERING,
                    reason_code=CantVerifyCode.OTHER,
                )
            else:
                decision = label_step(None, timed_out=True)
            step.record_run(None, decision)
            self._record_unbound(step, decision)
            return decision
        self._check_deadline()
        self._check_protocol(result)
        decision = self._cascade(step, result) or label_step(
            result,
            kind=kind,
            failed_packages=self.environment.failed_packages,
            skipped_packages=self.environment.skipped_packages,
            guessed_packages=self._guessed_packages,
            failed_npm_packages=self.environment.failed_npm_packages,
        )
        if gpu_enabled and decision.reason == REASON_GPU and result.error:
            decision = decision.model_copy(
                update={"reason": f"{REASON_GPU}: {result.error.message}"}
            )
        # Python can leave bindings behind on error. The other runners keep successful code.
        if step.is_python or result.status == "ok":
            self._ledger.append((step.idx, kind, code))
        step.record_run(result, decision)
        if self._replaced and step.is_python and result.status == "ok":
            for name in step.bound_names():
                self._replaced.pop(name, None)
        self._record_unbound(step, decision, result)
        return decision

    def try_patch(
        self, step: Step, code: str, attempt: int
    ) -> tuple[ExecResult | None, LabelDecision, PatchVerdict]:
        self._check_deadline()
        self._require_latest(step)
        kind = step.block.kind
        if not step.is_python:
            decision = precheck(
                code, kind=kind, c_system_headers=self._c_system_headers, gpu_enabled=False
            )
            if decision is not None:
                return None, decision, PatchVerdict.FAILED
        baseline = self._ledger[:-1] if step.is_python else list(self._ledger)
        self._restart(baseline)
        lang = StepKind.PYTHON.value if step.is_python else kind.value
        try:
            result = self.sandbox.exec(f"s{step.idx}-a{attempt}", code, lang=lang)
        except (StepTimeoutError, SandboxTampering) as exc:
            self._restart(baseline)
            if isinstance(exc, SandboxTampering):
                return (
                    None,
                    LabelDecision(
                        label=Label.CANT_VERIFY,
                        reason=REASON_TAMPERING,
                        reason_code=CantVerifyCode.OTHER,
                    ),
                    PatchVerdict.FAILED,
                )
            if isinstance(exc, SandboxDiskLimit):
                decision = LabelDecision(
                    label=Label.CANT_VERIFY, reason=str(exc), reason_code=CantVerifyCode.OTHER
                )
                return None, decision, PatchVerdict.FAILED
            decision, verdict = judge_patch(None, timed_out=True)
            return None, decision, verdict
        self._check_deadline()
        self._check_protocol(result)
        decision, verdict = judge_patch(
            result,
            kind=kind,
            failed_packages=self.environment.failed_packages,
            guessed_packages=self._guessed_packages,
        )
        return result, decision, verdict

    def accept(self, step: Step, attempt: RepairAttempt) -> None:
        self._check_deadline()
        self._require_latest(step)
        names = step.bound_names()
        old_code = step.executed_code or ""
        step.accept(attempt)
        if not step.is_python:
            self._accept_other(step, old_code, attempt)
            return
        unverified = step.is_python and attempt.verdict == PatchVerdict.FIXED_UNVERIFIED
        if step.is_python:
            bound = step.bound_names()
            for name in bound:
                self._replaced.pop(name, None)
            # An unverified patch stopped at an environment limit, so what it was meant to bind
            # was never bound. Later steps then depend on a step that couldn't be verified.
            removed = () if unverified else tuple(sorted(names - bound))
            replacement = ReplacedBindings(step.idx, removed, attempt.patched_code)
            for name in removed:
                self._replaced[name] = replacement
        self._ledger[-1] = (step.idx, step.block.kind, attempt.patched_code)
        if unverified:
            for name in names:
                self._unbound[name] = step.idx
            self._unverified_sources.add(step.idx)
            return
        for name in names:
            if self._unbound.get(name) == step.idx:
                self._unbound.pop(name)

    def _accept_other(self, step: Step, old_code: str, attempt: RepairAttempt) -> None:
        kind = step.block.kind
        # A failed step was never in the ledger. The fix runs now, so later steps can replay it.
        self._ledger.append((step.idx, kind, attempt.patched_code))
        for name in declared_names(old_code, kind) | declared_names(attempt.patched_code, kind):
            if self._other_unbound.get((kind, name)) == step.idx:
                self._other_unbound.pop((kind, name))

    def reset(self) -> None:
        self._check_deadline()
        self._restart(self._ledger)

    def probe(
        self, target: str, name: str, *, lang: str = StepKind.PYTHON.value, package: str = ""
    ) -> ProbeResult | None:
        try:
            self._check_deadline()
            self._probe_id += 1
            probe_id = f"p{self._probe_id}"
            if lang == StepKind.PYTHON.value:
                result = self.sandbox.probe(probe_id, target, name)
            else:
                result = self.sandbox.probe(probe_id, target, name, lang=lang, package=package)
            self._check_deadline()
            self._check_protocol(result)
            return result
        except (SandboxError, CheckTimeoutError):
            return None
        except StepTimeoutError:
            # The backend killed the container to stop a hanging probe. Bring it back.
            try:
                self._restart(self._ledger)
            except CheckTimeoutError:
                pass
            return None

    def close(self) -> None:
        if not self._closed:
            self._closed = True
            self.sandbox.close()

    def __enter__(self) -> Self:
        return self

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        tb: TracebackType | None,
    ) -> None:
        self.close()
