"""Repair evidence for JavaScript and TypeScript steps."""

import json
import logging
import re
from typing import Any, Protocol
from urllib.parse import quote, urlsplit

import httpx

from app.config import Settings
from app.extract.libs import npm_package_name, npm_packages_from_code
from app.models import ErrorInfo, ExecResult, ProbeResult
from app.packages import NPM_PACKAGE_NAME
from app.repair.evidence import (
    MAX_PROBES,
    NPM_ORIGIN,
    DocCache,
    Evidence,
    EvidenceItem,
    _cap,
    _fetch,
    _parse_version,
    _probe_item,
    _release_items,
    clean_diagnostic,
    search_evidence,
)
from app.repair.evidence_native import diagnostic_items, native_evidence

logger = logging.getLogger(__name__)
_IDENT = r"[A-Za-z_$][A-Za-z0-9_$]*"
_PATH = rf"{_IDENT}(?:\.{_IDENT})*"
_CALL = re.compile(rf"(?<![\w$.])({_PATH})\.({_IDENT}) is not a (?:function|constructor)")
_UNDEFINED = re.compile(rf"Cannot read properties of undefined \(reading ['\"]({_IDENT})['\"]\)")
_FRAME = re.compile(r"\.(?:[cm]?[jt]s):(\d+):\d+")
_EXPORT = re.compile(
    r"""requested module ['"]([^'"]+)['"] does not provide an export named ['"]([^'"]+)"""
)
_MISSING = re.compile(r"""Cannot find (?:module|package) ['"]([^'"]+)""")
_EXCLUDED = re.compile(
    r"""Package subpath ['"]\./([^'"]+)['"].*?[/\\]node_modules[/\\]"""
    r"""((?:@[^/\\\s]+[/\\])?[^/\\\s]+)[/\\]package\.json"""
)
_LITERAL = r"""['"]([^'"\r\n]+)['"]"""
_BOUND_CALL = re.compile(
    rf"\b(?:const|let|var)\s+({_IDENT})\s*=\s*(?:(await)\s+)?"
    rf"(require|import)\s*\(\s*{_LITERAL}\s*\)"
)
_STATIC_IMPORT = re.compile(rf"\bimport\s+([A-Za-z_$*{{][\w\s$*{{}},]*)\s+from\s*{_LITERAL}")
_SPECIFIER = re.compile(rf"\b(?:from\s*|import\s*|(?:require|import)\s*\(\s*){_LITERAL}")
_NON_CODE = re.compile(
    r"""//[^\r\n]*|/\*[\s\S]*?(?:\*/|\Z)|"(?:\\[\s\S]|[^"\\])*"|'(?:\\[\s\S]|[^'\\])*'"""
    r"""|\x60(?:\\[\s\S]|[^\x60\\])*\x60"""
)
_GITHUB = re.compile(
    r"(?:github:|(?:git\+)?https?://github\.com/)?"
    r"([A-Za-z0-9-]+)/([A-Za-z0-9_.-]+?)(?:\.git)?/?"
)
_VERSION = re.compile(r"\d+\.\d+\.\d+(?:[-+][A-Za-z0-9.+-]+)?")


class NodeProbe(Protocol):
    def __call__(
        self, probe_id: str, target: str, name: str, *, lang: str, package: str
    ) -> ProbeResult | None: ...


def _source_matches(pattern: re.Pattern[str], code: str) -> list[re.Match[str]]:
    tokens = iter(_NON_CODE.finditer(code))
    token = next(tokens, None)
    matches = []
    for match in pattern.finditer(code):
        while token is not None and token.end() <= match.start():
            token = next(tokens, None)
        if token is None or match.start() < token.start():
            matches.append(match)
    return matches


def _binding_sources(code: str) -> dict[str, set[tuple[str, str]]]:
    bindings: dict[str, set[tuple[str, str]]] = {}

    def add(local: str, source: str, target: str) -> None:
        package = npm_package_name(source)
        if package == source and NPM_PACKAGE_NAME.fullmatch(package):
            bindings.setdefault(local, set()).add((package, target))

    for match in _source_matches(_BOUND_CALL, code):
        local, awaited, kind, source = match.groups()
        if kind == "require" or awaited:
            add(local, source, "")
    for match in _source_matches(_STATIC_IMPORT, code):
        clause, source = match.groups()
        if default := re.match(rf"^\s*({_IDENT})(?:\s*,|\s*$)", clause):
            add(default[1], source, "")
        if namespace := re.search(rf"\*\s+as\s+({_IDENT})", clause):
            add(namespace[1], source, "")
        if named := re.search(r"\{([^}]*)\}", clause):
            for token in named[1].split(","):
                if alias := re.fullmatch(rf"\s*({_IDENT})(?:\s+as\s+({_IDENT}))?\s*", token):
                    add(alias[2] or alias[1], source, alias[1])
    return bindings


def _module_probe(source: str, name: str, imported: set[str]) -> list[tuple[str, str, str]]:
    package = npm_package_name(source)
    if source not in imported or not package or not NPM_PACKAGE_NAME.fullmatch(package):
        return []
    if source != package and not source.startswith(f"{package}/"):
        return []
    return [(package, "", name)] if name and len(name) <= 200 else []


def plan_node_probes(
    code: str, error: ErrorInfo, context_code: str = ""
) -> list[tuple[str, str, str]]:
    """Return (package, export path, missing name) without splitting dotted package names."""
    source_code = f"{context_code}\n{code}" if context_code else code
    message = error.message
    imported = {match[1] for match in _source_matches(_SPECIFIER, source_code)}
    if match := _EXPORT.search(message):
        if npm_package_name(match[1]) != match[1]:
            return []
        return _module_probe(match[1], match[2], imported)
    if match := _EXCLUDED.search(message):
        package = match[2].replace("\\", "/")
        return _module_probe(f"{package}/{match[1]}", match[1].split("/")[0], imported)
    if match := _MISSING.search(message):
        package = npm_package_name(match[1])
        if package and match[1].startswith(f"{package}/"):
            subpath = match[1][len(package) + 1 :]
            return _module_probe(match[1], subpath.split("/")[0], imported)
        return []

    bindings = _binding_sources(source_code)
    expressions: list[tuple[str, str]] = []
    if match := _CALL.search(message):
        expressions.append((match[1], match[2]))
    elif match := _UNDEFINED.search(message):
        frame = _FRAME.search(error.traceback)
        if not frame or len(frame[1]) > 8:
            return []
        lines = source_code.splitlines()
        line = int(frame[1])
        if not 1 <= line <= len(lines):
            return []
        access = re.compile(rf"(?<![\w$.])({_PATH})\.{re.escape(match[1])}(?![\w$])")
        expressions.extend((hit[1], match[1]) for hit in _source_matches(access, lines[line - 1]))
        if len(set(expressions)) != 1:
            return []

    probes: list[tuple[str, str, str]] = []
    for expression, name in expressions:
        local, _, tail = expression.partition(".")
        origins = bindings.get(local, set())
        if len(origins) == 1 and len(name) <= 200:
            package, export = next(iter(origins))
            target = ".".join(part for part in (export, tail) if part)
            probe = (package, target, name)
            if probe not in probes:
                probes.append(probe)
    return probes[:MAX_PROBES]


def _npm_metadata(
    package: str, installed: str | None, client: httpx.Client, cache: DocCache
) -> dict[str, Any]:
    if installed is not None and not _VERSION.fullmatch(installed):
        return {}
    url = f"{NPM_ORIGIN}/{quote(package, safe='@')}/{quote(installed or 'latest', safe='')}"
    text = _fetch(url, client, cache, package, installed, "npm")
    try:
        data = json.loads(text) if text is not None else None
    except (ValueError, RecursionError):
        return {}
    return data if isinstance(data, dict) else {}


def _field(document: dict[str, Any], key: str) -> str | None:
    value = document.get(key)
    return clean_diagnostic(value) if isinstance(value, str) and value else None


def _node_engine(document: dict[str, Any]) -> str | None:
    engines = document.get("engines")
    return _field(engines, "node") if isinstance(engines, dict) else None


def _release_repo(document: dict[str, Any]) -> tuple[str, str] | None:
    repository = document.get("repository")
    if isinstance(repository, dict):
        repository = repository.get("url")
    if isinstance(repository, str) and (match := _GITHUB.fullmatch(repository.strip())):
        if match[2] not in (".", ".."):
            return match[1], match[2]
    return None


def _safe_item(item: EvidenceItem, keys: tuple[str, ...] = ()) -> EvidenceItem:
    def redact(text: str) -> str:
        for key in keys:
            if key:
                text = text.replace(key, "<redacted>")
        return clean_diagnostic(text)

    url = None
    if item.url:
        try:
            parsed = urlsplit(item.url)
            if parsed.scheme == "https" and parsed.hostname and not parsed.username:
                url = redact(parsed._replace(query="", fragment="").geturl())
        except ValueError:
            pass
    return item.model_copy(
        update={"title": redact(item.title), "content": redact(item.content), "url": url}
    )


def npm_evidence(
    package: str, installed: str | None, names: list[str], client: httpx.Client, cache: DocCache
) -> list[EvidenceItem]:
    """Collect selected npm fields and matching release notes through the safe fetch cache."""
    if not NPM_PACKAGE_NAME.fullmatch(package):
        return []
    try:
        current = _npm_metadata(package, installed, client, cache) if installed else {}
        latest = _npm_metadata(package, None, client, cache)
        if not current and not latest:
            return []
        old = _field(current, "version") or installed or "unknown"
        new = _field(latest, "version") or "unknown"
        lines = [f"Installed version: {old}", f"Latest version: {new}"]
        if deprecated := _field(current, "deprecated"):
            lines.append(f"Installed release is deprecated: {deprecated}")
        old_engine, new_engine = _node_engine(current), _node_engine(latest)
        if old_engine != new_engine:
            lines.append(
                f"Node engine: installed {old_engine or 'unknown'}, "
                f"latest {new_engine or 'unknown'}"
            )
        items = [
            EvidenceItem(
                source="changelog",
                title=f"npm {package}: installed {old}, latest {new}",
                content="\n".join(lines),
            )
        ]
        if repo := _release_repo(current):
            suffix = f"/{repo[0]}/{repo[1]}/releases"
            data = _fetch(
                f"https://api.github.com/repos{suffix}?per_page=100",
                client,
                cache,
                package,
                installed,
                "github",
                headers={"Accept": "application/vnd.github+json"},
            )
            if data is not None:
                items.extend(
                    _release_items(
                        data,
                        package,
                        installed,
                        names,
                        f"https://github.com{suffix}",
                        parse_tag=lambda tag: _parse_version(tag.rsplit("@", 1)[-1]),
                    )
                )
        return [_safe_item(item) for item in items]
    except Exception:
        logger.debug("npm evidence failed for %s", package, exc_info=True)
        return []


def _docs_host(
    package: str, version: str | None, client: httpx.Client, cache: DocCache
) -> str | None:
    for release in (version, None) if version else (None,):
        homepage = _npm_metadata(package, release, client, cache).get("homepage")
        if isinstance(homepage, str):
            try:
                url = urlsplit(homepage)
                if url.scheme in ("http", "https") and url.hostname and not url.username:
                    return url.hostname
            except ValueError:
                continue
    return None


def gather_other(
    language: str,
    code: str,
    result: ExecResult,
    probe: NodeProbe,
    versions: dict[str, str],
    attempt: int,
    settings: Settings,
    client: httpx.Client,
    cache: DocCache,
    context_code: str = "",
) -> Evidence:
    """Gather ordered evidence for a non-Python step without changing the Python path."""
    keys = tuple(
        key.get_secret_value()
        for key in (
            settings.tavily_api_key,
            settings.video_reader_api_key,
            settings.firecrawl_api_key,
            settings.jina_api_key,
            settings.youtube_api_key,
            *(provider.api_key for provider in settings.providers),
        )
    )
    if language in ("c", "cpp"):
        return Evidence(
            items=[_safe_item(item, keys) for item in native_evidence(code, result, language)]
        )
    error = result.error
    if language not in ("javascript", "typescript") or error is None:
        return Evidence(items=[])

    items = diagnostic_items(result)
    plans = plan_node_probes(code, error, context_code)
    packages = {package: versions.get(package) for package, _, _ in plans}
    for index, (package, target, name) in enumerate(plans, 1):
        probe_id = f"p{index}"
        try:
            reply = probe(probe_id, target, name, lang="javascript", package=package)
        except Exception:
            continue
        if reply is not None:
            label = f"{package}.{target}" if target else package
            items.append(_probe_item(probe_id, label, name, reply))
            packages[package] = packages[package] or reply.version
    for package in sorted(npm_packages_from_code(code)):
        if NPM_PACKAGE_NAME.fullmatch(package):
            packages.setdefault(package, versions.get(package))

    names = list(dict.fromkeys(name for _, _, name in plans))
    for package, version in packages.items():
        items.extend(npm_evidence(package, version, names, client, cache))
    if attempt >= 2 and packages:
        package, version = next(iter(packages.items()))
        host = _docs_host(package, version, client, cache)
        query = _safe_item(items[0], keys).content.split("\n", 1)[0]
        items.extend(
            search_evidence(package, version, _cap(query, 200), host, settings, client, cache)
        )
    return Evidence(items=[_safe_item(item, keys) for item in items])
