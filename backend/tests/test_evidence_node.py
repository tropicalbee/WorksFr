from pathlib import Path
from runpy import run_path

import httpx
import pytest
from test_evidence import MemCache
from test_evidence import stub_dns as stub_dns

from app.config import Settings
from app.models import ErrorInfo, ExecResult, ProbeResult, WarningInfo
from app.packages import NPM_PACKAGE_NAME
from app.repair.evidence import RENDER_CAP
from app.repair.evidence_node import gather_other, npm_evidence, plan_node_probes

FIXTURES = Path(__file__).parent / "fixtures" / "evidence"


@pytest.mark.parametrize(
    ("fixture", "code", "expected"),
    [
        ("node_function", "const x = require('lodash'); x.chunk.old()", ("lodash", "chunk", "old")),
        (
            "node_constructor",
            "import x from 'lodash.chunk'; new x.Old()",
            ("lodash.chunk", "", "Old"),
        ),
        ("node_export", "import {old as x} from '@scope/pkg.name'", ("@scope/pkg.name", "", "old")),
        ("node_subpath", "require('express/private')", ("express", "", "private")),
        ("node_exports", "import('express/private')", ("express", "", "private")),
        ("node_undefined", "const x = require('lodash');\nx.old()", ("lodash", "", "old")),
    ],
)
def test_node_plans(fixture, code, expected):
    text = (FIXTURES / f"{fixture}.stderr.txt").read_text()
    error = ErrorInfo(type="Error", message=text.splitlines()[0], traceback=text)
    assert plan_node_probes(code, error) == [expected]


def test_node_skips_unknown_or_ambiguous_sources():
    error = ErrorInfo(type="TypeError", message="x.old is not a function")
    assert plan_node_probes("const x = require('a'); const x = require('b');", error) == []
    assert plan_node_probes("!!!", error) == []
    assert plan_node_probes("const x = require('fs');", error) == []
    assert plan_node_probes("// const x = require('lodash');", error) == []
    assert plan_node_probes("""const example = "const x = require('lodash');";""", error) == []


def test_npm_name_patterns_agree():
    runner = run_path(str(Path(__file__).resolve().parents[2] / "sandbox" / "runner.py"))
    pattern = runner["NPM_PACKAGE_NAME"]
    for name in ("lodash.chunk", "@scope/pkg.name", "foo_bar", "./x", "/abs", "node:fs", "x;y"):
        assert bool(pattern.fullmatch(name)) == bool(NPM_PACKAGE_NAME.fullmatch(name))


@pytest.mark.parametrize("repository", ["github:user/repo", "https://example.test/user/repo"])
def test_npm_repository_forms(repository):
    hosts = []
    document = (FIXTURES / "npm_string_repository.json").read_text()

    def response(request):
        hosts.append(request.url.host)
        if request.url.host == "api.github.com":
            assert request.url.path == "/repos/user/repo/releases"
            return httpx.Response(200, json=[])
        return httpx.Response(200, text=document.replace("github:user/repo", repository))

    with httpx.Client(transport=httpx.MockTransport(response)) as client:
        assert len(npm_evidence("example", "1.0.0", [], client, MemCache())) == 1
    assert ("api.github.com" in hosts) == repository.startswith("github:")


@pytest.mark.parametrize("status", [200, 503])
def test_npm_handles_oversize_and_unavailable_registry(monkeypatch, status):
    monkeypatch.setattr("app.repair.evidence.MAX_EVIDENCE_BYTES", 16)
    transport = httpx.MockTransport(lambda _: httpx.Response(status, content=b"x" * 17))
    with httpx.Client(transport=transport) as client:
        assert npm_evidence("express", None, [], client, MemCache()) == []


def test_npm_evidence_and_cache():
    seen = []

    def response(request):
        seen.append(request.url.raw_path)
        if request.url.host == "api.github.com":
            fixture = "github_releases_express.json"
        else:
            fixture = f"npm_express_{request.url.path.rsplit('/', 1)[-1]}.json"
        return httpx.Response(200, text=(FIXTURES / fixture).read_text())

    cache = MemCache()
    with httpx.Client(transport=httpx.MockTransport(response)) as client:
        items = npm_evidence("@scope/pkg.name", "4.18.2", ["old"], client, cache)
        assert seen[0] == b"/@scope%2Fpkg.name/4.18.2"
        assert "deprecated" in items[0].content.lower()
        assert "4.18.2" in items[0].title and "5.0.0" in items[0].title
        assert items[1].removed_in == ("@scope/pkg.name", "4.18.0")
        assert len(items) == 2
        count = len(seen)
        assert npm_evidence("@scope/pkg.name", "4.18.2", ["old"], client, cache) == items
        assert npm_evidence("../bad", None, [], client, cache) == []
        assert len(seen) == count


@pytest.mark.parametrize("attempt", [1, 2])
def test_gather_order(attempt):
    path = "/work/check/node_modules/express/package.json"
    message = f"Package subpath './private' is not defined by \"exports\" in {path}"
    result = ExecResult(
        id="s",
        status="error",
        error=ErrorInfo(type="Error", message=message),
        warnings=[WarningInfo(category="Warning", message="notice")],
    )

    def response(request):
        if request.method == "POST":
            assert b"expressjs.com" in request.content
            return httpx.Response(200, json={"results": [{"content": "x" * 50000}] * 20})
        if request.url.host == "api.github.com":
            return httpx.Response(200, json=[])
        fixture = f"npm_express_{request.url.path.rsplit('/', 1)[-1]}.json"
        return httpx.Response(200, text=(FIXTURES / fixture).read_text())

    def probe(probe_id, target, name, *, lang, package):
        assert (probe_id, target, name, lang, package) == (
            "p1",
            "",
            "private",
            "javascript",
            "express",
        )
        return ProbeResult(
            id=probe_id, status="ok", target_found=True, package=package, version="4.18.2"
        )

    with httpx.Client(transport=httpx.MockTransport(response)) as client:
        evidence = gather_other(
            "typescript",
            "import('express/private')",
            result,
            probe,
            {},
            attempt,
            Settings(_env_file=None, tavily_api_key="fake-test-key"),
            client,
            MemCache(),
        )
    assert [item.source for item in evidence.items[:4]] == [
        "error",
        "warning",
        "probe",
        "changelog",
    ]
    assert ("search" in [item.source for item in evidence.items]) == (attempt == 2)
    rendered = evidence.render()
    assert path not in rendered
    assert len(rendered) <= RENDER_CAP
    assert rendered.index("[error]") < rendered.index("[probe]")
