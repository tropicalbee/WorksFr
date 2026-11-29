"""Download a public YouTube video stream in an isolated Docker container."""

import logging
import os
import re
import shutil
import stat
import subprocess
import tempfile
import time
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path
from typing import Protocol
from uuid import uuid4

from app.config import Settings
from app.extract.video import redact_code

logger = logging.getLogger(__name__)
_WATCH_URL = re.compile(r"https://www\.youtube\.com/watch\?v=[A-Za-z0-9_-]{11}")
_VIDEO_FILE = re.compile(r"video\.[A-Za-z0-9]+")
_VIDEO_LABEL = "worksfr.video=1"
_TEMP_PREFIX = "worksfr-video-"
_TIMEOUT_MARGIN_SECONDS = 30
_PROXY_TIMEOUT_MARGIN_SECONDS = 60  # outlives the downloader so it never ends first
_PROXY_SCRIPT = "/opt/egress_proxy.py"
_PROXY_ALIAS = "proxy"
_PROXY_PORT = 3128
_READY_ATTEMPTS = 10
_NETWORK_RM_ATTEMPTS = 3
_RETRY_SECONDS = 0.5
_SIGXFSZ_EXIT = 153  # 128 + SIGXFSZ (25): the fsize ulimit stopped a write
_sleep = time.sleep


class Runner(Protocol):
    def __call__(
        self,
        args: list[str],
        /,
        *,
        timeout: int,
        capture_output: bool,
        text: bool,
        encoding: str,
        errors: str,
        check: bool,
    ) -> subprocess.CompletedProcess[str]: ...


@dataclass(frozen=True)
class DownloadResult:
    path: Path | None
    reason: str = ""


def _hardening(settings: Settings) -> list[str]:
    """Container limits shared by the downloader and the egress proxy."""
    return [
        "--user",
        "10001:10001",
        "--read-only",
        "--cap-drop",
        "ALL",
        "--security-opt",
        "no-new-privileges",
        "--memory",
        settings.video_tools_memory,
        "--memory-swap",
        settings.video_tools_memory,
        "--cpus",
        str(settings.video_tools_cpus).removesuffix(".0"),
        "--pids-limit",
        str(settings.video_tools_pids_limit),
        "--pull",
        "never",
        "--label",
        "worksfr=1",
        "--label",
        _VIDEO_LABEL,
    ]


def _network_args(network: str) -> list[str]:
    return ["docker", "network", "create", "--internal", "--label", _VIDEO_LABEL, network]


def _proxy_args(settings: Settings, name: str) -> list[str]:
    # Starts on the default bridge, the only container with a route out. It is joined to
    # the internal network afterwards, so the downloader never gets a bridge of its own.
    return [
        "docker",
        "run",
        "-d",
        "--rm",
        "--name",
        name,
        "--network",
        "bridge",
        *_hardening(settings),
        "--",
        settings.video_tools_image,
        "timeout",
        str(settings.video_download_timeout_seconds + _PROXY_TIMEOUT_MARGIN_SECONDS),
        "python",
        _PROXY_SCRIPT,
    ]


def _connect_args(network: str, proxy: str) -> list[str]:
    return ["docker", "network", "connect", "--alias", _PROXY_ALIAS, network, proxy]


def _ready_args(proxy: str) -> list[str]:
    probe = f"import socket; socket.create_connection(('127.0.0.1', {_PROXY_PORT}), 2).close()"
    return ["docker", "exec", proxy, "python", "-c", probe]


def _args(url: str, settings: Settings, out: Path, name: str, network: str) -> list[str]:
    return [
        "docker",
        "run",
        "--rm",
        "--name",
        name,
        "--network",
        network,
        "--tmpfs",
        f"/tmp:size={settings.video_tools_tmpfs_mb}m",
        "--ulimit",
        f"fsize={settings.video_download_max_mb * 1024**2}",
        *_hardening(settings),
        "-v",
        f"{out}:/out",
        "--",
        settings.video_tools_image,
        # Backstop: ends the container even if the host-side docker CLI is killed.
        "timeout",
        str(settings.video_download_timeout_seconds + _TIMEOUT_MARGIN_SECONDS),
        "yt-dlp",
        "--ignore-config",
        "--no-playlist",
        "--no-cache-dir",
        "--no-exec",
        "--restrict-filenames",
        "--proxy",
        f"http://{_PROXY_ALIAS}:{_PROXY_PORT}",
        "-f",
        "bv*[height<=720][ext=mp4]/bv*[height<=720]",
        "--max-filesize",
        f"{settings.video_download_max_mb}M",
        "--match-filter",
        f"!is_live & duration <= {settings.video_max_minutes * 60}",
        "-o",
        "/out/video.%(ext)s",
        "--",
        url,
    ]


def _docker(args: list[str], run: Runner, timeout: int) -> subprocess.CompletedProcess[str]:
    return run(
        args,
        timeout=timeout,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        check=False,
    )


def _stop_container(name: str, run: Runner) -> None:
    try:
        if not _docker(["docker", "kill", name], run, 5).returncode:
            return
    except Exception:
        pass
    try:
        _docker(["docker", "rm", "-f", name], run, 10)
    except Exception:
        pass


def _remove_network(name: str, run: Runner) -> None:
    # A killed --rm container can take a moment to detach, so retry a few times.
    for attempt in range(_NETWORK_RM_ATTEMPTS):
        try:
            if not _docker(["docker", "network", "rm", name], run, 10).returncode:
                return
        except Exception:
            pass
        if attempt + 1 < _NETWORK_RM_ATTEMPTS:
            _sleep(_RETRY_SECONDS)


def sweep_stale_video_downloads(settings: Settings, *, run: Runner = subprocess.run) -> None:
    """Remove video containers, networks and temp folders left behind by a crashed backend."""
    try:
        listed = _docker(["docker", "ps", "-aq", "--filter", f"label={_VIDEO_LABEL}"], run, 10)
        ids = listed.stdout.split() if not listed.returncode else []
        if ids:
            _docker(["docker", "rm", "-f", *ids], run, 30)
    except Exception as exc:
        logger.warning("Could not remove old video containers (%s).", type(exc).__name__)
    try:
        listed = _docker(
            ["docker", "network", "ls", "-q", "--filter", f"label={_VIDEO_LABEL}"], run, 10
        )
        networks = listed.stdout.split() if not listed.returncode else []
        if networks:
            _docker(["docker", "network", "rm", *networks], run, 30)
    except Exception as exc:
        logger.warning("Could not remove old video networks (%s).", type(exc).__name__)
    try:
        cutoff = time.time() - settings.video_download_timeout_seconds
        for folder in Path(tempfile.gettempdir()).glob(f"{_TEMP_PREFIX}*"):
            try:
                if folder.is_dir() and folder.stat().st_mtime < cutoff:
                    shutil.rmtree(folder)
            except OSError as exc:
                logger.warning("Could not remove an old video folder (%s).", type(exc).__name__)
    except Exception as exc:
        logger.warning("Could not sweep old video folders (%s).", type(exc).__name__)


@dataclass
class _Stack:
    """The containers and network of one download, and which of them may exist."""

    downloader: str
    proxy: str
    network: str
    has_network: bool = False
    has_proxy: bool = False
    has_downloader: bool = False


def _start_egress(stack: _Stack, settings: Settings, run: Runner) -> str:
    """Create the internal network and the proxy. Returns a failure reason, or ''."""
    failed = "The video download failed."
    stack.has_network = True
    created = _docker(_network_args(stack.network), run, 15)
    if created.returncode:
        logger.info("Could not create the video network: %s", (created.stderr or "")[:500])
        return failed
    stack.has_proxy = True
    started = _docker(_proxy_args(settings, stack.proxy), run, 30)
    if started.returncode:
        logger.info("Could not start the video proxy: %s", (started.stderr or "")[:500])
        return failed
    joined = _docker(_connect_args(stack.network, stack.proxy), run, 15)
    if joined.returncode:
        logger.info("Could not join the video proxy to its network.")
        return failed
    for attempt in range(_READY_ATTEMPTS):
        if not _docker(_ready_args(stack.proxy), run, 5).returncode:
            return ""
        if attempt + 1 < _READY_ATTEMPTS:
            _sleep(_RETRY_SECONDS)
    logger.info("The video proxy did not become ready.")
    return failed


def _teardown(stack: _Stack, run: Runner) -> None:
    """Downloader first, then the proxy, then the network."""
    if stack.has_downloader:
        _stop_container(stack.downloader, run)
    if stack.has_proxy:
        _stop_container(stack.proxy, run)
    if stack.has_network:
        _remove_network(stack.network, run)


def _over_limit(completed: subprocess.CompletedProcess[str]) -> bool:
    """True when yt-dlp refused the video for size: max-filesize skip or the fsize ulimit."""
    text = f"{completed.stdout or ''}\n{completed.stderr or ''}".lower()
    return (
        "larger than max-filesize" in text
        or "file too large" in text
        or completed.returncode == _SIGXFSZ_EXIT
    )


def _download(url: str, settings: Settings, out: Path, run: Runner) -> DownloadResult:
    base = f"{_TEMP_PREFIX}{uuid4().hex}"
    stack = _Stack(downloader=base, proxy=f"{base}-proxy", network=f"{base}-net")
    try:
        failure = _start_egress(stack, settings, run)
        if failure:
            return DownloadResult(None, failure)
        stack.has_downloader = True
        completed = run(
            _args(url, settings, out, stack.downloader, stack.network),
            timeout=settings.video_download_timeout_seconds,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            check=False,
        )
        # The container removes itself after a normal exit, so it needs no stop.
        stack.has_downloader = False
    except FileNotFoundError:
        return DownloadResult(None, "Docker was not found.")
    except BaseException as exc:
        # The daemon can keep running after its attached CLI exits unexpectedly. The
        # finally block below stops whatever is still running.
        if isinstance(exc, subprocess.TimeoutExpired):
            return DownloadResult(None, "Video download timed out.")
        if not isinstance(exc, Exception):
            raise
        logger.info("Video download could not be completed (%s).", type(exc).__name__)
        return DownloadResult(None, "The video download failed.")
    finally:
        _teardown(stack, run)
    too_big = f"The video is larger than the {settings.video_download_max_mb} MB download limit."
    if _over_limit(completed):
        return DownloadResult(None, too_big)
    if completed.returncode:
        logger.info("Video download failed: %s", redact_code(completed.stderr or "")[:2000])
        return DownloadResult(None, "The video download failed.")

    files = list(out.iterdir())
    if len(files) != 1 or not _VIDEO_FILE.fullmatch(files[0].name):
        return DownloadResult(None, "The download did not produce exactly one video file.")
    path = files[0]
    info = path.lstat()
    if not stat.S_ISREG(info.st_mode):
        return DownloadResult(None, "The download output is not a regular video file.")
    if info.st_size > settings.video_download_max_mb * 1024**2:
        return DownloadResult(None, too_big)
    return DownloadResult(path)


@contextmanager
def downloaded_video(
    url: str, settings: Settings, *, run: Runner = subprocess.run
) -> Iterator[DownloadResult]:
    if not settings.video_download:
        yield DownloadResult(None, "Video download is off.")
        return
    if not _WATCH_URL.fullmatch(url):
        yield DownloadResult(None, "Provide a canonical YouTube video URL.")
        return

    folder: Path | None = None
    try:
        try:
            folder = Path(tempfile.mkdtemp(prefix=_TEMP_PREFIX))
            out = folder / "out"
            out.mkdir()
            # The container UID can write the bind mount. Its host parent stays private.
            if os.name == "posix":
                out.chmod(0o777)
            result = _download(url, settings, out, run)
        except (OSError, ValueError, subprocess.SubprocessError) as exc:
            logger.info("Video download could not be completed (%s).", type(exc).__name__)
            result = DownloadResult(None, "Could not prepare or read the video download.")
        yield result
    finally:
        if folder is not None:
            try:
                shutil.rmtree(folder)
            except OSError as exc:
                logger.warning("Could not clean up the video download (%s).", type(exc).__name__)
