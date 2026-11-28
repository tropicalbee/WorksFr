import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def test_security_audit_script() -> None:
    script = (ROOT / "scripts/security-check.ps1").read_text(encoding="utf-8")
    for command in ("pip_audit", "npm audit", "aquasec/trivy", "zricethezav/gitleaks"):
        assert command in script
    images = re.findall(r"(?:aquasec/trivy|zricethezav/gitleaks)[^'\s]*", script)
    assert len(images) == 2
    for image in images:
        assert re.fullmatch(r"[^:]+:v?\d+\.\d+\.\d+@sha256:[a-f0-9]{64}", image)


def test_pre_commit_hook() -> None:
    hook = (ROOT / ".githooks/pre-commit").read_bytes()
    assert hook.startswith(b"#!/bin/sh\n")
    assert b"\r" not in hook
    image = re.search(rb"zricethezav/gitleaks:v\d+\.\d+\.\d+@sha256:[a-f0-9]{64}", hook)
    assert image is not None
    assert image[0] in (ROOT / "scripts/security-check.ps1").read_bytes()


def test_security_dev_dependencies_are_pinned() -> None:
    requirements = (ROOT / "backend/requirements-dev.txt").read_text(encoding="utf-8")
    for package in ("pip-audit", "pip-tools"):
        assert re.search(rf"^{package}==\d+\.\d+\.\d+$", requirements, re.MULTILINE)


def test_security_scanners_use_read_only_mounts_without_the_docker_socket() -> None:
    script = (ROOT / "scripts/security-check.ps1").read_text(encoding="utf-8")
    hook = (ROOT / ".githooks/pre-commit").read_text(encoding="utf-8")
    for source in (script, hook):
        assert "docker.sock" not in source.casefold()
        assert re.findall(r":/repo(?::[a-z]+)?", source) == [":/repo:ro"]
    assert "docker save " in script
    assert re.findall(r":/scan(?::[a-z]+)?", script) == [":/scan:ro"]
    assert '--input "/scan/${Image}.tar"' in script


def test_dockerfiles_apply_debian_security_updates_and_keep_digest_pins() -> None:
    for name in ("sandbox", "video-tools"):
        dockerfile = (ROOT / name / "Dockerfile").read_text(encoding="utf-8")
        update = dockerfile.index("apt-get update")
        upgrade = dockerfile.index("apt-get upgrade -y --no-install-recommends")
        install = dockerfile.index("apt-get install")
        assert update < upgrade < install
        for base in re.findall(r"^FROM (\S+)", dockerfile, re.MULTILINE):
            assert re.search(r"@sha256:[a-f0-9]{64}$", base)
        assert "docker.sock" not in dockerfile.casefold()


def test_sandbox_pins_npm_before_installing_tsx() -> None:
    dockerfile = (ROOT / "sandbox/Dockerfile").read_text(encoding="utf-8")
    pin = "npm install --global --no-audit --no-fund npm@11.21.3"
    assert pin in dockerfile
    assert dockerfile.index("ln -s ../lib/node_modules/npm/bin/npm-cli.js") < dockerfile.index(pin)
    assert dockerfile.index(pin) < dockerfile.index("tsx@")


def test_trivy_scan_skips_unfixed_findings_and_has_a_long_timeout() -> None:
    script = (ROOT / "scripts/security-check.ps1").read_text(encoding="utf-8")
    trivy_line = next(line for line in script.splitlines() if "$TrivyImage image" in line)
    assert "--ignore-unfixed" in trivy_line
    assert "--timeout 30m" in trivy_line
    assert "--severity HIGH,CRITICAL" in trivy_line
    assert "--exit-code 1" in trivy_line
