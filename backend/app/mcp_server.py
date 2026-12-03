"""MCP server that lets an agent use WorksFr through its HTTP API.

The sandbox stays in the backend. This process never runs tutorial code.
Run stdio with `python -m app.mcp_server`, or HTTP with `--http`.
"""

import argparse
import asyncio
import hmac
import ipaddress
import sys
from difflib import unified_diff
from typing import Any, Literal

import httpx
import uvicorn
from mcp.server.mcpserver import Context, MCPServer
from mcp.server.mcpserver.exceptions import ToolError
from mcp.server.transport_security import TransportSecuritySettings
from starlette.responses import Response
from starlette.types import ASGIApp, Receive, Scope, Send

from app.config import Settings, get_settings

POLL_SECONDS = 2
POLL_AFTER_SECONDS = 10
GRACE_SECONDS = 60
MAX_OUTPUT_CHARS = 2000

_sleep = asyncio.sleep
_transport: httpx.AsyncBaseTransport | None = None

LABEL_HELP = (
    "Step labels. works means it ran with no error. deprecated means it ran but the library "
    "warns the API is going away. broken means it failed in the sandbox. cant_verify means a "
    "requirement such as a real API key, GPU, large download or keyboard input prevented "
    "verification. Verdicts for broken steps. fixed means the replacement code ran in the "
    "sandbox with no error. fixed_unverified means it got past the broken API but stopped "
    "later only because the sandbox lacks a key, network or data. failed means no working "
    "fix was found. A fix counts only because it ran in the "
    "sandbox. output shows what the step printed in the sandbox (stdout, then stderr), "
    "from the replacement when there is one, cut at 2,000 characters. "
    "output_check reports whether the run output matches the tutorial's shown output "
    "(matches or matches_ignoring), differs, or was not compared (not_compared). "
    "The comparison leaves labels and verdicts unchanged. "
    "There is no score or grade. Read the output before you run the code."
    " Can't-verify reason_code values: needs_api_key means a real API key is needed; "
    "needs_gpu means a GPU is needed; needs_network means network access is needed; "
    "needs_large_download means a large download is needed; needs_input means keyboard "
    "input is needed; needs_data_file means the step reads a data file the tutorial "
    "does not include; needs_display means a browser or display is needed; install_failed "
    "means a dependency failed to install; package_too_large means a dependency exceeds "
    "the sandbox size limit; depends_on_unverified_step means an earlier step left a "
    "dependency unverified; other means a different sandbox limitation."
)

mcp = MCPServer(
    "worksfr",
    instructions=(
        "Checks whether tutorials still work with today's library versions. It supports Python, "
        "JavaScript, TypeScript, C and C++ from web pages, pasted code, notebooks and "
        "YouTube videos. For clients with short tool timeouts, use start_check plus get_report "
        "instead of check_tutorial or check_code, which wait until the check ends and can take "
        "many minutes. " + LABEL_HELP
    ),
)


class WorksFrUnavailable(ToolError):
    """A backend problem, shown to the agent as a tool error."""


def _base_url() -> str:
    return get_settings().worksfr_api_url.rstrip("/")


def _error_detail(response: httpx.Response) -> str:
    try:
        detail = response.json().get("detail")
    except (ValueError, AttributeError):
        detail = None
    return str(detail) if detail else response.text[:200]


async def _request(method: str, path: str, **kwargs: Any) -> Any:
    base = _base_url()
    token = get_settings().api_token.get_secret_value()
    headers = {"Authorization": f"Bearer {token}"} if token else None
    try:
        async with httpx.AsyncClient(
            base_url=base, headers=headers, transport=_transport, timeout=30
        ) as client:
            response = await client.request(method, path, **kwargs)
    except httpx.TransportError:
        raise WorksFrUnavailable(
            f"WorksFr's backend isn't reachable at {base}. Start it with: uvicorn app.main:app"
        ) from None
    if response.is_error:
        detail = _error_detail(response)
        if token:
            detail = detail.replace(token, "[redacted]")
        raise WorksFrUnavailable(
            f"WorksFr's backend returned HTTP {response.status_code}: {detail}"
        )
    return response.json()


def _truncate_output(output: str) -> str:
    if len(output) > MAX_OUTPUT_CHARS:
        return output[:MAX_OUTPUT_CHARS] + "\n... (output truncated)"
    return output


def _summarize(report: dict[str, Any]) -> dict[str, Any]:
    steps = []
    for step in report.get("steps", []):
        row: dict[str, Any] = {
            "step": step["idx"] + 1,
            "label": step.get("label"),
            "reason": step.get("reason", ""),
            "verdict": step.get("verdict"),
        }
        for field in ("kind", "read_agreement", "reason_code"):
            if step.get(field) is not None:
                row[field] = step[field]
        if output := step.get("output"):
            row["output"] = _truncate_output(output)
        if (output_check := step.get("output_check")) is not None:
            row["output_check"] = {
                "status": output_check["status"],
                "reason": output_check["reason"],
                "shown": _truncate_output(output_check["shown"]),
            }
        if (seconds := step.get("video_timestamp")) is not None:
            hours, remaining = divmod(seconds, 3600)
            minutes, seconds_in_minute = divmod(remaining, 60)
            row["video_seconds"] = seconds
            row["video_time"] = (
                f"{hours}:{minutes:02d}:{seconds_in_minute:02d}"
                if hours
                else f"{minutes}:{seconds_in_minute:02d}"
            )
        if step.get("low_confidence"):
            row["low_confidence"] = True
        if step.get("verdict") in ("fixed", "fixed_unverified"):
            row["replacement"] = step["final_code"]
            row["diff"] = "\n".join(
                unified_diff(
                    step["original_code"].splitlines(),
                    step["final_code"].splitlines(),
                    fromfile="tutorial",
                    tofile="fixed",
                    lineterm="",
                )
            )
            accepted = next(
                (
                    attempt
                    for attempt in reversed(step.get("repair_attempts", []))
                    if attempt.get("verdict") == step["verdict"]
                ),
                None,
            )
            if accepted and accepted.get("evidence_urls"):
                row["evidence"] = accepted["evidence_urls"]
            if step.get("explanation"):
                row["explanation"] = step["explanation"]
        steps.append(row)
    summary: dict[str, Any] = {
        "check_id": report["id"],
        "status": report["status"],
        "title": report.get("title"),
        "source": report.get("source"),
        "library_versions": report.get("versions", {}),
        "failed_packages": report.get("failed_packages", []),
        "steps": steps,
    }
    if report.get("error"):
        summary["error"] = report["error"]
    if report["status"] == "running":
        summary["poll_after_seconds"] = POLL_AFTER_SECONDS
    for field in ("published", "published_before", "date_source"):
        if report.get(field) is not None:
            summary[field] = report[field]
    return summary


async def _progress(ctx: Context | None, step: float, message: str) -> None:
    if ctx is None:
        return
    try:
        await ctx.report_progress(step, None, message)
    except Exception:
        pass


async def _wait_for_report(check_id: str, ctx: Context | None) -> dict[str, Any]:
    limit = get_settings().check_timeout_seconds + GRACE_SECONDS
    loop = asyncio.get_running_loop()
    deadline = loop.time() + limit
    polls = 0
    while True:
        report = await _request("GET", f"/api/checks/{check_id}")
        if report["status"] in ("done", "failed"):
            return _summarize(report)
        if loop.time() >= deadline:
            raise WorksFrUnavailable(
                f"Check {check_id} was still running after {limit} seconds. "
                "Call get_report later to read the result."
            )
        polls += 1
        await _progress(ctx, polls, f"Check {check_id} is running")
        await _sleep(POLL_SECONDS)


_TUTORIAL_DOC = (
    "Check a web page, a notebook URL or a YouTube video. Supports Python, JavaScript, "
    "TypeScript, C and C++. Runs code steps in a Docker sandbox and tries to repair broken "
    "steps. Waits until the check ends, which can take many minutes. For clients with short "
    "tool timeouts, use start_check plus get_report. " + LABEL_HELP
)
_CODE_DOC = (
    "Check pasted tutorial code in Python, JavaScript, TypeScript, C or C++. "
    "Set language to auto to detect it. Runs and repairs code the same way as check_tutorial. "
    "Waits until the check ends, which can take many minutes. For clients with short tool "
    "timeouts, use start_check plus get_report. " + LABEL_HELP
)
_REPORT_DOC = (
    "Return the status, library versions, failed packages and steps of an existing check. "
    "When available, includes publication dates, video timestamps and flags for code that "
    "may have been misread from video. Running reports include the steps finished so far "
    "and poll_after_seconds, which says when to call get_report again. " + LABEL_HELP
)


@mcp.tool(
    description="Start a tutorial check and return its check_id immediately. Provide exactly one "
    "of url or code. Use get_report to read partial progress and the final report; follow its "
    "poll_after_seconds while the check is running."
)
async def start_check(
    url: str | None = None,
    code: str | None = None,
    title: str | None = None,
    language: Literal["auto", "python", "javascript", "typescript", "c", "cpp"] = "auto",
) -> dict[str, Any]:
    if (url is None) == (code is None):
        raise WorksFrUnavailable("Provide exactly one of url or code.")
    if url is not None:
        created = await _request("POST", "/api/checks", json={"url": url})
    else:
        created = await _request(
            "POST", "/api/checks/code", json={"code": code, "title": title, "language": language}
        )
    return {
        "check_id": created["check_id"],
        "status": "running",
        "poll_after_seconds": POLL_AFTER_SECONDS,
    }


@mcp.tool(description=_TUTORIAL_DOC)
async def check_tutorial(url: str, ctx: Context | None = None) -> dict[str, Any]:
    created = await _request("POST", "/api/checks", json={"url": url})
    return await _wait_for_report(created["check_id"], ctx)


@mcp.tool(description=_CODE_DOC)
async def check_code(
    code: str,
    title: str | None = None,
    language: Literal["auto", "python", "javascript", "typescript", "c", "cpp"] = "auto",
    ctx: Context | None = None,
) -> dict[str, Any]:
    created = await _request(
        "POST", "/api/checks/code", json={"code": code, "title": title, "language": language}
    )
    return await _wait_for_report(created["check_id"], ctx)


@mcp.tool(description=_REPORT_DOC)
async def get_report(check_id: str) -> dict[str, Any]:
    return _summarize(await _request("GET", f"/api/checks/{check_id}"))


@mcp.tool()
async def recent_checks(limit: int = 10) -> list[dict[str, Any]]:
    """List the most recent checks: id, title, status and created_at."""
    reports = await _request("GET", "/api/checks")
    return [
        {
            "id": r["id"],
            "title": r.get("title"),
            "status": r["status"],
            "created_at": r.get("created_at", ""),
        }
        for r in reports[: max(limit, 0)]
    ]


def _http_loopback(host: str) -> bool:
    if host.casefold() == "localhost":
        return True
    try:
        return ipaddress.ip_address(host).is_loopback
    except ValueError:
        return False


class RequireMcpHttpAccess:
    def __init__(
        self,
        app: ASGIApp,
        *,
        token: str,
        allowed_origins: list[str],
        allowed_hosts: list[str] | None,
    ) -> None:
        self.app = app
        self._token = token.encode()
        self._origins = {origin.encode() for origin in allowed_origins}
        self._hosts = (
            {host.encode() for host in allowed_hosts} if allowed_hosts is not None else None
        )

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] not in ("http", "lifespan"):
            if scope["type"] == "websocket":
                await send({"type": "websocket.close", "code": 1008})
            return
        if scope["type"] == "http":
            headers = scope.get("headers", [])
            if self._token:
                authorizations = [
                    value for name, value in headers if name.lower() == b"authorization"
                ]
                scheme, _, supplied = (
                    authorizations[0].partition(b" ")
                    if len(authorizations) == 1
                    else (b"", b"", b"")
                )
                if scheme.lower() != b"bearer" or not hmac.compare_digest(self._token, supplied):
                    await Response(
                        "MCP HTTP requests need a valid bearer token.",
                        status_code=401,
                        headers={"WWW-Authenticate": "Bearer"},
                    )(scope, receive, send)
                    return
            origins = [value for name, value in headers if name.lower() == b"origin"]
            if len(origins) > 1 or (origins and origins[0] not in self._origins):
                await Response("This Origin is not allowed.", status_code=403)(scope, receive, send)
                return
            if self._hosts is not None:
                hosts = [value for name, value in headers if name.lower() == b"host"]
                if len(hosts) != 1 or hosts[0] not in self._hosts:
                    # Reject before the SDK, whose Host warning includes the supplied value.
                    await Response("This Host is not allowed.", status_code=421)(
                        scope, receive, send
                    )
                    return
        await self.app(scope, receive, send)


class MissingMcpHttpToken(ValueError):
    """HTTP was bound off loopback without its required bearer token."""


def create_http_app(settings: Settings) -> ASGIApp:
    host, port = settings.mcp_http_host, settings.mcp_http_port
    token = settings.mcp_http_token.get_secret_value()
    loopback = _http_loopback(host)
    if not loopback and not token:
        raise MissingMcpHttpToken("Set MCP_HTTP_TOKEN before starting HTTP on a non-loopback host.")
    allowed_origins = [f"http://127.0.0.1:{port}", f"http://localhost:{port}"]
    allowed_hosts = None
    security = None
    if loopback:
        configured_host = f"[{host}]" if ":" in host else host
        names = {"127.0.0.1", "localhost", "[::1]", configured_host}
        allowed_hosts = sorted(f"{name}:{port}" for name in names)
        if port == 80:
            allowed_hosts.extend(sorted(names))
        security = TransportSecuritySettings(
            enable_dns_rebinding_protection=True,
            allowed_hosts=allowed_hosts,
            allowed_origins=allowed_origins,
        )
    # Off loopback, retain the SDK's default Host policy so wildcard bindings work
    # with a real public/LAN Host. Our bearer and exact Origin checks remain active.
    app = mcp.streamable_http_app(
        host=host, json_response=True, stateless_http=True, transport_security=security
    )
    return RequireMcpHttpAccess(
        app, token=token, allowed_origins=allowed_origins, allowed_hosts=allowed_hosts
    )


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--http", action="store_true", help="Serve the streamable HTTP transport")
    args = parser.parse_args(argv)
    if not args.http:
        mcp.run()
        return 0
    settings = get_settings()
    try:
        app = create_http_app(settings)
    except MissingMcpHttpToken:
        print("Set MCP_HTTP_TOKEN before starting HTTP on a non-loopback host.", file=sys.stderr)
        return 2
    uvicorn.run(app, host=settings.mcp_http_host, port=settings.mcp_http_port)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
