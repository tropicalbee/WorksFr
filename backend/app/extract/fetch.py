"""Bounded downloads with public-address checks on each redirect hop."""

import ipaddress
import socket
from urllib.parse import urljoin, urlsplit

import httpx

from app.extract.errors import ExtractionError
from app.extract.safe_network import is_public_address

MAX_DOWNLOAD_BYTES = 20 * 1024 * 1024
_TOO_MANY_REDIRECTS = (
    "The site sent too many redirects. Open the final page in your browser and use the bookmarklet."
)


def resolve_host(host: str) -> list[str]:
    return sorted({item[4][0] for item in socket.getaddrinfo(host, None, type=socket.SOCK_STREAM)})


def _checked_addresses(url: str) -> set[ipaddress.IPv4Address | ipaddress.IPv6Address]:
    try:
        parsed = urlsplit(url)
        if parsed.scheme not in ("http", "https") or not parsed.hostname:
            raise ExtractionError(
                "This isn't a valid tutorial URL. Enter a complete HTTP or HTTPS link."
            )
        if parsed.username is not None or parsed.password is not None:
            raise ExtractionError(
                "The link contains login credentials. Use a public link without credentials."
            )
        _ = parsed.port
        addresses = {ipaddress.ip_address(address) for address in resolve_host(parsed.hostname)}
        if not addresses:
            raise ExtractionError(
                "The site has no public address. Use a public link or Paste code."
            )
        for ip in addresses:
            if not is_public_address(ip):
                raise ExtractionError(
                    "The link points to a non-public address. Use a public link or Paste code."
                )
        return addresses
    except (OSError, ValueError) as exc:
        raise ExtractionError(
            "The site address couldn't be verified. Check the link or use Paste code."
        ) from exc


def check_url(url: str) -> None:
    _checked_addresses(url)


def _check_peer(
    response: httpx.Response, addresses: set[ipaddress.IPv4Address | ipaddress.IPv6Address]
) -> None:
    stream = response.extensions.get("network_stream")
    if stream is None and response.is_stream_consumed:
        # An in-process transport can return already-buffered content without an open socket.
        return
    try:
        peer = stream.get_extra_info("server_addr") if stream is not None else None
        if peer and ipaddress.ip_address(peer[0]) in addresses:
            return
    except (AttributeError, OSError, TypeError, ValueError):
        pass
    raise ExtractionError(
        "The connection's peer address didn't match the site. Use the bookmarklet or Paste code."
    )


def fetch_url(
    client: httpx.Client,
    url: str,
    *,
    max_bytes: int = MAX_DOWNLOAD_BYTES,
) -> tuple[int, bytes]:
    response = fetch_response(client, url, max_bytes=max_bytes)
    return response.status_code, response.content


def fetch_response(
    client: httpx.Client,
    url: str,
    *,
    max_bytes: int,
    headers: dict[str, str] | None = None,
    timeout: float | None = None,
    head: bool = False,
) -> httpx.Response:
    """Read a bounded response after validating the URL and connected peer at each hop."""
    for hop in range(6):
        addresses = _checked_addresses(url)
        try:
            with client.stream(
                "HEAD" if head else "GET",
                url,
                follow_redirects=False,
                headers=headers,
                timeout=timeout if timeout is not None else httpx.USE_CLIENT_DEFAULT,
            ) as response:
                _check_peer(response, addresses)
                if response.status_code in (301, 302, 303, 307, 308):
                    location = response.headers.get("location")
                    if not location:
                        raise ExtractionError(
                            "The site sent a redirect without a destination. "
                            "Open the final page in your browser and use the bookmarklet."
                        )
                    if hop == 5:
                        raise ExtractionError(_TOO_MANY_REDIRECTS)
                    url = urljoin(url, location)
                    continue
                if head:
                    return httpx.Response(response.status_code, headers=response.headers)
                data = bytearray()
                for chunk in response.iter_bytes():
                    if len(data) + len(chunk) > max_bytes:
                        raise ExtractionError(
                            f"The download is larger than {max_bytes} bytes. "
                            "Use Paste code for a smaller excerpt."
                        )
                    data.extend(chunk)
                response_headers = response.headers.copy()
                # iter_bytes has already decoded the body.
                for header in ("content-encoding", "content-length", "transfer-encoding"):
                    response_headers.pop(header, None)
                return httpx.Response(
                    response.status_code,
                    headers=response_headers,
                    content=bytes(data),
                    request=response.request,
                    default_encoding=response.default_encoding,
                )
        except httpx.TimeoutException as exc:
            raise ExtractionError(
                "The site took too long to respond. Try again or use the bookmarklet or Paste code."
            ) from exc
        except httpx.HTTPError as exc:
            raise ExtractionError(
                "WorksFr couldn't reach the site. "
                "Check the link or use the bookmarklet or Paste code."
            ) from exc
    raise ExtractionError(_TOO_MANY_REDIRECTS)
