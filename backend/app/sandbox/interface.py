"""The interface the rest of the backend uses to talk to a check's sandbox.

`DockerSandbox` (task D1.7) implements it against a real container. Unit tests for
labeling and repair use a fake that implements the same methods.
"""

from typing import Protocol

from app.models import Environment, ExecResult, ProbeResult, StepKind


class StepTimeoutError(Exception):
    """A step ran past the step timeout. The container has been killed; call `restart`."""


class SandboxDiskLimit(StepTimeoutError):
    """The container wrote more than the disk limit and was stopped; call `restart`.

    `str(exc)` is the user-facing reason.
    """


class SandboxError(Exception):
    """The container could not be started, prepared or reached."""

    def __init__(
        self, detail: str = "", *, user_message: str | None = None, stderr: str = ""
    ) -> None:
        super().__init__(detail)
        self.user_message = user_message
        self.stderr = stderr


class SandboxTimeLimit(SandboxError):
    """The whole-check time limit ran out while the sandbox was working."""


class SandboxTampering(SandboxError):
    """The runner returned an unexpected or invalid protocol message.

    `background_step` is the id of the most recent earlier exec that left threads running
    in the container, or None. A thread like that is the likely writer of the bad message.
    Ids are `s<idx>`, `s<idx>-a<attempt>` or `replay-<position>`.
    """

    def __init__(
        self,
        detail: str = "",
        *,
        user_message: str | None = None,
        stderr: str = "",
        background_step: str | None = None,
    ) -> None:
        super().__init__(detail, user_message=user_message, stderr=stderr)
        self.background_step = background_step


class Sandbox(Protocol):
    def start(self, packages: list[str], npm_packages: list[str] | None = None) -> Environment:
        """Install pip and npm packages, cut the network, and start the runner.

        Record install failures in the environment and carry on without those packages.
        Raises SandboxError when the container itself can't be prepared.
        """
        ...

    def exec(self, step_id: str, code: str, *, lang: str = "python") -> ExecResult:
        """Run one step in the session namespace. Raises StepTimeoutError."""
        ...

    def probe(
        self, probe_id: str, target: str, name: str, *, lang: str = "python", package: str = ""
    ) -> ProbeResult: ...

    def restart(self, replay: list[tuple[StepKind, str]]) -> None:
        """Start a fresh container and rerun earlier steps by kind, in order."""
        ...

    def close(self) -> None:
        """Stop and remove the container. Safe to call more than once."""
        ...
