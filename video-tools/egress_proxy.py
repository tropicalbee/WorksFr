"""CONNECT-only egress proxy for the video download sandbox (stdlib only).

The downloader container has no route to the outside world. Its only way out is
this proxy, which tunnels HTTPS (CONNECT, port 443) to a short list of YouTube
hosts. The proxy resolves the host itself, refuses any address that is not
globally routable and connects to the vetted IP, so neither the LAN, the Docker
host nor a DNS rebinding trick can be reached through it.

Logs carry only the decision, host and port. Nothing from the tunnel is logged.
"""

import asyncio
import contextlib
import ipaddress
import logging
import os
import re
import socket
from collections.abc import Awaitable, Callable

logger = logging.getLogger("egress_proxy")

# Why each entry is needed by yt-dlp's YouTube extractor:
#   youtube.com                 watch pages, player JS and the InnerTube API
#                               (www., m., consent. and similar subdomains).
#   googlevideo.com             the media streams (rr*.googlevideo.com).
#   youtubei.googleapis.com     the InnerTube host some player clients use.
# Thumbnails, avatars and embeds (ytimg.com, ggpht.com, youtube-nocookie.com)
# are not fetched by a plain video download, so they stay blocked.
DEFAULT_SUFFIXES = ("youtube.com", "googlevideo.com", "youtubei.googleapis.com")
ALLOWED_PORT = 443
LISTEN_HOST = "0.0.0.0"
LISTEN_PORT = 3128
MAX_TUNNELS = 16
MAX_HEAD_BYTES = 8192
HANDSHAKE_TIMEOUT = 10.0
RESOLVE_TIMEOUT = 10.0
CONNECT_TIMEOUT = 10.0
IDLE_TIMEOUT = 60.0
CHUNK_BYTES = 65536

_LABEL = r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?"
_TARGET = re.compile(rf"({_LABEL}(?:\.{_LABEL})+):([0-9]{{1,5}})")
_EXTRA_BLOCKED = tuple(
    ipaddress.ip_network(net)
    for net in ("64:ff9b::/96", "64:ff9b:1::/48", "2002::/16", "2001::/32", "100.64.0.0/10")
)

Resolver = Callable[[str, int], Awaitable[list[str]]]
Opener = Callable[[str, int], Awaitable[tuple[asyncio.StreamReader, asyncio.StreamWriter]]]

_FORBIDDEN = b"HTTP/1.1 403 Forbidden\r\nContent-Length: 0\r\nConnection: close\r\n\r\n"
_BAD_GATEWAY = b"HTTP/1.1 502 Bad Gateway\r\nContent-Length: 0\r\nConnection: close\r\n\r\n"
_BUSY = b"HTTP/1.1 503 Service Unavailable\r\nContent-Length: 0\r\nConnection: close\r\n\r\n"
_ESTABLISHED = b"HTTP/1.1 200 Connection established\r\n\r\n"


def parse_suffixes(raw: str | None) -> tuple[str, ...]:
    """The allowed host list from a comma separated string. Unset gives the YouTube list.

    A set value is used as given: entries that are not plain host names are dropped, so a
    bad value allows less, never more.
    """
    if raw is None:
        return DEFAULT_SUFFIXES
    names = (name.strip().lower() for name in raw.split(","))
    return tuple(name for name in names if re.fullmatch(rf"{_LABEL}(?:\.{_LABEL})+", name))


ALLOWED_SUFFIXES = parse_suffixes(os.environ.get("EGRESS_ALLOWED_SUFFIXES"))


def host_allowed(host: str) -> bool:
    return any(host == suffix or host.endswith("." + suffix) for suffix in ALLOWED_SUFFIXES)


def is_public_ip(address: str) -> bool:
    """True only for a globally routable, non-mapped, non-transition address."""
    try:
        ip = ipaddress.ip_address(address.split("%", 1)[0])
    except ValueError:
        return False
    if isinstance(ip, ipaddress.IPv6Address) and ip.ipv4_mapped is not None:
        return False
    if ip.is_multicast or ip.is_unspecified or ip.is_loopback or ip.is_link_local:
        return False
    if ip.is_private or ip.is_reserved or not ip.is_global:
        return False
    return not any(ip in net for net in _EXTRA_BLOCKED if net.version == ip.version)


def parse_connect(head: bytes) -> tuple[str, int] | None:
    """Return (host, port) for a well-formed CONNECT request head, else None."""
    try:
        text = head.decode("ascii")
    except UnicodeDecodeError:
        return None
    if not text.endswith("\r\n\r\n"):
        return None
    lines = text[:-4].split("\r\n")
    parts = lines[0].split(" ")
    if len(parts) != 3 or parts[0] != "CONNECT" or parts[2] not in ("HTTP/1.1", "HTTP/1.0"):
        return None
    for line in lines[1:]:
        name, sep, _ = line.partition(":")
        if not sep or not name or name != name.strip() or not name.isprintable():
            return None
        if any(ord(char) < 32 and char != "\t" for char in line):
            return None
    match = _TARGET.fullmatch(parts[1].lower())
    if match is None or len(match.group(1)) > 253:
        return None
    return match.group(1), int(match.group(2))


async def resolve(host: str, port: int) -> list[str]:
    infos = await asyncio.get_running_loop().getaddrinfo(host, port, type=socket.SOCK_STREAM)
    return list(dict.fromkeys(str(info[4][0]) for info in infos))


async def open_tcp(ip: str, port: int) -> tuple[asyncio.StreamReader, asyncio.StreamWriter]:
    return await asyncio.open_connection(ip, port)


async def _pump(
    source: asyncio.StreamReader, sink: asyncio.StreamWriter, idle_timeout: float
) -> None:
    try:
        while True:
            data = await asyncio.wait_for(source.read(CHUNK_BYTES), idle_timeout)
            if not data:
                return
            sink.write(data)
            await sink.drain()
    except (OSError, TimeoutError):
        return


async def _close(writer: asyncio.StreamWriter) -> None:
    with contextlib.suppress(Exception):
        writer.close()
        await asyncio.wait_for(writer.wait_closed(), 2)


class EgressProxy:
    def __init__(
        self,
        *,
        resolver: Resolver = resolve,
        opener: Opener = open_tcp,
        max_tunnels: int = MAX_TUNNELS,
        handshake_timeout: float = HANDSHAKE_TIMEOUT,
        idle_timeout: float = IDLE_TIMEOUT,
    ) -> None:
        self._resolver = resolver
        self._opener = opener
        self._max_tunnels = max_tunnels
        self._handshake_timeout = handshake_timeout
        self._idle_timeout = idle_timeout
        self._active = 0

    async def handle(self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        if self._active >= self._max_tunnels:
            logger.info("deny busy")
            await self._reply(writer, _BUSY)
            await _close(writer)
            return
        self._active += 1
        try:
            await self._serve(reader, writer)
        except Exception:
            logger.info("deny error")
        finally:
            self._active -= 1
            await _close(writer)

    @staticmethod
    async def _reply(writer: asyncio.StreamWriter, data: bytes) -> None:
        with contextlib.suppress(Exception):
            writer.write(data)
            await asyncio.wait_for(writer.drain(), 2)

    async def _serve(self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        try:
            head = await asyncio.wait_for(reader.readuntil(b"\r\n\r\n"), self._handshake_timeout)
        except (TimeoutError, asyncio.IncompleteReadError, ConnectionError):
            logger.info("deny incomplete")
            return
        except (asyncio.LimitOverrunError, ValueError):
            logger.info("deny oversized")
            await self._reply(writer, _FORBIDDEN)
            return
        target = parse_connect(head)
        if target is None:
            logger.info("deny malformed")
            await self._reply(writer, _FORBIDDEN)
            return
        host, port = target
        if port != ALLOWED_PORT or not host_allowed(host):
            logger.info("deny %s:%s", host, port)
            await self._reply(writer, _FORBIDDEN)
            return
        upstream, refused = await self._connect(host)
        if upstream is None:
            logger.info("deny %s:%s", host, port)
            await self._reply(writer, _FORBIDDEN if refused else _BAD_GATEWAY)
            return
        logger.info("allow %s:%s", host, port)
        up_reader, up_writer = upstream
        try:
            writer.write(_ESTABLISHED)
            await writer.drain()
            tasks = [
                asyncio.ensure_future(_pump(reader, up_writer, self._idle_timeout)),
                asyncio.ensure_future(_pump(up_reader, writer, self._idle_timeout)),
            ]
            _, pending = await asyncio.wait(tasks, return_when=asyncio.FIRST_COMPLETED)
            for task in pending:
                task.cancel()
            await asyncio.gather(*tasks, return_exceptions=True)
        finally:
            await _close(up_writer)

    async def _connect(
        self, host: str
    ) -> tuple[tuple[asyncio.StreamReader, asyncio.StreamWriter] | None, bool]:
        """Resolve, vet every address, then connect to a vetted IP (never the name).

        Returns the connection (or None) and whether an address was refused as non-public.
        """
        try:
            addresses = await asyncio.wait_for(self._resolver(host, ALLOWED_PORT), RESOLVE_TIMEOUT)
        except (OSError, TimeoutError):
            return None, False
        if not addresses or not all(is_public_ip(address) for address in addresses):
            return None, True
        ordered = sorted(addresses, key=lambda address: ":" in address)
        for address in ordered:
            try:
                connection = await asyncio.wait_for(
                    self._opener(address, ALLOWED_PORT), CONNECT_TIMEOUT
                )
                return connection, False
            except (OSError, TimeoutError):
                continue
        return None, False


async def serve(host: str = LISTEN_HOST, port: int = LISTEN_PORT) -> None:
    proxy = EgressProxy()
    server = await asyncio.start_server(proxy.handle, host, port, limit=MAX_HEAD_BYTES)
    print("ready", flush=True)
    async with server:
        await server.serve_forever()


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    asyncio.run(serve())


if __name__ == "__main__":
    main()
