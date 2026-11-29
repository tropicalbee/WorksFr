import os
import re
import stat
import subprocess
import tempfile
import time
from pathlib import Path
from typing import Any

import pytest

from app.config import Settings
from app.video_download import (
    _args,
    _proxy_args,
    downloaded_video,
    sweep_stale_video_downloads,
)

URL = "https://www.youtube.com/watch?v=_zN8QziXjd8"


@pytest.fixture(autouse=True)
def workspace_temp(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(tempfile, "tempdir", str(tmp_path))


@pytest.fixture
def settings() -> Settings:
    return Settings(_env_file=None, video_download=True, video_download_max_mb=1)


def unexpected_run(*args: Any, **kwargs: Any) -> subprocess.CompletedProcess[str]:
    pytest.fail("Docker should not be called")


def test_off_by_default() -> None:
    with downloaded_video(URL, Settings(_env_file=None), run=unexpected_run) as result:
        assert result.path is None
        assert result.reason == "Video download is off."


@pytest.mark.parametrize(
    "url", ["https://www.youtube.com/playlist?list=test", "https://evil.test/", URL + "&--exec=x"]
)
def test_bad_url(url: str, settings: Settings) -> None:
    with downloaded_video(url, settings, run=unexpected_run) as result:
        assert result.path is None and result.reason


def mounted_dir(args: list[str]) -> Path:
    return Path(args[args.index("-v") + 1].removesuffix(":/out"))


class FakeDocker:
    """Answers each docker call; the downloader run is delegated to `download`."""

    def __init__(
        self,
        download: Any = None,
        *,
        fail: dict[str, Any] | None = None,
        network_rm_failures: int = 0,
    ) -> None:
        self.calls: list[list[str]] = []
        self.download = download
        self.fail = fail or {}
        self.network_rm_failures = network_rm_failures

    def kind(self, args: list[str]) -> str:
        if args[1] == "network":
            return f"network {args[2]}"
        if args[1] == "run":
            return "proxy" if "-d" in args else "downloader"
        return args[1]

    def __call__(self, args: list[str], **kwargs: Any) -> subprocess.CompletedProcess[str]:
        self.calls.append(args)
        kind = self.kind(args)
        outcome = self.fail.get(kind)
        if isinstance(outcome, BaseException):
            raise outcome
        if isinstance(outcome, int):
            return subprocess.CompletedProcess(args, outcome)
        if kind == "network rm" and self.network_rm_failures:
            self.network_rm_failures -= 1
            return subprocess.CompletedProcess(args, 1)
        if kind == "downloader" and self.download is not None:
            return self.download(args, **kwargs)
        return subprocess.CompletedProcess(args, 0, stdout="", stderr="")

    @property
    def kinds(self) -> list[str]:
        return [self.kind(call) for call in self.calls]


@pytest.fixture(autouse=True)
def no_sleep(monkeypatch: pytest.MonkeyPatch) -> list[float]:
    delays: list[float] = []
    monkeypatch.setattr("app.video_download._sleep", delays.append)
    return delays


def test_download_limits_use_settings(tmp_path: Path) -> None:
    settings = Settings(
        _env_file=None,
        video_tools_memory="2g",
        video_tools_cpus=2.5,
        video_tools_pids_limit=192,
        video_tools_tmpfs_mb=96,
    )
    downloader = _args(URL, settings, tmp_path, "video-test", "net")
    for args in (downloader, _proxy_args(settings, "video-test-proxy")):
        for flag, value in {
            "--memory": "2g",
            "--memory-swap": "2g",
            "--cpus": "2.5",
            "--pids-limit": "192",
        }.items():
            assert args[args.index(flag) + 1] == value
    assert downloader[downloader.index("--tmpfs") + 1] == "/tmp:size=96m"


HARDENING = [
    "--user",
    "10001:10001",
    "--read-only",
    "--cap-drop",
    "ALL",
    "--security-opt",
    "no-new-privileges",
    "--memory",
    "512m",
    "--memory-swap",
    "512m",
    "--cpus",
    "1",
    "--pids-limit",
    "128",
    "--pull",
    "never",
    "--label",
    "worksfr=1",
    "--label",
    "worksfr.video=1",
]


def test_success_and_arguments(settings: Settings) -> None:
    def download(args: list[str], **kwargs: Any) -> subprocess.CompletedProcess[str]:
        directory = mounted_dir(args)
        name = args[args.index("--name") + 1]
        assert re.fullmatch(r"worksfr-video-[0-9a-f]{32}", name)
        assert args == [
            "docker",
            "run",
            "--rm",
            "--name",
            name,
            "--network",
            f"{name}-net",
            "--tmpfs",
            "/tmp:size=64m",
            "--ulimit",
            f"fsize={1024**2}",
            *HARDENING,
            "-v",
            f"{directory}:/out",
            "--",
            "worksfr-video-tools",
            "timeout",
            str(settings.video_download_timeout_seconds + 30),
            "yt-dlp",
            "--ignore-config",
            "--no-playlist",
            "--no-cache-dir",
            "--no-exec",
            "--restrict-filenames",
            "--proxy",
            "http://proxy:3128",
            "-f",
            "bv*[height<=720][ext=mp4]/bv*[height<=720]",
            "--max-filesize",
            "1M",
            "--match-filter",
            "!is_live & duration <= 3600",
            "-o",
            "/out/video.%(ext)s",
            "--",
            URL,
        ]
        assert kwargs["timeout"] == settings.video_download_timeout_seconds
        assert not kwargs.get("shell", False)
        (directory / "video.mp4").write_bytes(b"video")
        return subprocess.CompletedProcess(args, 0)

    docker = FakeDocker(download)
    with downloaded_video(URL, settings, run=docker) as result:
        assert result.path is not None
        assert result.path.read_bytes() == b"video"
        directory = result.path.parent
    assert not directory.exists()

    name = docker.calls[0][-1].removesuffix("-net")
    assert docker.calls[0] == [
        "docker",
        "network",
        "create",
        "--internal",
        "--label",
        "worksfr.video=1",
        f"{name}-net",
    ]
    assert docker.calls[1] == [
        "docker",
        "run",
        "-d",
        "--rm",
        "--name",
        f"{name}-proxy",
        "--network",
        "bridge",
        *HARDENING,
        "--",
        "worksfr-video-tools",
        "timeout",
        str(settings.video_download_timeout_seconds + 60),
        "python",
        "/opt/egress_proxy.py",
    ]
    assert docker.calls[2] == [
        "docker",
        "network",
        "connect",
        "--alias",
        "proxy",
        f"{name}-net",
        f"{name}-proxy",
    ]
    assert docker.calls[3][:3] == ["docker", "exec", f"{name}-proxy"]
    assert docker.kinds == [
        "network create",
        "proxy",
        "network connect",
        "exec",
        "downloader",
        "kill",
        "network rm",
    ]
    assert docker.calls[5] == ["docker", "kill", f"{name}-proxy"]
    assert docker.calls[6] == ["docker", "network", "rm", f"{name}-net"]


def test_downloader_has_no_bridge_or_published_ports(settings: Settings, tmp_path: Path) -> None:
    args = _args(URL, settings, tmp_path, "d", "n")
    assert args[args.index("--network") + 1] == "n"
    assert "bridge" not in args and "host" not in args and "-p" not in args


@pytest.mark.parametrize("failure", ["timeout", "exception"])
def test_abnormal_end_stops_downloader_proxy_then_network(
    failure: str, settings: Settings, tmp_path: Path
) -> None:
    error = subprocess.TimeoutExpired("docker", 1) if failure == "timeout" else RuntimeError("x")
    docker = FakeDocker(fail={"downloader": error, "kill": 1})
    with downloaded_video(URL, settings, run=docker) as result:
        assert result.path is None
    assert result.reason == (
        "Video download timed out." if failure == "timeout" else "The video download failed."
    )
    name = docker.calls[0][-1].removesuffix("-net")
    assert docker.calls[5:] == [
        ["docker", "kill", name],
        ["docker", "rm", "-f", name],
        ["docker", "kill", f"{name}-proxy"],
        ["docker", "rm", "-f", f"{name}-proxy"],
        ["docker", "network", "rm", f"{name}-net"],
    ]
    assert not list(tmp_path.glob("worksfr-video-*"))


@pytest.mark.parametrize("failure", ["exit", "missing", "none", "two", "symlink", "large"])
def test_failed_download_cleanup(
    failure: str, settings: Settings, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    def download(args: list[str], **kwargs: Any) -> subprocess.CompletedProcess[str]:
        directory = mounted_dir(args)
        if failure == "exit":
            return subprocess.CompletedProcess(args, 1, stderr="Download error")
        if failure == "missing":
            raise FileNotFoundError
        if failure == "two":
            (directory / "video.mp4").touch()
            (directory / "video.webm").touch()
        if failure == "symlink":
            link = directory / "video.mp4"
            try:
                link.symlink_to(tmp_path / "outside.mp4")
            except OSError:
                # Windows sandboxes may lack symlink creation privileges.
                link.touch()
                lstat = Path.lstat

                def symlink_stat(path: Path) -> Any:
                    info = lstat(path)
                    return type(info)((stat.S_IFLNK, *info[1:])) if path == link else info

                monkeypatch.setattr(Path, "lstat", symlink_stat)
        if failure == "large":
            (directory / "video.mp4").write_bytes(b"x" * (1024**2 + 1))
        return subprocess.CompletedProcess(args, 0)

    docker = FakeDocker(download)
    with downloaded_video(URL, settings, run=docker) as result:
        assert result.path is None and result.reason
    # Proxy and network are always torn down, in that order.
    assert docker.kinds[-2:] == ["kill", "network rm"]
    assert not list(tmp_path.glob("worksfr-video-*"))


def test_docker_missing_on_first_call(settings: Settings) -> None:
    docker = FakeDocker(fail={"network create": FileNotFoundError()})
    with downloaded_video(URL, settings, run=docker) as result:
        assert result.reason == "Docker was not found."


@pytest.mark.parametrize(
    ("step", "expected"),
    [
        ("network create", ["network create", "network rm"]),
        ("proxy", ["network create", "proxy", "kill", "network rm"]),
        ("network connect", ["network create", "proxy", "network connect", "kill", "network rm"]),
    ],
)
def test_setup_failure_tears_down_only_what_was_started(
    step: str, expected: list[str], settings: Settings
) -> None:
    docker = FakeDocker(fail={step: 1})
    with downloaded_video(URL, settings, run=docker) as result:
        assert result.path is None and result.reason == "The video download failed."
    # A failing step still got one kill attempt (which fails here), so kills may be doubled.
    assert [kind for kind in docker.kinds if kind not in ("rm", "exec")] == expected
    assert "downloader" not in docker.kinds


def test_proxy_readiness_is_polled_then_gives_up(settings: Settings, no_sleep: list[float]) -> None:
    docker = FakeDocker(fail={"exec": 1})
    with downloaded_video(URL, settings, run=docker) as result:
        assert result.reason == "The video download failed."
    assert docker.kinds.count("exec") == 10
    assert "downloader" not in docker.kinds
    assert len(no_sleep) == 9 and all(0 < delay <= 1 for delay in no_sleep)


def test_network_removal_retries_while_container_detaches(
    settings: Settings, no_sleep: list[float]
) -> None:
    docker = FakeDocker(network_rm_failures=2)
    with downloaded_video(URL, settings, run=docker):
        pass
    assert docker.kinds.count("network rm") == 3
    assert len(no_sleep) == 2


def test_kill_success_skips_rm(settings: Settings) -> None:
    docker = FakeDocker(fail={"downloader": subprocess.TimeoutExpired("docker", 1)})
    with downloaded_video(URL, settings, run=docker) as result:
        assert result.reason == "Video download timed out."
    assert "rm" not in docker.kinds
    assert docker.kinds[-3:] == ["kill", "kill", "network rm"]


def test_sweep_removes_only_video_containers_networks_and_old_folders(
    settings: Settings, tmp_path: Path
) -> None:
    old = tmp_path / "worksfr-video-old"
    new = tmp_path / "worksfr-video-new"
    other = tmp_path / "worksfr-other"
    for folder in (old, new, other):
        folder.mkdir()
    stale = time.time() - settings.video_download_timeout_seconds - 60
    os.utime(old, (stale, stale))
    os.utime(other, (stale, stale))
    calls: list[list[str]] = []

    def run(args: list[str], **kwargs: Any) -> subprocess.CompletedProcess[str]:
        calls.append(args)
        return subprocess.CompletedProcess(args, 0, stdout="abc\ndef\n")

    sweep_stale_video_downloads(settings, run=run)
    assert calls == [
        ["docker", "ps", "-aq", "--filter", "label=worksfr.video=1"],
        ["docker", "rm", "-f", "abc", "def"],
        ["docker", "network", "ls", "-q", "--filter", "label=worksfr.video=1"],
        ["docker", "network", "rm", "abc", "def"],
    ]
    assert not old.exists()
    assert new.exists()
    assert other.exists()


def test_sweep_swallows_errors(
    settings: Settings, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    (tmp_path / "worksfr-video-old").mkdir()
    stale = time.time() - settings.video_download_timeout_seconds - 60
    os.utime(tmp_path / "worksfr-video-old", (stale, stale))

    def run(args: list[str], **kwargs: Any) -> subprocess.CompletedProcess[str]:
        raise FileNotFoundError

    def fail(path: Any) -> None:
        raise PermissionError

    monkeypatch.setattr("app.video_download.shutil.rmtree", fail)
    sweep_stale_video_downloads(settings, run=run)
    monkeypatch.setattr(tempfile, "gettempdir", fail)
    sweep_stale_video_downloads(settings, run=run)


def test_sweep_skips_rm_when_nothing_is_left(settings: Settings) -> None:
    calls: list[list[str]] = []

    def run(args: list[str], **kwargs: Any) -> subprocess.CompletedProcess[str]:
        calls.append(args)
        return subprocess.CompletedProcess(args, 0, stdout="")

    sweep_stale_video_downloads(settings, run=run)
    assert [call[:3] for call in calls] == [["docker", "ps", "-aq"], ["docker", "network", "ls"]]


def test_caller_exception_still_cleans_up(settings: Settings, tmp_path: Path) -> None:
    def download(args: list[str], **kwargs: Any) -> subprocess.CompletedProcess[str]:
        (mounted_dir(args) / "video.mp4").touch()
        return subprocess.CompletedProcess(args, 0)

    with (
        pytest.raises(RuntimeError, match="caller"),
        downloaded_video(URL, settings, run=FakeDocker(download)),
    ):
        raise RuntimeError("caller")
    assert not list(tmp_path.glob("worksfr-video-*"))


CAP_MESSAGE = "The video is larger than the 1 MB download limit."


@pytest.mark.parametrize(
    ("returncode", "stdout", "stderr"),
    [
        (0, "[download] File is larger than max-filesize (5242880 bytes > 1048576 bytes)", ""),
        (1, "", "ERROR: File is larger than max-filesize. Aborting."),
        (1, "", "OSError: [Errno 27] File too large"),
        (153, "", ""),
    ],
)
def test_over_the_size_limit_has_a_clear_reason(
    returncode: int, stdout: str, stderr: str, settings: Settings
) -> None:
    def download(args: list[str], **kwargs: Any) -> subprocess.CompletedProcess[str]:
        return subprocess.CompletedProcess(args, returncode, stdout=stdout, stderr=stderr)

    with downloaded_video(URL, settings, run=FakeDocker(download)) as result:
        assert result.path is None
        assert result.reason == CAP_MESSAGE


def test_oversized_file_on_disk_has_the_same_reason(settings: Settings) -> None:
    def download(args: list[str], **kwargs: Any) -> subprocess.CompletedProcess[str]:
        (mounted_dir(args) / "video.mp4").write_bytes(b"x" * (1024**2 + 1))
        return subprocess.CompletedProcess(args, 0)

    with downloaded_video(URL, settings, run=FakeDocker(download)) as result:
        assert result.reason == CAP_MESSAGE


def test_other_failures_keep_their_reason(settings: Settings) -> None:
    def download(args: list[str], **kwargs: Any) -> subprocess.CompletedProcess[str]:
        return subprocess.CompletedProcess(args, 1, stderr="ERROR: Video unavailable")

    with downloaded_video(URL, settings, run=FakeDocker(download)) as result:
        assert result.reason == "The video download failed."


@pytest.mark.docker
def test_download_real_video(settings: Settings) -> None:
    settings.video_download_max_mb = 1024
    with downloaded_video(URL, settings) as result:
        assert result.path is not None, result.reason
        assert result.path.is_file()
        directory = result.path.parent
    assert not directory.exists()
