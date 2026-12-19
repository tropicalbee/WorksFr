import logging
import subprocess
from pathlib import Path
from typing import Any
from unittest.mock import Mock

import pytest
from fastapi.testclient import TestClient

from app.config import Settings
from app.sandbox.docker_sandbox import sweep_stale_sandboxes


def test_prunes_only_stopped_labeled_containers_then_unused_labeled_networks() -> None:
    run = Mock(return_value=subprocess.CompletedProcess([], 0))

    sweep_stale_sandboxes(Settings(_env_file=None), run=run)

    assert [call.args[0] for call in run.call_args_list] == [
        [
            "docker",
            "container",
            "prune",
            "-f",
            "--filter",
            "label=worksfr=1",
            "--filter",
            "until=10m",
        ],
        [
            "docker",
            "network",
            "prune",
            "-f",
            "--filter",
            "label=worksfr=1",
            "--filter",
            "until=10m",
        ],
    ]
    for call in run.call_args_list:
        assert call.kwargs == {
            "timeout": 30,
            "capture_output": True,
            "text": True,
            "encoding": "utf-8",
            "errors": "replace",
            "check": False,
        }


@pytest.mark.parametrize("failed_call", [0, 1])
@pytest.mark.parametrize("failure", ["nonzero", "timeout", "missing"])
def test_failures_warn_once_without_details_and_allow_other_prune(
    failed_call: int, failure: str, caplog: pytest.LogCaptureFixture
) -> None:
    private = "private command output"
    failures: dict[str, Any] = {
        "nonzero": subprocess.CompletedProcess([], 1, stdout=private, stderr=private),
        "timeout": subprocess.TimeoutExpired(private, 30, output=private),
        "missing": FileNotFoundError(private),
    }
    outcomes = [subprocess.CompletedProcess([], 0), subprocess.CompletedProcess([], 0)]
    outcomes[failed_call] = failures[failure]
    run = Mock(side_effect=outcomes)

    with caplog.at_level(logging.WARNING, logger="app.sandbox.docker_sandbox"):
        sweep_stale_sandboxes(Settings(_env_file=None), run=run)

    assert run.call_count == 2
    assert len(caplog.records) == 1
    expected_type = {
        "nonzero": "CalledProcessError",
        "timeout": "TimeoutExpired",
        "missing": "FileNotFoundError",
    }[failure]
    resource = "containers" if failed_call == 0 else "networks"
    assert (
        caplog.records[0].message == f"Could not remove old sandbox {resource} ({expected_type})."
    )
    assert private not in caplog.text
    assert caplog.records[0].exc_info is None


@pytest.mark.parametrize("video_download", [False, True])
def test_startup_sweeps_sandboxes_after_video_downloads(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, video_download: bool
) -> None:
    from app.main import create_app

    calls: list[tuple[str, Settings]] = []
    monkeypatch.setattr(
        "app.main.sweep_stale_video_downloads", lambda settings: calls.append(("video", settings))
    )
    monkeypatch.setattr(
        "app.main.sweep_stale_sandboxes", lambda settings: calls.append(("sandbox", settings))
    )
    settings = Settings(
        _env_file=None,
        providers=[],
        video_download=video_download,
        database_path=str(tmp_path / "checks.db"),
    )
    with TestClient(create_app(settings), client=("127.0.0.1", 50000)) as client:
        assert client.get("/api/health").status_code == 200
    assert calls == ([("video", settings)] if video_download else []) + [("sandbox", settings)]
