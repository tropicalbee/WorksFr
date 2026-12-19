"""Docker CLI adapter; tutorial code is sent only to the container runner."""

import json
import logging
import math
import queue
import re
import subprocess
import threading
import time
from collections.abc import Callable
from pathlib import Path
from secrets import token_hex
from types import TracebackType
from typing import BinaryIO, Protocol, Self, TypeVar
from urllib.parse import urlsplit

from pydantic import ValidationError

from app.config import Settings
from app.models import Environment, ExecResult, ProbeResult, StepKind
from app.packages import NPM_PACKAGE_NAME, normalize
from app.repair.evidence import PYPI_ORIGIN
from app.sandbox.interface import (
    SandboxDiskLimit,
    SandboxError,
    SandboxTampering,
    SandboxTimeLimit,
    StepTimeoutError,
)

logger = logging.getLogger(__name__)

MAX_REPLY_BYTES = 1024 * 1024
EXTRA_REPLY_WAIT_SECONDS = 0.01
PACKAGE_NAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]*", re.ASCII)
NPM_VERSION = re.compile(
    r"(?:0|[1-9]\d*)(?:\.(?:0|[1-9]\d*)){2}"
    r"(?:-[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)*)?"
    r"(?:\+[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)*)?",
    re.ASCII,
)
WORK_DIR = "/home/sandbox/work"
VERSION_CODE = (
    "import importlib.metadata as m, json; "
    "print(json.dumps({d.metadata['Name']: d.version for d in m.distributions() "
    "if d.metadata['Name']}))"
)
NPM_VERSION_CODE = """
const fs = require('node:fs');
const versions = [];
for (const name of process.argv.slice(1)) {
    try {
        const metadata = JSON.parse(fs.readFileSync(`node_modules/${name}/package.json`, 'utf8'));
        versions.push([name, metadata.version]);
    } catch (error) {
        if (error.code !== 'ENOENT') throw error;
    }
}
console.log(JSON.stringify(Object.fromEntries(versions)));
"""
Result = TypeVar("Result", ExecResult, ProbeResult)

# The install phase has no route out except this proxy, which only tunnels HTTPS to
# the package hosts. It runs the video proxy's script from the sandbox image.
EGRESS_SCRIPT = Path(__file__).resolve().parents[3] / "video-tools" / "egress_proxy.py"
PROXY_SCRIPT = "/opt/egress_proxy.py"
PROXY_ALIAS = "proxy"
PROXY_PORT = 3128
PROXY_TIMEOUT_MARGIN_SECONDS = 60  # outlives the check so it never ends first
BASE_INDEX_HOSTS = ("pypi.org", "files.pythonhosted.org", "registry.npmjs.org")
READY_ATTEMPTS = 10
NETWORK_RM_ATTEMPTS = 3
RETRY_SECONDS = 0.5
DISK_POLL_SECONDS = 3.0
_sleep = time.sleep

DOCKER_UNAVAILABLE = "WorksFr needs Docker to run the code. Start Docker Desktop and try again."
_MISSING_IMAGE = "The sandbox image isn't built yet. Run: docker build -t worksfr-sandbox sandbox/"
_STARTUP_FAILURE = "The sandbox couldn't start. The details are in the backend log."


def sweep_stale_sandboxes(
    settings: Settings, *, run: Callable[..., subprocess.CompletedProcess[str]] = subprocess.run
) -> None:
    """Prune old stopped containers and unused networks, leaving new/running resources alone."""
    for resource in ("container", "network"):
        try:
            result = run(
                [
                    "docker",
                    resource,
                    "prune",
                    "-f",
                    "--filter",
                    "label=worksfr=1",
                    "--filter",
                    "until=10m",
                ],
                timeout=30,
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                check=False,
            )
            result.check_returncode()
        except Exception as exc:
            logger.warning("Could not remove old sandbox %ss (%s).", resource, type(exc).__name__)


def _index_host(url: str) -> str | None:
    """The host of a package index the CONNECT-only proxy can reach, else None."""
    try:
        parts = urlsplit(url)
        port = parts.port
    except ValueError:
        return None
    if parts.scheme != "https" or port not in (None, 443):
        return None
    return parts.hostname


def allowed_install_hosts(settings: Settings) -> list[str]:
    """Every host the install-phase proxy may tunnel to. The one place the list is built."""
    hosts = list(BASE_INDEX_HOSTS)
    for url in settings.sandbox_package_indexes.values():
        host = _index_host(url)
        if host is not None and host not in hosts:
            hosts.append(host)
    return hosts


def _docker_failure_message(
    result: subprocess.CompletedProcess[str], image: str | None
) -> str | None:
    output = f"{result.stderr or ''}\n{result.stdout or ''}".casefold()
    if (
        "cannot connect to the docker daemon" in output
        or "failed to connect to the docker api" in output
        or "if the daemon is running" in output
        or "is the docker daemon running" in output
        or "error during connect:" in output
        or "docker: command not found" in output
    ):
        return DOCKER_UNAVAILABLE
    if image is not None and image.partition(":")[0] == "worksfr-sandbox":
        if any(
            "worksfr-sandbox" in line
            and any(
                phrase in line
                for phrase in ("unable to find image", "pull access denied", "no such image")
            )
            for line in output.splitlines()
        ):
            return _MISSING_IMAGE
    return _STARTUP_FAILURE if image is not None else None


class RunnerProcess(Protocol):
    stdin: BinaryIO | None
    stdout: BinaryIO | None

    def kill(self) -> None: ...
    def wait(self, timeout: float) -> int: ...


class CommandRunner(Protocol):
    def run(self, args: list[str], timeout: float) -> subprocess.CompletedProcess[str]: ...
    def popen(self, args: list[str]) -> RunnerProcess: ...


class SubprocessCommands:
    def run(self, args: list[str], timeout: float) -> subprocess.CompletedProcess[str]:
        return subprocess.run(
            args,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=timeout,
            check=False,
        )

    def popen(self, args: list[str]) -> subprocess.Popen[bytes]:
        return subprocess.Popen(
            args,
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
        )


class DiskWatcher:
    """Polls a container's writable-layer size and stops the container above the limit.

    `docker inspect --size` takes about half a second, so it runs here and not after steps.
    """

    def __init__(
        self,
        commands: CommandRunner,
        container: str,
        limit_mb: int,
        on_exceeded: Callable[[], None],
        poll_seconds: float = DISK_POLL_SECONDS,
    ) -> None:
        self._commands = commands
        self._container = container
        self._limit_bytes = limit_mb * 1024 * 1024
        self._on_exceeded = on_exceeded
        self._poll_seconds = poll_seconds
        self._stop = threading.Event()
        self._thread = threading.Thread(target=self._loop, daemon=True)

    def start(self) -> None:
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()
        if self._thread.is_alive() and self._thread is not threading.current_thread():
            self._thread.join(timeout=5)

    def _loop(self) -> None:
        while not self._stop.wait(self._poll_seconds):
            if self.check():
                return

    def check(self) -> bool:
        """One poll. True when the limit was passed and the container was stopped."""
        try:
            result = self._commands.run(
                ["docker", "inspect", "--size", "--format", "{{.SizeRw}}", self._container],
                timeout=10,
            )
            size = int(result.stdout.strip()) if result.returncode == 0 else None
        except Exception:
            # The container may already be gone, or Docker busy. The next poll tries again.
            return False
        if size is None or size <= self._limit_bytes:
            return False
        self._on_exceeded()
        return True


class DockerSandbox:
    def __init__(
        self,
        settings: Settings,
        check_id: str,
        run: CommandRunner | None = None,
        *,
        measure_package: Callable[[str, str | None], int | None] | None = None,
        disk_poll_seconds: float = DISK_POLL_SECONDS,
    ) -> None:
        if not PACKAGE_NAME.fullmatch(check_id):
            raise SandboxError("Invalid check identifier")
        self.settings = settings
        self._check_id = check_id
        self._commands = run if run is not None else SubprocessCommands()
        self._measure_package = measure_package
        self._disk_poll_seconds = disk_poll_seconds
        self._watcher: DiskWatcher | None = None
        self._disk_stopped = False
        self._network: str | None = None
        self._proxy: str | None = None
        self._generation = 0
        self._container: str | None = None
        self._process: RunnerProcess | None = None
        self._replies: queue.Queue[bytes | Exception] | None = None
        self._packages: list[str] = []
        self._npm_packages: list[str] = []
        self._deadline: float | None = None
        self._usable = False
        self._initial_environment: Environment | None = None
        self._pinned_restart = False
        # Ids of execs in this container whose reply said they left threads running.
        self._thread_leavers: list[str] = []

    def _deadline_passed(self) -> bool:
        return self._deadline is not None and time.monotonic() >= self._deadline

    def _time_left(self, timeout: float) -> float:
        if self._deadline is None:
            return timeout
        remaining = self._deadline - time.monotonic()
        if remaining <= 0:
            raise SandboxTimeLimit("Whole-check timeout exceeded")
        return min(timeout, remaining)

    def _run(self, args: list[str], timeout: float = 60) -> subprocess.CompletedProcess[str]:
        try:
            return self._commands.run(args, timeout=self._time_left(timeout))
        except (OSError, subprocess.SubprocessError) as exc:
            if isinstance(exc, subprocess.TimeoutExpired) and self._deadline_passed():
                raise SandboxTimeLimit("Whole-check timeout exceeded") from None
            raise SandboxError(
                f"Docker command failed: {type(exc).__name__}",
                user_message=DOCKER_UNAVAILABLE if isinstance(exc, FileNotFoundError) else None,
            ) from None

    def _require_success(
        self, result: subprocess.CompletedProcess[str], action: str, *, image: str | None = None
    ) -> None:
        if result.returncode:
            raise SandboxError(
                f"{action} failed (exit {result.returncode})",
                user_message=_docker_failure_message(result, image),
                stderr=(result.stderr or "") if image is not None else "",
            )

    def _disk_error(self) -> SandboxDiskLimit:
        return SandboxDiskLimit(
            f"The sandbox used more than {self.settings.sandbox_disk_limit_mb} MB of disk "
            "and was stopped."
        )

    def _disk_stop(self) -> None:
        """Runs on the watcher thread. The flag is set before the kill, so a step that sees
        the container die also sees the reason."""
        self._disk_stopped = True
        self._kill_container()

    def _raise_if_disk_stopped(self) -> None:
        if self._disk_stopped:
            raise self._disk_error()

    def _proxy_env(self, *, npm: bool = False) -> list[str]:
        url = f"http://{PROXY_ALIAS}:{PROXY_PORT}"
        names = ["HTTPS_PROXY", "HTTP_PROXY"]
        if npm:
            names += ["npm_config_https_proxy", "npm_config_proxy"]
        return [arg for name in names for arg in ("-e", f"{name}={url}")]

    def _install(self, args: list[str]) -> bool:
        try:
            result = self._commands.run(args, timeout=self._time_left(300))
        except subprocess.TimeoutExpired:
            if self._deadline_passed():
                raise SandboxTimeLimit("Whole-check timeout exceeded") from None
            return False
        # A disk stop kills the container, which would look like a failed install.
        self._raise_if_disk_stopped()
        return result.returncode == 0

    def _proxy_run_args(self, proxy: str) -> list[str]:
        # Starts on the default bridge, the only container with a route out. It joins the
        # internal network afterwards, so the sandbox never gets a bridge of its own.
        hosts = ",".join(allowed_install_hosts(self.settings))
        return [
            "docker",
            "run",
            "-d",
            "--rm",
            "--name",
            proxy,
            "--network",
            "bridge",
            "--user",
            "10001:10001",
            "--read-only",
            "--cap-drop",
            "ALL",
            "--security-opt",
            "no-new-privileges",
            "--memory",
            "256m",
            "--memory-swap",
            "256m",
            "--cpus",
            "1",
            "--pids-limit",
            "128",
            "--pull",
            "never",
            "--label",
            "worksfr=1",
            "-e",
            f"EGRESS_ALLOWED_SUFFIXES={hosts}",
            "--mount",
            f"type=bind,source={EGRESS_SCRIPT},target={PROXY_SCRIPT},readonly",
            "--",
            self.settings.sandbox_image,
            "timeout",
            str(self.settings.check_timeout_seconds + PROXY_TIMEOUT_MARGIN_SECONDS),
            "python",
            PROXY_SCRIPT,
        ]

    def _start_egress(self, name: str) -> str:
        """Create the internal network and the proxy, and wait until the proxy answers."""
        image = self.settings.sandbox_image
        # Names are recorded first so a half-made stack is still torn down.
        network = self._network = f"{name}-net"
        create = ["docker", "network", "create", "--internal", "--label", "worksfr=1", network]
        self._require_success(self._run(create, timeout=15), "Network creation", image=image)
        proxy = self._proxy = f"{name}-proxy"
        self._require_success(
            self._run(self._proxy_run_args(proxy), timeout=30), "Egress proxy startup", image=image
        )
        join = ["docker", "network", "connect", "--alias", PROXY_ALIAS, network, proxy]
        self._require_success(self._run(join, timeout=15), "Egress proxy network join")
        probe = f"import socket; socket.create_connection(('127.0.0.1', {PROXY_PORT}), 2).close()"
        for attempt in range(READY_ATTEMPTS):
            if not self._run(["docker", "exec", proxy, "python", "-c", probe], 5).returncode:
                return network
            if attempt + 1 < READY_ATTEMPTS:
                _sleep(RETRY_SECONDS)
        raise SandboxError("The egress proxy did not become ready")

    def _teardown_egress(self) -> None:
        """Proxy first, then the network. The sandbox must already be gone or disconnected."""
        proxy, self._proxy = self._proxy, None
        network, self._network = self._network, None
        if proxy is not None:
            try:
                self._commands.run(["docker", "rm", "-f", proxy], timeout=10)
            except Exception:
                pass
        if network is not None:
            # A removed container can take a moment to detach, so retry a few times.
            for attempt in range(NETWORK_RM_ATTEMPTS):
                try:
                    if not self._commands.run(["docker", "network", "rm", network], 10).returncode:
                        return
                except Exception:
                    pass
                if attempt + 1 < NETWORK_RM_ATTEMPTS:
                    _sleep(RETRY_SECONDS)

    def _failed_installs(self, command: list[str], packages: list[str]) -> list[str]:
        if not packages or self._install([*command, *packages]):
            return []
        return [package for package in packages if not self._install([*command, package])]

    def _python_installs(
        self, command: list[str], packages: list[str], baseline: Environment | None
    ) -> list[str]:
        by_index: dict[str | None, list[str]] = {}
        for package in packages:
            index = self.settings.sandbox_package_indexes.get(normalize(package))
            spec = f"{package}=={baseline.versions[package]}" if baseline else package
            by_index.setdefault(index, []).append(spec)
        failed = []
        for index, specs in by_index.items():
            if index is not None and _index_host(index) is None:
                # The proxy only tunnels HTTPS on 443, and no hole is opened for this index.
                logger.warning("A package index is not https on port 443, so its packages fail.")
                if baseline is not None:
                    raise SandboxError("environment could not be reproduced: index unreachable")
                failed.extend(specs)
                continue
            pip = [*command]
            if index is not None:
                pip.extend(["--index-url", index, "--extra-index-url", f"{PYPI_ORIGIN}/simple"])
            if baseline is None:
                failed.extend(self._failed_installs([*pip, "--upgrade"], specs))
            elif not self._install([*pip, *specs]):
                raise SandboxError("environment could not be reproduced: pinned install failed")
        return failed

    def _oversized_packages(self, packages: list[str]) -> dict[str, int]:
        if self._measure_package is None:
            return {}
        skipped = {}
        for package in packages:
            self._time_left(60)
            name = normalize(package)
            size = self._measure_package(name, self.settings.sandbox_package_indexes.get(name))
            if size is not None and size > self.settings.sandbox_max_package_mb * 1024**2:
                skipped[name] = math.ceil(size / 1024**2)
        return skipped

    def _prepare_npm(
        self, name: str, packages: list[str], baseline: Environment | None
    ) -> tuple[dict[str, str], list[str]]:
        command = ["docker", "exec", "-w", WORK_DIR, name]
        env = self._proxy_env(npm=True)
        install = [
            "docker",
            "exec",
            *env,
            "-w",
            WORK_DIR,
            name,
            "npm",
            "install",
            "--ignore-scripts",
            "--no-audit",
            "--no-fund",
        ]
        if baseline is None:
            valid, failed = [], []
            for package in dict.fromkeys(packages):
                (valid if NPM_PACKAGE_NAME.fullmatch(package) else failed).append(package)
            failed.extend(self._failed_installs(install, valid))
            requested = [package for package in valid if package not in failed]
        else:
            requested = list(baseline.npm_versions)
            failed = list(baseline.failed_npm_packages)
            pins = [f"{package}@{baseline.npm_versions[package]}" for package in requested]
            if pins and not self._install([*install, *pins]):
                raise SandboxError("environment could not be reproduced: pinned npm install failed")

        if not requested:
            return {}, failed
        metadata = self._run([*command, "node", "-e", NPM_VERSION_CODE, "--", *requested])
        self._require_success(metadata, "npm version inspection")
        versions = json.loads(metadata.stdout)
        if not isinstance(versions, dict) or not all(
            package in requested and isinstance(version, str) and NPM_VERSION.fullmatch(version)
            for package, version in versions.items()
        ):
            raise SandboxError("Invalid npm version metadata")
        if baseline is not None and versions != baseline.npm_versions:
            raise SandboxError("environment could not be reproduced: installed npm versions differ")
        failed.extend(package for package in requested if package not in versions)
        return versions, failed

    def start(self, packages: list[str], npm_packages: list[str] | None = None) -> Environment:
        if self._container is not None:
            raise SandboxError("Sandbox already started")
        self._packages = list(packages)
        self._npm_packages = list(npm_packages or ())
        if self._deadline is None:
            self._deadline = time.monotonic() + self.settings.check_timeout_seconds
        valid, failed = [], []
        for package in dict.fromkeys(packages):
            (valid if PACKAGE_NAME.fullmatch(package) else failed).append(package)
        self._generation += 1
        self._container = f"worksfr-{self._check_id}-{self._generation}"
        name = self._container
        # The container allows the larger install limit; the runner lowers it to the tutorial one.
        container_file_limit = (
            max(self.settings.sandbox_install_file_size_mb, self.settings.sandbox_file_size_mb)
            * 1024
            * 1024
        )
        image = self.settings.sandbox_image
        gpu_args = []
        if gpus := self.settings.sandbox_gpus:
            # Docker parses this flag as CSV, so keep multiple device IDs in one field.
            gpu_args = ["--gpus", f'"{gpus}"' if "," in gpus else gpus]
            image = self.settings.sandbox_gpu_image or image
        try:
            network = self._start_egress(name)
            self._require_success(
                self._run(
                    [
                        "docker",
                        "run",
                        "-d",
                        "--name",
                        name,
                        "--label",
                        "worksfr=1",
                        "--memory",
                        self.settings.sandbox_memory,
                        "--memory-swap",
                        self.settings.sandbox_memory,
                        "--ulimit",
                        f"fsize={container_file_limit}:{container_file_limit}",
                        "--tmpfs",
                        f"/tmp:rw,exec,nosuid,nodev,size={self.settings.sandbox_tmpfs_mb}m,mode=1777",
                        "--cpus",
                        str(self.settings.sandbox_cpus),
                        "--pids-limit",
                        str(self.settings.sandbox_pids_limit),
                        "--cap-drop",
                        "ALL",
                        "--security-opt",
                        "no-new-privileges",
                        "--user",
                        "sandbox",
                        "--network",
                        network,
                        *gpu_args,
                        image,
                        "sleep",
                        "infinity",
                    ]
                ),
                "Container startup",
                image=image,
            )
            self._disk_stopped = False
            self._watcher = DiskWatcher(
                self._commands,
                name,
                self.settings.sandbox_disk_limit_mb,
                self._disk_stop,
                self._disk_poll_seconds,
            )
            self._watcher.start()
            baseline = self._initial_environment if self._pinned_restart else None
            pip = ["docker", "exec", *self._proxy_env(), name, "pip", "install"]
            if baseline is not None:
                requested = [p for p in baseline.versions if p not in baseline.failed_packages]
                self._python_installs(pip, requested, baseline)
                failed = list(baseline.failed_packages)
                skipped = baseline.skipped_packages
            else:
                skipped = self._oversized_packages(valid)
                failed.extend(package for package in valid if normalize(package) in skipped)
                valid = [package for package in valid if normalize(package) not in skipped]
                failed.extend(self._python_installs(pip, valid, None))
            versions = self._run(["docker", "exec", name, "python", "-c", VERSION_CODE])
            self._require_success(versions, "Version inspection")
            installed = json.loads(versions.stdout)
            if not isinstance(installed, dict) or not all(
                isinstance(key, str) and isinstance(value, str) for key, value in installed.items()
            ):
                raise SandboxError("Invalid installed-version metadata")
            npm_versions, failed_npm = self._prepare_npm(name, self._npm_packages, baseline)
            disconnected = self._run(["docker", "network", "disconnect", network, name])
            self._require_success(disconnected, "Network disconnect")
            self._teardown_egress()
            self._process = self._commands.popen(
                [
                    "docker",
                    "exec",
                    "-i",
                    "-e",
                    f"WORKSFR_FILE_SIZE_BYTES={self.settings.sandbox_file_size_mb * 1024 * 1024}",
                    name,
                    "python",
                    "-u",
                    "/opt/worksfr/runner.py",
                ]
            )
            ready = json.loads(
                self._exchange(None, self._time_left(self.settings.step_timeout_seconds))
            )
            if (
                not isinstance(ready, dict)
                or ready.get("op") != "ready"
                or not isinstance(ready.get("python"), str)
            ):
                raise SandboxError("Runner did not send a valid ready message")
            self._usable = True
            normalized = {normalize(key): value for key, value in installed.items()}
            requested_versions = {
                package: normalized[normalize(package)]
                for package in valid
                if normalize(package) in normalized
            }
            if baseline is not None:
                if any(
                    requested_versions.get(key) != value for key, value in baseline.versions.items()
                ):
                    raise SandboxError(
                        "environment could not be reproduced: installed versions differ"
                    )
                return baseline.model_copy(deep=True)
            environment = Environment(
                versions=requested_versions,
                failed_packages=failed,
                skipped_packages=skipped,
                npm_versions=npm_versions,
                failed_npm_packages=failed_npm,
            )
            if self._initial_environment is None:
                self._initial_environment = environment.model_copy(deep=True)
            return environment
        except Exception as exc:
            self.close()
            if isinstance(exc, SandboxDiskLimit):
                raise SandboxError(
                    "Disk limit passed during install", user_message=str(exc)
                ) from None
            if isinstance(exc, SandboxError):
                if exc.user_message is None:
                    exc.user_message = _STARTUP_FAILURE
                raise
            raise SandboxError(
                f"Sandbox preparation failed: {type(exc).__name__}",
                user_message=DOCKER_UNAVAILABLE
                if isinstance(exc, FileNotFoundError)
                else _STARTUP_FAILURE,
            ) from None

    def _exchange(self, request: dict[str, str] | None, timeout: float) -> bytes:
        process = self._process
        if process is None or process.stdin is None or process.stdout is None:
            raise SandboxError("Runner is not running")
        if self._replies is None:
            self._replies = queue.Queue(maxsize=2)
            replies = self._replies
            stdout = process.stdout

            def read_replies() -> None:
                try:
                    while line := stdout.readline(MAX_REPLY_BYTES + 1):
                        replies.put_nowait(line)
                    replies.put_nowait(b"")
                except queue.Full:
                    # Two unanswered replies already let the receiver detect an extra message.
                    return
                except Exception as exc:
                    try:
                        replies.put_nowait(exc)
                    except queue.Full:
                        pass

            threading.Thread(target=read_replies, daemon=True).start()
        replies = self._replies

        def communicate() -> None:
            try:
                if request is not None:
                    data = (json.dumps(request) + "\n").encode("utf-8")
                    process.stdin.write(data)
                    process.stdin.flush()
            except Exception as exc:
                try:
                    replies.put_nowait(exc)
                except queue.Full:
                    pass

        if request is not None:
            threading.Thread(target=communicate, daemon=True).start()
        try:
            line = replies.get(timeout=timeout)
        except queue.Empty:
            self._raise_if_disk_stopped()
            self._kill_container()
            raise StepTimeoutError("Sandbox runner exceeded the step timeout") from None
        if isinstance(line, Exception) or not line:
            self._raise_if_disk_stopped()
        if isinstance(line, Exception):
            raise SandboxError(f"Runner communication failed: {type(line).__name__}") from None
        if not line:
            raise SandboxError("Runner exited without a reply")
        if len(line) > MAX_REPLY_BYTES or not line.endswith(b"\n"):
            raise SandboxTampering("Runner reply exceeds 1 MB or is not a complete line")
        if request is not None:
            try:
                extra = replies.get(timeout=EXTRA_REPLY_WAIT_SECONDS)
            except queue.Empty:
                pass
            else:
                if extra:
                    raise SandboxTampering("Runner sent more than one reply")
        return line

    def _request(self, request: dict[str, str], schema: type[Result]) -> Result:
        if not self._usable:
            self._raise_if_disk_stopped()
            raise SandboxError("Runner is not ready; start or restart the sandbox")
        try:
            request = {**request, "nonce": token_hex(16)}
            line = self._exchange(request, self._time_left(self.settings.step_timeout_seconds))
            envelope = json.loads(line)
            if (
                not isinstance(envelope, dict)
                or envelope.get("id") != request["id"]
                or envelope.get("nonce") != request["nonce"]
            ):
                raise SandboxTampering("Runner reply does not match the pending request")
            result = schema.model_validate(envelope)
            if result.error is not None and result.error.type == "ProtocolError":
                raise SandboxError("Runner reported a protocol error")
            # Only a reply that passed every check above is trusted to say this.
            if isinstance(threads := envelope.get("background_threads"), int) and threads > 0:
                self._thread_leavers.append(request["id"])
            return result
        except (ValidationError, ValueError):
            self._kill_container()
            raise SandboxTampering(
                "Runner sent an invalid reply", background_step=self._latest_thread_leaver()
            ) from None
        except SandboxTampering as exc:
            exc.background_step = self._latest_thread_leaver()
            self._kill_container()
            raise
        except SandboxError:
            self._kill_container()
            raise

    def _latest_thread_leaver(self) -> str | None:
        return self._thread_leavers[-1] if self._thread_leavers else None

    def exec(self, step_id: str, code: str, *, lang: str = "python") -> ExecResult:
        if lang == StepKind.REPL:
            lang = StepKind.PYTHON
        return self._request({"op": "exec", "id": step_id, "code": code, "lang": lang}, ExecResult)

    def probe(
        self, probe_id: str, target: str, name: str, *, lang: str = "python", package: str = ""
    ) -> ProbeResult:
        request = {"op": "probe", "id": probe_id, "target": target, "name": name}
        if lang != "python":
            if not NPM_PACKAGE_NAME.fullmatch(package):
                raise SandboxError("Expected an npm package name")
            request.update(lang=lang, package=package)
        return self._request(request, ProbeResult)

    def restart(self, replay: list[tuple[StepKind, str]]) -> None:
        packages = list(self._packages)
        npm_packages = list(self._npm_packages)
        self.close()
        self._pinned_restart = True
        try:
            self.start(packages, npm_packages)
        finally:
            self._pinned_restart = False
        for index, (kind, code) in enumerate(replay):
            self.exec(f"replay-{index}", code, lang=kind)

    def _kill_container(self) -> None:
        self._usable = False
        if self._container is not None:
            try:
                self._commands.run(["docker", "kill", self._container], timeout=10)
            except Exception:
                pass

    def close(self) -> None:
        self._usable = False
        self._replies = None
        self._thread_leavers = []
        watcher, self._watcher = self._watcher, None
        if watcher is not None:
            watcher.stop()
        process, self._process = self._process, None
        name, self._container = self._container, None
        if process is not None:
            try:
                process.kill()
                process.wait(timeout=5)
            except Exception:
                pass
            for stream in (process.stdin, process.stdout):
                if stream is not None:
                    try:
                        stream.close()
                    except Exception:
                        pass
        if name is not None:
            try:
                self._commands.run(["docker", "rm", "-f", name], timeout=10)
            except Exception:
                pass
        self._teardown_egress()

    def __enter__(self) -> Self:
        return self

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        tb: TracebackType | None,
    ) -> None:
        self.close()
