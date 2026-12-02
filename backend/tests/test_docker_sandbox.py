import json
import queue
import re
import subprocess
import threading
from typing import Any

import pytest

from app.config import Settings
from app.models import ExecResult, StepKind
from app.sandbox.docker_sandbox import (
    MAX_REPLY_BYTES,
    DiskWatcher,
    DockerSandbox,
    allowed_install_hosts,
)
from app.sandbox.interface import (
    SandboxDiskLimit,
    SandboxError,
    SandboxTampering,
    StepTimeoutError,
)

PROXY_URL = "http://proxy:3128"
PROXY_ENV = ["-e", f"HTTPS_PROXY={PROXY_URL}", "-e", f"HTTP_PROXY={PROXY_URL}"]
PROXY_ENV_NPM = [
    *PROXY_ENV,
    "-e",
    f"npm_config_https_proxy={PROXY_URL}",
    "-e",
    f"npm_config_proxy={PROXY_URL}",
]


def is_npm_install(args: list[str]) -> bool:
    return args[1] == "exec" and "npm" in args and "install" in args


def is_node_inspect(args: list[str]) -> bool:
    return args[1] == "exec" and "node" in args and "-e" in args


def sandbox_run(commands: "Commands") -> list[str]:
    return next(args for args in commands.calls if args[1] == "run" and "sleep" in args)


class Output:
    def __init__(self) -> None:
        self.lines: queue.Queue[bytes] = queue.Queue()
        self.lines.put(b'{"op":"ready","python":"3.12.0"}\n')

    def readline(self, limit: int) -> bytes:
        return self.lines.get()[:limit]

    def close(self) -> None:
        self.lines.put(b"")


class Input:
    def __init__(self, process: "Process") -> None:
        self.process = process

    def write(self, line: bytes) -> int:
        request = json.loads(line)
        self.process.requests.append(request)
        if self.process.reply is not None:
            reply = self.process.reply
            self.process.stdout.lines.put(reply)
        elif not self.process.silent:
            if request["op"] == "exec":
                response = {"id": request["id"], "status": "ok", "stdout": "hello"}
            else:
                response = {"id": request["id"], "status": "ok", "target_found": True}
            response["nonce"] = request["nonce"]
            if request["id"] in self.process.background:
                response["background_threads"] = 1
            self.process.stdout.lines.put(json.dumps(response).encode() + b"\n")
        if self.process.extra_reply:
            self.process.stdout.lines.put(self.process.extra_reply)
        return len(line)

    def flush(self) -> None:
        pass

    def close(self) -> None:
        pass


class Process:
    def __init__(self) -> None:
        self.stdout = Output()
        self.stdin = Input(self)
        self.requests: list[dict[str, Any]] = []
        self.reply: bytes | None = None
        self.extra_reply: bytes | None = None
        self.silent = False
        self.killed = False
        self.background: set[str] = set()

    def kill(self) -> None:
        self.killed = True
        self.stdout.close()

    def wait(self, timeout: float) -> int:
        return 0


class Commands:
    def __init__(self) -> None:
        self.calls: list[list[str]] = []
        self.processes: list[Process] = []
        self.disconnect_fails = False
        self.install_failures: set[tuple[str, ...]] = set()
        self.npm_install_failures: set[tuple[str, ...]] = set()
        self.npm_versions: dict[str, str] = {}
        self.next_background: set[str] = set()

    def run(self, args: list[str], timeout: float) -> subprocess.CompletedProcess[str]:
        self.calls.append(args)
        status, output = 0, ""
        if args[1:3] == ["network", "disconnect"] and self.disconnect_fails:
            status = 1
        if "pip" in args:
            packages = tuple(args[args.index("install") + 1 :])
            if packages and packages[0] == "--upgrade":
                packages = packages[1:]
            status = int(packages in self.install_failures)
        if "-c" in args:
            output = '{"pandas":"2.2.3"}'
        if is_npm_install(args):
            packages = tuple(args[args.index("--no-fund") + 1 :])
            status = int(packages in self.npm_install_failures)
        if is_node_inspect(args):
            output = json.dumps(
                {
                    name: self.npm_versions[name]
                    for name in args[args.index("--") + 1 :]
                    if name in self.npm_versions
                }
            )
        return subprocess.CompletedProcess(args, status, output, "")

    def popen(self, args: list[str]) -> Process:
        self.calls.append(args)
        process = Process()
        process.background = set(self.next_background)
        self.processes.append(process)
        return process


@pytest.fixture
def commands() -> Commands:
    return Commands()


@pytest.fixture
def sandbox(commands: Commands, monkeypatch: pytest.MonkeyPatch) -> DockerSandbox:
    for name in Settings.model_fields:
        monkeypatch.delenv(name.upper(), raising=False)
    return DockerSandbox(Settings(_env_file=None), "check123", run=commands)


def test_limits_and_preparation_order(sandbox: DockerSandbox, commands: Commands) -> None:
    env = sandbox.start(["pandas"])
    assert env.versions == {"pandas": "2.2.3"}
    run = sandbox_run(commands)
    for flag, value in {
        "--memory": "2g",
        "--memory-swap": "2g",
        "--ulimit": "fsize=1073741824:1073741824",
        "--tmpfs": "/tmp:rw,exec,nosuid,nodev,size=512m,mode=1777",
        "--cpus": "2.0",
        "--pids-limit": "256",
        "--cap-drop": "ALL",
        "--security-opt": "no-new-privileges",
        "--user": "sandbox",
        "--label": "worksfr=1",
    }.items():
        assert run[run.index(flag) + 1] == value
    assert run[-3:] == ["worksfr-sandbox", "sleep", "infinity"]
    install = next(i for i, args in enumerate(commands.calls) if "pip" in args)
    disconnect = next(i for i, args in enumerate(commands.calls) if "disconnect" in args)
    assert install < disconnect < len(commands.calls) - 1
    assert commands.calls[-1][1:3] == ["exec", "-i"]
    sandbox.close()


def test_storage_limits_use_settings(sandbox: DockerSandbox, commands: Commands) -> None:
    sandbox.settings.sandbox_memory = "1g"
    sandbox.settings.sandbox_tmpfs_mb = 320
    sandbox.settings.sandbox_file_size_mb = 128
    sandbox.settings.sandbox_install_file_size_mb = 512
    sandbox.start([])
    run = sandbox_run(commands)
    assert run[run.index("--memory") + 1] == run[run.index("--memory-swap") + 1] == "1g"
    assert run[run.index("--ulimit") + 1] == "fsize=536870912:536870912"
    launch = commands.calls[-1]
    assert launch[launch.index("-e") + 1] == "WORKSFR_FILE_SIZE_BYTES=134217728"
    assert run[run.index("--tmpfs") + 1] == "/tmp:rw,exec,nosuid,nodev,size=320m,mode=1777"
    sandbox.close()


def test_container_limit_is_never_below_the_tutorial_limit(
    sandbox: DockerSandbox, commands: Commands
) -> None:
    sandbox.settings.sandbox_file_size_mb = 2048
    sandbox.settings.sandbox_install_file_size_mb = 512
    sandbox.start([])
    assert (
        sandbox_run(commands)[sandbox_run(commands).index("--ulimit") + 1]
        == "fsize=2147483648:2147483648"
    )
    assert commands.calls[-1][commands.calls[-1].index("-e") + 1] == (
        "WORKSFR_FILE_SIZE_BYTES=2147483648"
    )
    sandbox.close()


@pytest.mark.parametrize(
    ("gpus", "gpu_image", "image", "argument"),
    [
        ("", "custom-gpu", "worksfr-sandbox", None),
        ("all", "", "worksfr-sandbox", "all"),
        ("all", "custom-gpu", "custom-gpu", "all"),
        ("device=0,2", "custom-gpu", "custom-gpu", '"device=0,2"'),
    ],
)
def test_gpu_container_arguments(
    commands: Commands, gpus: str, gpu_image: str, image: str, argument: str | None
) -> None:
    settings = Settings(_env_file=None, sandbox_gpus=gpus, sandbox_gpu_image=gpu_image)
    sandbox = DockerSandbox(settings, "gpu-test", run=commands)
    try:
        sandbox.start([])
        run = sandbox_run(commands)
        assert run[-3:] == [image, "sleep", "infinity"]
        if argument is None:
            assert "--gpus" not in run
        else:
            assert run[run.index("--gpus") + 1] == argument
    finally:
        sandbox.close()


def test_disconnect_failure_cleans_up(sandbox: DockerSandbox, commands: Commands) -> None:
    commands.disconnect_fails = True
    with pytest.raises(SandboxError):
        sandbox.start([])
    assert not commands.processes
    assert any(args[1:3] == ["rm", "-f"] for args in commands.calls)


def test_invalid_packages_and_install_fallback(sandbox: DockerSandbox, commands: Commands) -> None:
    invalid = ["--evil", "a;bad", "name==1", "x y", "", "a\n"]
    commands.install_failures = {("pandas", "missing"), ("missing",)}
    env = sandbox.start(["pandas", "missing", *invalid])
    assert env.failed_packages == [*invalid, "missing"]
    pip_calls = [args for args in commands.calls if "pip" in args]
    assert len(pip_calls) == 3
    for args in commands.calls:
        assert not any(value in args for value in invalid)
    sandbox.close()


def test_npm_install_and_version_inspection_precede_disconnect(
    sandbox: DockerSandbox, commands: Commands
) -> None:
    commands.npm_versions = {"lodash": "4.17.21", "@scope/name": "1.0.0-rc.1", "other": "1.0.0"}
    env = sandbox.start(["pandas"], npm_packages=["lodash", "@scope/name"])
    assert env.versions == {"pandas": "2.2.3"}
    assert env.npm_versions == {"lodash": "4.17.21", "@scope/name": "1.0.0-rc.1"}
    assert env.failed_npm_packages == []
    install = next(i for i, args in enumerate(commands.calls) if is_npm_install(args))
    inspect = next(i for i, args in enumerate(commands.calls) if is_node_inspect(args))
    disconnect = next(i for i, args in enumerate(commands.calls) if "disconnect" in args)
    assert install < inspect < disconnect < len(commands.calls) - 1
    assert commands.calls[install][1:] == [
        "exec",
        *PROXY_ENV_NPM,
        "-w",
        "/home/sandbox/work",
        "worksfr-check123-1",
        "npm",
        "install",
        "--ignore-scripts",
        "--no-audit",
        "--no-fund",
        "lodash",
        "@scope/name",
    ]
    sandbox.close()


def test_invalid_npm_names_and_install_fallback(sandbox: DockerSandbox, commands: Commands) -> None:
    invalid = [
        "--global",
        "./local",
        "../relative",
        "/absolute/path",
        "git+https://a/b",
        "file:./local",
        "name@1.0.0",
        "@scope/..",
        "@../name",
        "@scope/a/b",
        "name\n",
        "owner/repo",
        "x y",
        "x;y",
        r"some\path",
        "",
    ]
    commands.npm_install_failures = {("lodash", "missing"), ("missing",)}
    commands.npm_versions = {"lodash": "4.17.21"}
    env = sandbox.start([], npm_packages=["lodash", "missing", *invalid, "lodash"])
    assert env.npm_versions == {"lodash": "4.17.21"}
    assert env.failed_npm_packages == [*invalid, "missing"]
    installs = [args for args in commands.calls if is_npm_install(args)]
    assert all("--ignore-scripts" in args for args in installs)
    assert [args[args.index("--no-fund") + 1 :] for args in installs] == [
        ["lodash", "missing"],
        ["lodash"],
        ["missing"],
    ]
    assert all(value not in args for args in commands.calls for value in invalid)
    sandbox.close()


def test_exec_and_probe_round_trip(sandbox: DockerSandbox, commands: Commands) -> None:
    env = sandbox.start([])
    assert env.npm_versions == {}
    assert env.failed_npm_packages == []
    assert not any(is_npm_install(args) or is_node_inspect(args) for args in commands.calls)
    result = sandbox.exec("s1", "print('hello')")
    assert isinstance(result, ExecResult)
    assert result.stdout == "hello"
    assert sandbox.probe("p1", "json", "dump").target_found
    request = dict(commands.processes[0].requests[0])
    assert len(request.pop("nonce")) == 32
    assert request == {
        "op": "exec",
        "id": "s1",
        "code": "print('hello')",
        "lang": "python",
    }
    sandbox.close()


@pytest.mark.parametrize(
    "reply",
    [
        b"x" * (MAX_REPLY_BYTES + 1),
        b"not json\n",
        b'{"id":"wrong","status":"ok"}\n',
        b'{"id":"s1","status":"invalid"}\n',
        b"",
    ],
)
def test_bad_runner_replies(sandbox: DockerSandbox, commands: Commands, reply: bytes) -> None:
    sandbox.start([])
    commands.processes[0].reply = reply
    with pytest.raises(SandboxError):
        sandbox.exec("s1", "42")
    sandbox.close()


@pytest.mark.parametrize("fault", ["extra", "wrong-id", "wrong-nonce", "missing-nonce", "json"])
def test_runner_rejects_invalid_reply_envelopes(
    sandbox: DockerSandbox, commands: Commands, monkeypatch: pytest.MonkeyPatch, fault: str
) -> None:
    monkeypatch.setattr("app.sandbox.docker_sandbox.token_hex", lambda _: "test-nonce")
    sandbox.start([])
    process = commands.processes[0]
    if fault == "extra":
        process.extra_reply = b"unexpected test stream record\n"
    elif fault == "json":
        process.reply = b"invalid json\n"
    else:
        envelope = {"status": "ok", "id": "different" if fault == "wrong-id" else "s1"}
        if fault != "missing-nonce":
            envelope["nonce"] = "different" if fault == "wrong-nonce" else "test-nonce"
        process.reply = json.dumps(envelope).encode() + b"\n"
    with pytest.raises(SandboxTampering):
        sandbox.exec("s1", "42")
    assert any(args[1] == "kill" for args in commands.calls)
    sandbox.close()


def test_forged_line_names_the_latest_step_that_left_threads(
    sandbox: DockerSandbox, commands: Commands
) -> None:
    sandbox.start([])
    process = commands.processes[0]
    process.background = {"s1", "s3"}
    for step_id in ("s1", "s2", "s3", "s4"):
        sandbox.exec(step_id, "pass")
    # A line that a background thread wrote between requests arrives before the next reply.
    process.stdout.lines.put(b'{"id":"s9","nonce":"guess","status":"ok"}\n')
    with pytest.raises(SandboxTampering) as raised:
        sandbox.exec("s5", "pass")
    assert raised.value.background_step == "s3"
    assert any(args[1] == "kill" for args in commands.calls)
    sandbox.close()


def test_extra_line_during_the_request_names_the_step_that_left_threads(
    sandbox: DockerSandbox, commands: Commands
) -> None:
    sandbox.start([])
    process = commands.processes[0]
    process.background = {"s1"}
    sandbox.exec("s1", "pass")
    process.extra_reply = b"unexpected test stream record\n"
    with pytest.raises(SandboxTampering) as raised:
        sandbox.exec("s2", "pass")
    assert raised.value.background_step == "s1"
    sandbox.close()


@pytest.mark.parametrize("left_threads", [False, True])
def test_forgery_without_an_earlier_thread_names_no_step(
    sandbox: DockerSandbox, commands: Commands, left_threads: bool
) -> None:
    sandbox.start([])
    process = commands.processes[0]
    if left_threads:
        # A step whose own reply was rejected cannot be blamed for a later forgery.
        process.reply = b'{"id":"s1","nonce":"wrong","status":"ok","background_threads":1}\n'
        with pytest.raises(SandboxTampering):
            sandbox.exec("s1", "pass")
        sandbox.restart([])
        process = commands.processes[1]
    process.extra_reply = b"unexpected test stream record\n"
    with pytest.raises(SandboxTampering) as raised:
        sandbox.exec("s2", "pass")
    assert raised.value.background_step is None
    sandbox.close()


def test_threads_from_replayed_steps_are_named_by_replay_position(
    sandbox: DockerSandbox, commands: Commands
) -> None:
    sandbox.start([])
    process = commands.processes[0]
    process.background = {"s0"}
    sandbox.exec("s0", "pass")
    # The replacement container knows nothing about the old container's steps.
    commands.next_background = {"replay-1"}
    sandbox.restart([(StepKind.PYTHON, "a = 1"), (StepKind.PYTHON, "b = 2")])
    commands.processes[1].extra_reply = b"unexpected test stream record\n"
    with pytest.raises(SandboxTampering) as raised:
        sandbox.exec("s9", "pass")
    assert raised.value.background_step == "replay-1"
    sandbox.close()


def test_step_timeout_kills_container(sandbox: DockerSandbox, commands: Commands) -> None:
    sandbox.settings.step_timeout_seconds = 0.02
    sandbox.start([])
    commands.processes[0].silent = True
    with pytest.raises(StepTimeoutError):
        sandbox.exec("s1", "while True: pass")
    assert any(args[1] == "kill" for args in commands.calls)
    sandbox.close()


def test_restart_replays_and_close_is_idempotent(
    sandbox: DockerSandbox, commands: Commands
) -> None:
    sandbox.start(["pandas"])
    sandbox.restart([(StepKind.REPL, "x = 1"), (StepKind.JAVASCRIPT, "let x = 2;")])
    assert commands.processes[0].killed
    requests = commands.processes[1].requests
    assert [(request["lang"], request["code"]) for request in requests] == [
        ("python", "x = 1"),
        ("javascript", "let x = 2;"),
    ]
    names = [
        args[args.index("--name") + 1]
        for args in commands.calls
        if "--name" in args and "sleep" in args
    ]
    assert len(set(names)) == 2
    sandbox.close()
    count = len(commands.calls)
    sandbox.close()
    assert len(commands.calls) == count


def test_context_manager_closes(sandbox: DockerSandbox, commands: Commands) -> None:
    with sandbox:
        sandbox.start([])
    assert commands.processes[0].killed


def test_restart_installs_pins_and_skips_failed(sandbox: DockerSandbox, commands: Commands) -> None:
    commands.install_failures = {("pandas", "missing"), ("missing",)}
    first = sandbox.start(["pandas", "missing"])
    commands.calls.clear()
    sandbox.restart([])
    installs = [args for args in commands.calls if "pip" in args]
    assert len(installs) == 1
    assert installs[0][-1] == "pandas==2.2.3"
    assert "--upgrade" not in installs[0]
    assert not any("missing" in args for args in commands.calls)
    assert first.failed_packages == ["missing"]
    sandbox.close()


def test_failed_pin_cleans_up(sandbox: DockerSandbox, commands: Commands) -> None:
    sandbox.start(["pandas"])
    commands.install_failures.add(("pandas==2.2.3",))
    with pytest.raises(SandboxError, match="environment could not be reproduced"):
        sandbox.restart([])
    assert commands.calls[-1][1:3] == ["network", "rm"]


def test_restart_installs_npm_pins_and_skips_failed(
    sandbox: DockerSandbox, commands: Commands
) -> None:
    commands.npm_install_failures = {("@scope/name", "missing"), ("missing",)}
    commands.npm_versions = {"@scope/name": "1.0.0-rc.1+build.2"}
    first = sandbox.start([], npm_packages=["@scope/name", "missing"])
    commands.calls.clear()
    sandbox.restart([])
    [install] = [args for args in commands.calls if is_npm_install(args)]
    assert "--ignore-scripts" in install
    assert install[install.index("--no-fund") + 1 :] == ["@scope/name@1.0.0-rc.1+build.2"]
    assert not any("missing" in args for args in commands.calls)
    assert first.failed_npm_packages == ["missing"]
    sandbox.close()


@pytest.mark.parametrize("installed", [{}, {"lodash": "4.17.20"}])
def test_restart_checks_npm_versions(
    sandbox: DockerSandbox, commands: Commands, installed: dict[str, str]
) -> None:
    commands.npm_versions = {"lodash": "4.17.21"}
    sandbox.start([], npm_packages=["lodash"])
    commands.npm_versions = installed
    with pytest.raises(SandboxError, match="environment could not be reproduced"):
        sandbox.restart([])
    assert commands.calls[-1][1:3] == ["network", "rm"]


def test_invalid_npm_version_cannot_form_install_spec(
    sandbox: DockerSandbox, commands: Commands
) -> None:
    commands.npm_versions = {"lodash": "file:../other"}
    with pytest.raises(SandboxError, match="Invalid npm version metadata"):
        sandbox.start([], npm_packages=["lodash"])
    assert commands.calls[-1][1:3] == ["network", "rm"]


def test_versions_only_include_requested_normalized_names(
    sandbox: DockerSandbox,
    commands: Commands,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    original = commands.run

    def metadata(args: list[str], timeout: float) -> subprocess.CompletedProcess[str]:
        result = original(args, timeout)
        if "-c" in args:
            result.stdout = '{"Scikit_Learn":"1.7.0","pip":"25.0","other":"9"}'
        return result

    monkeypatch.setattr(commands, "run", metadata)
    env = sandbox.start(["scikit-learn", "absent"])
    assert env.versions == {"scikit-learn": "1.7.0"}
    sandbox.close()


@pytest.mark.parametrize("operation", ["exec", "probe"])
def test_protocol_errors_are_infrastructure_failures(
    sandbox: DockerSandbox,
    commands: Commands,
    operation: str,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr("app.sandbox.docker_sandbox.token_hex", lambda _: "test-nonce")
    sandbox.start([])
    commands.processes[0].reply = (
        json.dumps(
            {
                "id": "r1",
                "nonce": "test-nonce",
                "status": "error",
                "error": {"type": "ProtocolError", "message": "bad request"},
            }
        ).encode()
        + b"\n"
    )
    with pytest.raises(SandboxError, match="protocol"):
        if operation == "exec":
            sandbox.exec("r1", "42")
        else:
            sandbox.probe("r1", "json", "dump")
    assert any(args[1] == "kill" for args in commands.calls)
    sandbox.close()


def test_install_timeout_falls_back(
    sandbox: DockerSandbox, commands: Commands, monkeypatch: pytest.MonkeyPatch
) -> None:
    original = commands.run

    def timed(args: list[str], timeout: float) -> subprocess.CompletedProcess[str]:
        if "pip" in args and args[-2:] == ["pandas", "missing"]:
            raise subprocess.TimeoutExpired(args, timeout)
        return original(args, timeout)

    monkeypatch.setattr(commands, "run", timed)
    commands.install_failures.add(("missing",))
    assert sandbox.start(["pandas", "missing"]).failed_packages == ["missing"]
    sandbox.close()


def test_start_failure_cleans_up(
    sandbox: DockerSandbox, commands: Commands, monkeypatch: pytest.MonkeyPatch
) -> None:
    def fail(args: list[str], timeout: float) -> subprocess.CompletedProcess[str]:
        commands.calls.append(args)
        raise OSError("Docker missing")

    monkeypatch.setattr(commands, "run", fail)
    with pytest.raises(SandboxError, match="Docker command failed"):
        sandbox.start([])
    assert commands.calls[-1][1:3] == ["network", "rm"]
    sandbox.close()


@pytest.mark.parametrize(
    ("output", "expected"),
    [
        (
            "Cannot connect to the Docker daemon at unix:///var/run/docker.sock.",
            "WorksFr needs Docker to run the code. Start Docker Desktop and try again.",
        ),
        (
            "error during connect: open //./pipe/dockerDesktopLinuxEngine: "
            "The system cannot find the file specified.",
            "WorksFr needs Docker to run the code. Start Docker Desktop and try again.",
        ),
        (
            "failed to connect to the docker API at npipe:////./pipe/dockerDesktopLinuxEngine; "
            "check if the path is correct and if the daemon is running: open "
            "//./pipe/dockerDesktopLinuxEngine: The system cannot find the file specified.",
            "WorksFr needs Docker to run the code. Start Docker Desktop and try again.",
        ),
        (
            None,
            "WorksFr needs Docker to run the code. Start Docker Desktop and try again.",
        ),
        (
            "Unable to find image 'worksfr-sandbox:latest' locally",
            "The sandbox image isn't built yet. Run: docker build -t worksfr-sandbox sandbox/",
        ),
        (
            "pull access denied for worksfr-sandbox, repository does not exist",
            "The sandbox image isn't built yet. Run: docker build -t worksfr-sandbox sandbox/",
        ),
        (
            "No such image: worksfr-sandbox:latest",
            "The sandbox image isn't built yet. Run: docker build -t worksfr-sandbox sandbox/",
        ),
        (
            "unknown startup failure",
            "The sandbox couldn't start. The details are in the backend log.",
        ),
    ],
)
def test_safe_startup_failure_messages(
    sandbox: DockerSandbox,
    commands: Commands,
    monkeypatch: pytest.MonkeyPatch,
    output: str | None,
    expected: str,
) -> None:
    original = commands.run
    unsafe = r"C:\private\docker /home/user /usr/local Traceback FileNotFoundError sk-test-private"

    def fail(args: list[str], timeout: float) -> subprocess.CompletedProcess[str]:
        if args[1] != "run":
            return original(args, timeout)
        if output is None:
            raise FileNotFoundError(unsafe)
        return subprocess.CompletedProcess(args, 1, "", f"{output}\n{unsafe}")

    monkeypatch.setattr(commands, "run", fail)
    with pytest.raises(SandboxError) as caught:
        sandbox.start([])
    assert caught.value.user_message == expected
    if output is not None:
        assert caught.value.stderr == f"{output}\n{unsafe}"
    assert not re.search(
        r"[A-Z]:\\|\\|/home|/usr|Traceback|FileNotFoundError|sk-test-private",
        caught.value.user_message or "",
    )


def test_expired_deadline_raises_time_limit_not_install_failure() -> None:
    import time

    from app.sandbox.interface import SandboxTimeLimit

    sandbox = DockerSandbox(Settings(_env_file=None), "c1", Commands())
    sandbox._deadline = time.monotonic() - 1
    with pytest.raises(SandboxTimeLimit):
        sandbox.start(["pandas"])


def clean_settings(monkeypatch: pytest.MonkeyPatch, **values: Any) -> Settings:
    for name in Settings.model_fields:
        monkeypatch.delenv(name.upper(), raising=False)
    return Settings(_env_file=None, **values)


def test_sandbox_starts_on_an_internal_network_not_bridge(
    sandbox: DockerSandbox, commands: Commands
) -> None:
    sandbox.start([])
    create = next(args for args in commands.calls if args[1:3] == ["network", "create"])
    assert create[3:] == ["--internal", "--label", "worksfr=1", "worksfr-check123-1-net"]
    run = sandbox_run(commands)
    assert run[run.index("--network") + 1] == "worksfr-check123-1-net"
    assert "bridge" not in run
    sandbox.close()


def test_proxy_is_hardened_joined_and_allows_the_package_hosts(
    commands: Commands, monkeypatch: pytest.MonkeyPatch
) -> None:
    settings = clean_settings(
        monkeypatch,
        sandbox_package_indexes={
            "torch": "https://download.pytorch.org/whl/cpu",
            "other": "https://download.pytorch.org/whl/cu121",
            "plain": "http://insecure.example/simple",
            "port": "https://example.org:8443/simple",
        },
    )
    sandbox = DockerSandbox(settings, "check123", run=commands)
    sandbox.start([])
    proxy = next(args for args in commands.calls if args[1] == "run" and "--rm" in args)
    assert proxy[proxy.index("--network") + 1] == "bridge"
    assert proxy[proxy.index("--name") + 1] == "worksfr-check123-1-proxy"
    for flag, value in {
        "--user": "10001:10001",
        "--cap-drop": "ALL",
        "--security-opt": "no-new-privileges",
        "--label": "worksfr=1",
        "-e": (
            "EGRESS_ALLOWED_SUFFIXES=pypi.org,files.pythonhosted.org,"
            "registry.npmjs.org,download.pytorch.org"
        ),
    }.items():
        assert proxy[proxy.index(flag) + 1] == value
    assert "--read-only" in proxy
    mount = proxy[proxy.index("--mount") + 1]
    assert mount.endswith("target=/opt/egress_proxy.py,readonly")
    assert "video-tools" in mount and "source=" in mount
    assert proxy[proxy.index("--") + 1] == "worksfr-sandbox"
    join = next(args for args in commands.calls if args[1:3] == ["network", "connect"])
    assert join[3:] == ["--alias", "proxy", "worksfr-check123-1-net", "worksfr-check123-1-proxy"]
    ready = next(
        i
        for i, args in enumerate(commands.calls)
        if args[:3] == ["docker", "exec", "worksfr-check123-1-proxy"]
    )
    assert commands.calls.index(join) < ready < commands.calls.index(sandbox_run(commands))
    sandbox.close()


def test_allowed_install_hosts_skip_indexes_the_proxy_cannot_reach(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    settings = clean_settings(
        monkeypatch,
        sandbox_package_indexes={"a": "http://plain.test/simple", "b": "https://x.test:444/s"},
    )
    assert allowed_install_hosts(settings) == [
        "pypi.org",
        "files.pythonhosted.org",
        "registry.npmjs.org",
    ]


def test_pip_and_npm_installs_carry_the_proxy_env_on_start_and_pinned_restart(
    sandbox: DockerSandbox, commands: Commands
) -> None:
    commands.npm_versions = {"lodash": "4.17.21"}
    sandbox.start(["pandas"], npm_packages=["lodash"])
    sandbox.restart([])
    pips = [args for args in commands.calls if "pip" in args]
    npms = [args for args in commands.calls if is_npm_install(args)]
    assert len(pips) == 2 and len(npms) == 2
    for args in pips:
        assert args[2 : 2 + len(PROXY_ENV)] == PROXY_ENV
    for args in npms:
        assert args[2 : 2 + len(PROXY_ENV_NPM)] == PROXY_ENV_NPM
    sandbox.close()


def test_run_phase_has_no_network_and_egress_is_gone_before_the_runner_starts(
    sandbox: DockerSandbox, commands: Commands
) -> None:
    sandbox.start([])
    calls = commands.calls
    disconnect = calls.index(
        ["docker", "network", "disconnect", "worksfr-check123-1-net", "worksfr-check123-1"]
    )
    assert not any(args[1:3] == ["network", "disconnect"] and "bridge" in args for args in calls)
    proxy_rm = calls.index(["docker", "rm", "-f", "worksfr-check123-1-proxy"])
    net_rm = calls.index(["docker", "network", "rm", "worksfr-check123-1-net"])
    assert disconnect < proxy_rm < net_rm < len(calls) - 1
    assert calls[-1][1:3] == ["exec", "-i"]
    before = len(calls)
    sandbox.close()
    assert [args[1:3] for args in calls[before:]] == [["rm", "-f"]]
    sandbox.close()


def test_teardown_order_is_sandbox_proxy_network_when_startup_fails_halfway(
    sandbox: DockerSandbox, commands: Commands, monkeypatch: pytest.MonkeyPatch
) -> None:
    original = commands.run

    def fail(args: list[str], timeout: float) -> subprocess.CompletedProcess[str]:
        if args[1:3] == ["network", "connect"]:
            commands.calls.append(args)
            return subprocess.CompletedProcess(args, 1, "", "no")
        return original(args, timeout)

    monkeypatch.setattr(commands, "run", fail)
    with pytest.raises(SandboxError):
        sandbox.start([])
    teardown = [
        args for args in commands.calls if args[1] == "rm" or args[1:3] == ["network", "rm"]
    ]
    assert teardown == [
        ["docker", "rm", "-f", "worksfr-check123-1"],
        ["docker", "rm", "-f", "worksfr-check123-1-proxy"],
        ["docker", "network", "rm", "worksfr-check123-1-net"],
    ]
    assert not commands.processes


def test_failed_network_creation_still_removes_the_network(
    sandbox: DockerSandbox, commands: Commands, monkeypatch: pytest.MonkeyPatch
) -> None:
    original = commands.run

    def fail(args: list[str], timeout: float) -> subprocess.CompletedProcess[str]:
        if args[1:3] == ["network", "create"]:
            commands.calls.append(args)
            return subprocess.CompletedProcess(args, 1, "", "no")
        return original(args, timeout)

    monkeypatch.setattr(commands, "run", fail)
    with pytest.raises(SandboxError):
        sandbox.start([])
    assert not any(args[1] == "run" for args in commands.calls)
    assert commands.calls[-1] == ["docker", "network", "rm", "worksfr-check123-1-net"]


def test_network_removal_is_retried(
    sandbox: DockerSandbox, commands: Commands, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr("app.sandbox.docker_sandbox._sleep", lambda seconds: None)
    original = commands.run
    attempts: list[list[str]] = []

    def flaky(args: list[str], timeout: float) -> subprocess.CompletedProcess[str]:
        if args[1:3] == ["network", "rm"]:
            attempts.append(args)
            commands.calls.append(args)
            return subprocess.CompletedProcess(args, int(len(attempts) < 3), "", "")
        return original(args, timeout)

    monkeypatch.setattr(commands, "run", flaky)
    sandbox.start([])
    assert len(attempts) == 3
    sandbox.close()


def test_proxy_that_never_answers_fails_the_start_and_cleans_up(
    sandbox: DockerSandbox, commands: Commands, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr("app.sandbox.docker_sandbox._sleep", lambda seconds: None)
    original = commands.run

    def silent(args: list[str], timeout: float) -> subprocess.CompletedProcess[str]:
        if args[:3] == ["docker", "exec", "worksfr-check123-1-proxy"]:
            commands.calls.append(args)
            return subprocess.CompletedProcess(args, 1, "", "")
        return original(args, timeout)

    monkeypatch.setattr(commands, "run", silent)
    with pytest.raises(SandboxError, match="did not become ready"):
        sandbox.start([])
    assert not any(args[1] == "run" and "sleep" in args for args in commands.calls)
    assert commands.calls[-1][1:3] == ["network", "rm"]


def test_package_on_a_plain_http_index_fails_without_opening_a_hole(
    commands: Commands, monkeypatch: pytest.MonkeyPatch
) -> None:
    settings = clean_settings(
        monkeypatch, sandbox_package_indexes={"torch": "http://insecure.example/simple"}
    )
    sandbox = DockerSandbox(settings, "check123", run=commands)
    env = sandbox.start(["pandas", "torch"])
    assert env.failed_packages == ["torch"]
    assert not any("insecure.example" in " ".join(args) for args in commands.calls)
    assert [args[-1] for args in commands.calls if "pip" in args] == ["pandas"]
    sandbox.close()


class FakeDisk:
    def __init__(self, size: str = "0") -> None:
        self.size = size
        self.status = 0
        self.raises = False
        self.calls: list[list[str]] = []

    def run(self, args: list[str], timeout: float) -> subprocess.CompletedProcess[str]:
        self.calls.append(args)
        if self.raises:
            raise OSError("gone")
        return subprocess.CompletedProcess(args, self.status, f"{self.size}\n", "")

    def popen(self, args: list[str]) -> Process:
        raise AssertionError("not used")


def test_disk_watcher_over_the_limit_stops_the_container() -> None:
    disk = FakeDisk(str(2 * 1024 * 1024 + 1))
    stopped: list[bool] = []
    assert DiskWatcher(disk, "c", 2, lambda: stopped.append(True)).check()
    assert stopped == [True]
    assert disk.calls[0] == ["docker", "inspect", "--size", "--format", "{{.SizeRw}}", "c"]


def test_disk_watcher_under_the_limit_does_nothing() -> None:
    stopped: list[bool] = []
    watcher = DiskWatcher(FakeDisk(str(2 * 1024 * 1024)), "c", 2, lambda: stopped.append(True))
    assert not watcher.check()
    assert stopped == []


@pytest.mark.parametrize("failure", ["raises", "status", "garbage"])
def test_disk_watcher_ignores_inspect_failures(failure: str) -> None:
    disk = FakeDisk("<nil>" if failure == "garbage" else "999999999999")
    disk.raises = failure == "raises"
    disk.status = 1 if failure == "status" else 0
    stopped: list[bool] = []
    assert not DiskWatcher(disk, "c", 1, lambda: stopped.append(True)).check()
    assert stopped == []


def test_disk_stop_between_steps_gives_the_disk_reason_on_the_next_step(
    commands: Commands, monkeypatch: pytest.MonkeyPatch
) -> None:
    settings = clean_settings(monkeypatch, sandbox_disk_limit_mb=1)
    sandbox = DockerSandbox(settings, "check123", run=commands, disk_poll_seconds=3600)
    sandbox.start([])
    sandbox._disk_stop()
    assert any(args[1] == "kill" for args in commands.calls)
    with pytest.raises(
        SandboxDiskLimit, match="The sandbox used more than 1 MB of disk and was stopped."
    ):
        sandbox.exec("s1", "x = 1")
    sandbox.close()


def test_disk_stop_during_a_running_step_gives_the_disk_reason(
    commands: Commands, monkeypatch: pytest.MonkeyPatch
) -> None:
    settings = clean_settings(monkeypatch, sandbox_disk_limit_mb=1)
    sandbox = DockerSandbox(settings, "check123", run=commands, disk_poll_seconds=3600)
    sandbox.start([])
    process = commands.processes[0]
    process.silent = True
    threading.Timer(0.05, lambda: (sandbox._disk_stop(), process.stdout.close())).start()
    with pytest.raises(SandboxDiskLimit):
        sandbox.exec("s1", "x = 1")
    sandbox.close()


def test_watcher_thread_stops_the_container_over_the_limit_and_ends_on_close(
    commands: Commands, monkeypatch: pytest.MonkeyPatch
) -> None:
    settings = clean_settings(monkeypatch, sandbox_disk_limit_mb=1)
    sandbox = DockerSandbox(settings, "check123", run=commands, disk_poll_seconds=0.001)
    original = commands.run
    killed = threading.Event()

    def inspect(args: list[str], timeout: float) -> subprocess.CompletedProcess[str]:
        if args[1] == "inspect":
            return subprocess.CompletedProcess(args, 0, str(5 * 1024 * 1024), "")
        if args[1] == "kill":
            killed.set()
        return original(args, timeout)

    monkeypatch.setattr(commands, "run", inspect)
    sandbox.start([])
    assert killed.wait(5)
    watcher = sandbox._watcher
    assert watcher is not None
    sandbox.close()
    assert not watcher._thread.is_alive()


def test_close_ends_an_idle_watcher_thread(
    commands: Commands, monkeypatch: pytest.MonkeyPatch
) -> None:
    settings = clean_settings(monkeypatch)
    sandbox = DockerSandbox(settings, "check123", run=commands, disk_poll_seconds=0.001)
    sandbox.start([])
    watcher = sandbox._watcher
    assert watcher is not None and watcher._thread.is_alive()
    sandbox.close()
    assert not watcher._thread.is_alive()
    assert sandbox._watcher is None
