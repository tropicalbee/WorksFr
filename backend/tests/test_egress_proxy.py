import asyncio
import importlib.util
from collections.abc import Awaitable, Callable
from pathlib import Path
from typing import Any

import pytest

PROXY_FILE = Path(__file__).resolve().parents[2] / "video-tools" / "egress_proxy.py"
spec = importlib.util.spec_from_file_location("egress_proxy", PROXY_FILE)
assert spec is not None and spec.loader is not None
proxy_module: Any = importlib.util.module_from_spec(spec)
spec.loader.exec_module(proxy_module)

PUBLIC = "142.250.80.46"


@pytest.mark.parametrize(
    "host",
    [
        "youtube.com",
        "www.youtube.com",
        "m.youtube.com",
        "rr3---sn-abc.googlevideo.com",
        "googlevideo.com",
        "youtubei.googleapis.com",
    ],
)
def test_allowed_hosts(host: str) -> None:
    assert proxy_module.host_allowed(host)


@pytest.mark.parametrize(
    "host",
    [
        "evilyoutube.com",
        "youtube.com.evil.test",
        "notgooglevideo.com",
        "googleapis.com",
        "www.googleapis.com",
        "evil.googleapis.com",
        "ytimg.com",
        "localhost",
        "host.docker.internal",
        "192.168.1.5",
        "youtube.com.",
        "",
    ],
)
def test_denied_hosts(host: str) -> None:
    assert not proxy_module.host_allowed(host)


@pytest.mark.parametrize(
    "address",
    [
        "10.0.0.1",
        "172.16.5.4",
        "192.168.1.10",
        "127.0.0.1",
        "169.254.169.254",
        "0.0.0.0",
        "224.0.0.1",
        "240.0.0.1",
        "100.64.0.1",
        "::1",
        "::",
        "fe80::1",
        "fe80::1%eth0",
        "fc00::1",
        "ff02::1",
        "::ffff:10.0.0.1",
        "::ffff:8.8.8.8",
        "64:ff9b::a00:1",
        "2002:c0a8:101::1",
        "not-an-ip",
    ],
)
def test_non_public_addresses_refused(address: str) -> None:
    assert not proxy_module.is_public_ip(address)


@pytest.mark.parametrize("address", [PUBLIC, "8.8.8.8", "2607:f8b0:4004:c07::65"])
def test_public_addresses_accepted(address: str) -> None:
    assert proxy_module.is_public_ip(address)


def connect(target: str) -> bytes:
    return f"CONNECT {target} HTTP/1.1\r\nHost: {target}\r\n\r\n".encode()


def test_parse_connect_accepts_and_lowercases() -> None:
    assert proxy_module.parse_connect(connect("WWW.YouTube.com:443")) == ("www.youtube.com", 443)


@pytest.mark.parametrize(
    "head",
    [
        b"GET http://www.youtube.com/ HTTP/1.1\r\nHost: www.youtube.com\r\n\r\n",
        b"GET / HTTP/1.1\r\nHost: www.youtube.com\r\n\r\n",
        b"CONNECT www.youtube.com HTTP/1.1\r\n\r\n",
        b"CONNECT www.youtube.com:443 HTTP/2\r\n\r\n",
        b"CONNECT www.youtube.com:443\r\n\r\n",
        b"CONNECT https://www.youtube.com:443 HTTP/1.1\r\n\r\n",
        b"CONNECT www.youtube.com:443/x HTTP/1.1\r\n\r\n",
        b"CONNECT [::1]:443 HTTP/1.1\r\n\r\n",
        b"CONNECT a b:443 HTTP/1.1\r\n\r\n",
        b"CONNECT www.youtube.com:443 HTTP/1.1\r\nbroken header\r\n\r\n",
        b"CONNECT www.youtube.com:443 HTTP/1.1\r\n\xff: x\r\n\r\n",
        b"CONNECT www.youtube.com:443 HTTP/1.1\r\n\r\n\r\n",
        b"CONNECT www.youtube.com:443 HTTP/1.1",
        b"",
    ],
)
def test_parse_connect_rejects_malformed(head: bytes) -> None:
    assert proxy_module.parse_connect(head) is None


class Harness:
    """A proxy on a local port, a fake resolver and an echo server as the 'upstream'."""

    def __init__(
        self,
        addresses: list[str] | None = None,
        *,
        max_tunnels: int = 16,
        handshake_timeout: float = 5.0,
        idle_timeout: float = 5.0,
    ) -> None:
        self.addresses = [PUBLIC] if addresses is None else addresses
        self.resolved: list[tuple[str, int]] = []
        self.opened: list[tuple[str, int]] = []
        self.options = {
            "max_tunnels": max_tunnels,
            "handshake_timeout": handshake_timeout,
            "idle_timeout": idle_timeout,
        }

    async def resolver(self, host: str, port: int) -> list[str]:
        self.resolved.append((host, port))
        return self.addresses

    async def opener(self, ip: str, port: int) -> tuple[asyncio.StreamReader, asyncio.StreamWriter]:
        self.opened.append((ip, port))
        return await asyncio.open_connection("127.0.0.1", self.echo_port)

    async def __aenter__(self) -> "Harness":
        async def echo(reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
            try:
                while data := await reader.read(1024):
                    writer.write(data)
                    await writer.drain()
            finally:
                writer.close()

        self.echo = await asyncio.start_server(echo, "127.0.0.1", 0)
        self.echo_port = self.echo.sockets[0].getsockname()[1]
        proxy = proxy_module.EgressProxy(resolver=self.resolver, opener=self.opener, **self.options)
        self.server = await asyncio.start_server(
            proxy.handle, "127.0.0.1", 0, limit=proxy_module.MAX_HEAD_BYTES
        )
        self.port = self.server.sockets[0].getsockname()[1]
        return self

    async def __aexit__(self, *exc: object) -> None:
        for server in (self.server, self.echo):
            server.close()
            await server.wait_closed()

    async def request(self, raw: bytes) -> bytes:
        reader, writer = await asyncio.open_connection("127.0.0.1", self.port)
        writer.write(raw)
        await writer.drain()
        data = await asyncio.wait_for(reader.read(4096), 5)
        writer.close()
        return data


def run(test: Callable[[], Awaitable[None]]) -> None:
    asyncio.run(asyncio.wait_for(test(), 20))


def status(response: bytes) -> bytes:
    return response.split(b"\r\n", 1)[0]


def test_tunnel_to_allowed_host_connects_to_vetted_ip_and_relays() -> None:
    async def scenario() -> None:
        async with Harness() as harness:
            reader, writer = await asyncio.open_connection("127.0.0.1", harness.port)
            writer.write(connect("www.youtube.com:443"))
            await writer.drain()
            head = await asyncio.wait_for(reader.readuntil(b"\r\n\r\n"), 5)
            assert status(head) == b"HTTP/1.1 200 Connection established"
            writer.write(b"hello tunnel")
            await writer.drain()
            assert await asyncio.wait_for(reader.readexactly(12), 5) == b"hello tunnel"
            writer.close()
            # The proxy connected to the vetted address, not to the name.
            assert harness.resolved == [("www.youtube.com", 443)]
            assert harness.opened == [(PUBLIC, 443)]

    run(scenario)


@pytest.mark.parametrize(
    "target",
    [
        "evilyoutube.com:443",
        "www.youtube.com:80",
        "www.youtube.com:8443",
        "www.youtube.com:0",
        "www.youtube.com:99999",
        "host.docker.internal:443",
        "192.168.1.5:443",
        "googleapis.com:443",
    ],
)
def test_denied_targets_get_403_and_nothing_is_resolved(target: str) -> None:
    async def scenario() -> None:
        async with Harness() as harness:
            response = await harness.request(connect(target))
            assert status(response) == b"HTTP/1.1 403 Forbidden"
            assert harness.resolved == [] and harness.opened == []

    run(scenario)


@pytest.mark.parametrize(
    "raw",
    [
        b"GET http://www.youtube.com/ HTTP/1.1\r\nHost: www.youtube.com\r\n\r\n",
        b"GET / HTTP/1.1\r\nHost: www.youtube.com\r\n\r\n",
        b"POST http://www.youtube.com/ HTTP/1.1\r\n\r\n",
        b"garbage\r\n\r\n",
        b"CONNECT\r\n\r\n",
        b"\xff\xfe\r\n\r\n",
        b"CONNECT www.youtube.com:443 HTTP/1.1\r\nHost: x\r\n" + b"X-Pad: a\r\n" * 2000 + b"\r\n",
    ],
)
def test_malformed_plain_http_and_oversized_requests_get_403(raw: bytes) -> None:
    async def scenario() -> None:
        async with Harness() as harness:
            response = await harness.request(raw)
            assert status(response) == b"HTTP/1.1 403 Forbidden"
            assert harness.opened == []

    run(scenario)


@pytest.mark.parametrize(
    "addresses",
    [
        ["10.0.0.5"],
        ["127.0.0.1"],
        ["169.254.169.254"],
        ["::ffff:192.168.1.1"],
        ["::1"],
        [PUBLIC, "192.168.1.1"],
        [],
    ],
)
def test_host_resolving_to_a_non_public_address_is_refused(addresses: list[str]) -> None:
    async def scenario() -> None:
        async with Harness(addresses) as harness:
            response = await harness.request(connect("www.youtube.com:443"))
            assert status(response) == b"HTTP/1.1 403 Forbidden"
            assert harness.opened == []

    run(scenario)


def test_unreachable_upstream_gets_502() -> None:
    async def scenario() -> None:
        async with Harness() as harness:

            async def failing(ip: str, port: int) -> Any:
                raise ConnectionRefusedError

            harness.opener = failing  # type: ignore[method-assign]
            proxy = proxy_module.EgressProxy(resolver=harness.resolver, opener=failing)
            server = await asyncio.start_server(proxy.handle, "127.0.0.1", 0)
            port = server.sockets[0].getsockname()[1]
            reader, writer = await asyncio.open_connection("127.0.0.1", port)
            writer.write(connect("www.youtube.com:443"))
            await writer.drain()
            assert status(await asyncio.wait_for(reader.read(4096), 5)) == (
                b"HTTP/1.1 502 Bad Gateway"
            )
            writer.close()
            server.close()
            await server.wait_closed()

    run(scenario)


def test_idle_handshake_is_dropped() -> None:
    async def scenario() -> None:
        async with Harness(handshake_timeout=0.2) as harness:
            reader, writer = await asyncio.open_connection("127.0.0.1", harness.port)
            assert await asyncio.wait_for(reader.read(100), 5) == b""
            writer.close()

    run(scenario)


def test_idle_tunnel_is_closed() -> None:
    async def scenario() -> None:
        async with Harness(idle_timeout=0.2) as harness:
            reader, writer = await asyncio.open_connection("127.0.0.1", harness.port)
            writer.write(connect("www.youtube.com:443"))
            await writer.drain()
            await asyncio.wait_for(reader.readuntil(b"\r\n\r\n"), 5)
            assert await asyncio.wait_for(reader.read(100), 5) == b""
            writer.close()

    run(scenario)


def test_concurrent_tunnels_are_capped() -> None:
    async def scenario() -> None:
        async with Harness(max_tunnels=1) as harness:
            reader, writer = await asyncio.open_connection("127.0.0.1", harness.port)
            writer.write(connect("www.youtube.com:443"))
            await writer.drain()
            await asyncio.wait_for(reader.readuntil(b"\r\n\r\n"), 5)
            response = await harness.request(connect("www.youtube.com:443"))
            assert status(response) == b"HTTP/1.1 503 Service Unavailable"
            writer.close()

    run(scenario)


def test_logs_only_decision_host_and_port(caplog: pytest.LogCaptureFixture) -> None:
    async def scenario() -> None:
        async with Harness() as harness:
            await harness.request(connect("www.youtube.com:80"))
            await harness.request(b"GET /secret?token=abc HTTP/1.1\r\nCookie: s=1\r\n\r\n")

    with caplog.at_level("INFO", logger="egress_proxy"):
        run(scenario)
    messages = [record.getMessage() for record in caplog.records]
    assert "deny www.youtube.com:80" in messages
    assert "deny malformed" in messages
    assert not any("secret" in message or "Cookie" in message for message in messages)


def load_proxy() -> Any:
    fresh_spec = importlib.util.spec_from_file_location("egress_proxy_fresh", PROXY_FILE)
    assert fresh_spec is not None and fresh_spec.loader is not None
    module = importlib.util.module_from_spec(fresh_spec)
    fresh_spec.loader.exec_module(module)
    return module


def test_allowlist_defaults_to_the_youtube_list_when_the_variable_is_unset(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.delenv("EGRESS_ALLOWED_SUFFIXES", raising=False)
    module = load_proxy()
    assert module.ALLOWED_SUFFIXES == ("youtube.com", "googlevideo.com", "youtubei.googleapis.com")
    assert module.host_allowed("www.youtube.com")
    assert not module.host_allowed("pypi.org")


def test_allowlist_comes_from_the_variable_with_the_same_matching_rules(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv(
        "EGRESS_ALLOWED_SUFFIXES", "pypi.org, Files.PythonHosted.org ,registry.npmjs.org"
    )
    module = load_proxy()
    assert module.ALLOWED_SUFFIXES == ("pypi.org", "files.pythonhosted.org", "registry.npmjs.org")
    assert module.host_allowed("pypi.org")
    assert module.host_allowed("files.pythonhosted.org")
    assert module.host_allowed("a.pypi.org")
    assert not module.host_allowed("evilpypi.org")
    assert not module.host_allowed("pypi.org.evil.test")
    assert not module.host_allowed("www.youtube.com")


def test_bad_variable_entries_are_dropped_and_an_empty_value_allows_nothing(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("EGRESS_ALLOWED_SUFFIXES", "pypi.org,*.com,localhost,1.2.3.4,,a b.org")
    assert load_proxy().ALLOWED_SUFFIXES == ("pypi.org", "1.2.3.4")
    monkeypatch.setenv("EGRESS_ALLOWED_SUFFIXES", "")
    assert load_proxy().ALLOWED_SUFFIXES == ()
