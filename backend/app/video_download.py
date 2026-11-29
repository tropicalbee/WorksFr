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


def _args(url: str, settings: Settings, out: Path, name: str) -> list[str]:
    return [
        "docker",
        "run",
        "--rm",
        "--name",
        name,
        "--network",
        "bridge",
        "--user",
        "10001:10001",
        "--read-only",
        "--tmpfs",
        f"/tmp:size={settings.video_tools_tmpfs_mb}m",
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
        "--ulimit",
        f"fsize={settings.video_download_max_mb * 1024**2}",
        "--pull",
        "never",
        "--label",
        "worksfr=1",
        "--label",
        _VIDEO_LABEL,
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


def sweep_stale_video_downloads(settings: Settings, *, run: Runner = subprocess.run) -> None:
    """Remove video containers and temp folders left behind by a crashed backend."""
    try:
        listed = _docker(["docker", "ps", "-aq", "--filter", f"label={_VIDEO_LABEL}"], run, 10)
        ids = listed.stdout.split() if not listed.returncode else []
        if ids:
            _docker(["docker", "rm", "-f", *ids], run, 30)
    except Exception as exc:
        logger.warning("Could not remove old video containers (%s).", type(exc).__name__)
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


def _download(url: str, settings: Settings, out: Path, run: Runner) -> DownloadResult:
    name = f"{_TEMP_PREFIX}{uuid4().hex}"
    args = _args(url, settings, out, name)
    try:
        completed = run(
            args,
            timeout=settings.video_download_timeout_seconds,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            check=False,
        )
    except FileNotFoundError:
        return DownloadResult(None, "Docker was not found.")
    except BaseException as exc:
        # The daemon can keep running after its attached CLI exits unexpectedly.
        _stop_container(name, run)
        if isinstance(exc, subprocess.TimeoutExpired):
            return DownloadResult(None, "Video download timed out.")
        if not isinstance(exc, Exception):
            raise
        logger.info("Video download could not be completed (%s).", type(exc).__name__)
        return DownloadResult(None, "The video download failed.")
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
        return DownloadResult(None, "The video exceeds the download size limit.")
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
