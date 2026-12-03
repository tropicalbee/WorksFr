import asyncio
import logging
from unittest.mock import AsyncMock, Mock

import pytest
from starlette.testclient import TestClient

from app import mcp_server
from app.config import Settings

TOKEN = "mcp-test-private-token"
INITIALIZE = {
    "jsonrpc": "2.0",
    "id": 1,
    "method": "initialize",
    "params": {
        "protocolVersion": "2025-11-25",
        "capabilities": {},
        "clientInfo": {"name": "worksfr-test", "version": "1"},
    },
}
HEADERS = {"Accept": "application/json, text/event-stream"}


def settings(*, host: str = "127.0.0.1", token: str = TOKEN) -> Settings:
    return Settings(
        _env_file=None,
        providers=[],
        mcp_http_host=host,
        mcp_http_port=8765,
        mcp_http_token=token,
    )


@pytest.mark.parametrize("authorization", [None, "Bearer wrong-token"])
@pytest.mark.parametrize("method", ["POST", "GET", "DELETE", "OPTIONS"])
def test_mcp_http_requires_configured_token(authorization: str | None, method: str) -> None:
    app = mcp_server.create_http_app(settings())
    with TestClient(app, base_url="http://127.0.0.1:8765") as client:
        headers = dict(HEADERS)
        if authorization is not None:
            headers["Authorization"] = authorization
        response = client.request(method, "/mcp", headers=headers)
    assert response.status_code == 401
    assert TOKEN not in response.text


@pytest.mark.parametrize("origin", [None, "http://127.0.0.1:8765", "http://localhost:8765"])
def test_mcp_http_initialize_with_token_and_allowed_origin(origin: str | None) -> None:
    app = mcp_server.create_http_app(settings())
    with TestClient(app, base_url="http://127.0.0.1:8765") as client:
        headers = {**HEADERS, "Authorization": f"Bearer {TOKEN}"}
        if origin is not None:
            headers["Origin"] = origin
        response = client.post("/mcp", json=INITIALIZE, headers=headers)
    assert response.status_code == 200
    assert response.json()["id"] == INITIALIZE["id"]
    assert response.json()["result"]["serverInfo"]["name"] == "worksfr"


@pytest.mark.parametrize(
    "origin",
    ["http://evil.test:8765", "http://localhost:9999", "https://localhost:8765", "null", ""],
)
def test_mcp_http_rejects_other_origins(origin: str) -> None:
    app = mcp_server.create_http_app(settings())
    with TestClient(app, base_url="http://127.0.0.1:8765") as client:
        response = client.post(
            "/mcp",
            json=INITIALIZE,
            headers={**HEADERS, "Authorization": f"Bearer {TOKEN}", "Origin": origin},
        )
    assert response.status_code == 403


@pytest.mark.parametrize("header,status", [("Authorization", 401), ("Origin", 403)])
def test_mcp_http_rejects_duplicate_security_headers(header: str, status: int) -> None:
    headers = [*HEADERS.items(), ("Authorization", f"Bearer {TOKEN}")]
    if header == "Origin":
        headers += [("Origin", "http://localhost:8765"), ("Origin", "http://evil.test:8765")]
    else:
        headers.append(("Authorization", f"Bearer {TOKEN}"))
    with TestClient(
        mcp_server.create_http_app(settings()), base_url="http://127.0.0.1:8765"
    ) as client:
        response = client.post("/mcp", json=INITIALIZE, headers=headers)
    assert response.status_code == status


def test_mcp_http_keeps_loopback_host_protection_without_logging_secrets(
    caplog: pytest.LogCaptureFixture,
) -> None:
    caplog.set_level(logging.DEBUG)
    with TestClient(
        mcp_server.create_http_app(settings()), base_url="http://127.0.0.1:8765"
    ) as client:
        for authorization in ("Bearer wrong-token", f"Bearer {TOKEN}"):
            response = client.post(
                "/mcp",
                json=INITIALIZE,
                headers={**HEADERS, "Authorization": authorization, "Host": TOKEN},
            )
            assert response.status_code in (401, 421)
    assert TOKEN not in caplog.text
    assert "Authorization" not in caplog.text


def test_mcp_http_wildcard_bind_accepts_authenticated_remote_host() -> None:
    app = mcp_server.create_http_app(settings(host="0.0.0.0"))
    with TestClient(app, base_url="http://192.0.2.5:8765") as client:
        response = client.post(
            "/mcp", json=INITIALIZE, headers={**HEADERS, "Authorization": f"Bearer {TOKEN}"}
        )
    assert response.status_code == 200
    assert response.json()["result"]["serverInfo"]["name"] == "worksfr"


@pytest.mark.parametrize("host", ["0.0.0.0", "::", "192.0.2.5", "public.example.test"])
def test_mcp_http_refuses_non_loopback_without_token(host: str) -> None:
    with pytest.raises(ValueError, match="MCP_HTTP_TOKEN"):
        mcp_server.create_http_app(settings(host=host, token=""))


@pytest.mark.parametrize("host", ["127.0.0.1", "::1", "localhost"])
def test_mcp_http_allows_loopback_without_token(host: str) -> None:
    with TestClient(
        mcp_server.create_http_app(settings(host=host, token="")),
        base_url="http://localhost:8765",
    ) as client:
        response = client.post("/mcp", json=INITIALIZE, headers=HEADERS)
    assert response.status_code == 200


def test_mcp_main_stays_stdio_by_default(monkeypatch: pytest.MonkeyPatch) -> None:
    calls = []
    monkeypatch.setattr(mcp_server.mcp, "run", lambda: calls.append("stdio"))
    assert mcp_server.main([]) == 0
    assert calls == ["stdio"]


def test_mcp_main_reports_unsafe_binding_without_starting_server(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setattr(mcp_server, "get_settings", lambda: settings(host="0.0.0.0", token=""))
    monkeypatch.setattr(
        "uvicorn.run", lambda *_args, **_kwargs: pytest.fail("Server must not start")
    )
    assert mcp_server.main(["--http"]) != 0
    assert "MCP_HTTP_TOKEN" in capsys.readouterr().err


def test_mcp_main_http_uses_configured_binding(monkeypatch: pytest.MonkeyPatch) -> None:
    calls = []
    monkeypatch.setattr(mcp_server, "get_settings", lambda: settings(host="192.0.2.5"))
    monkeypatch.setattr("uvicorn.run", lambda app, **kwargs: calls.append(kwargs))
    assert mcp_server.main(["--http"]) == 0
    assert calls == [{"host": "192.0.2.5", "port": 8765}]


@pytest.mark.parametrize("token", ["", TOKEN])
@pytest.mark.parametrize("authorized", [False, True])
def test_mcp_http_rejects_websockets_even_with_a_valid_token(token: str, authorized: bool) -> None:
    app, receive, send = AsyncMock(), AsyncMock(), AsyncMock()
    middleware = mcp_server.RequireMcpHttpAccess(
        app, token=token, allowed_origins=[], allowed_hosts=None
    )
    headers = [(b"authorization", f"Bearer {TOKEN}".encode())] if authorized else []
    asyncio.run(middleware({"type": "websocket", "headers": headers}, receive, send))
    app.assert_not_awaited()
    receive.assert_not_awaited()
    send.assert_awaited_once_with({"type": "websocket.close", "code": 1008})


def test_mcp_http_passes_lifespan_through() -> None:
    app, receive, send = AsyncMock(), AsyncMock(), AsyncMock()
    middleware = mcp_server.RequireMcpHttpAccess(
        app, token=TOKEN, allowed_origins=[], allowed_hosts=None
    )
    scope = {"type": "lifespan"}
    asyncio.run(middleware(scope, receive, send))
    app.assert_awaited_once_with(scope, receive, send)


def test_mcp_http_drops_unknown_scope_types() -> None:
    app, receive, send = AsyncMock(), AsyncMock(), AsyncMock()
    middleware = mcp_server.RequireMcpHttpAccess(
        app, token=TOKEN, allowed_origins=[], allowed_hosts=None
    )
    asyncio.run(middleware({"type": "unknown"}, receive, send))
    app.assert_not_awaited()
    receive.assert_not_awaited()
    send.assert_not_awaited()


def test_mcp_main_preserves_unrelated_value_errors(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    error = ValueError("Invalid transport configuration")
    monkeypatch.setattr(mcp_server, "get_settings", lambda: settings())
    monkeypatch.setattr(mcp_server, "create_http_app", Mock(side_effect=error))
    server = Mock()
    monkeypatch.setattr("uvicorn.run", server)
    with pytest.raises(ValueError) as raised:
        mcp_server.main(["--http"])
    assert raised.value is error
    server.assert_not_called()
    assert capsys.readouterr().err == ""
