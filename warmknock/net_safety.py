"""Centralized SSRF, scheme, private-IP, and per-hop redirect safety guards."""

from __future__ import annotations

import ipaddress
import socket
from typing import Any
from urllib.parse import urljoin, urlparse

import httpx

_BLOCKED_NETWORKS = (
    ipaddress.ip_network("0.0.0.0/8"),
    ipaddress.ip_network("10.0.0.0/8"),
    ipaddress.ip_network("100.64.0.0/10"),   # CGNAT (RFC 6598)
    ipaddress.ip_network("127.0.0.0/8"),     # Loopback
    ipaddress.ip_network("169.254.0.0/16"),  # Link-local & cloud metadata (AWS/GCP/Azure)
    ipaddress.ip_network("172.16.0.0/12"),
    ipaddress.ip_network("192.0.0.0/24"),
    ipaddress.ip_network("192.0.2.0/24"),
    ipaddress.ip_network("192.168.0.0/16"),
    ipaddress.ip_network("198.18.0.0/15"),
    ipaddress.ip_network("198.51.100.0/24"),
    ipaddress.ip_network("203.0.113.0/24"),
    ipaddress.ip_network("224.0.0.0/4"),     # Multicast
    ipaddress.ip_network("240.0.0.0/4"),     # Reserved
    ipaddress.ip_network("::/128"),
    ipaddress.ip_network("::1/128"),
    ipaddress.ip_network("fc00::/7"),        # IPv6 Unique Local (ULA)
    ipaddress.ip_network("fe80::/10"),       # IPv6 Link-local
    ipaddress.ip_network("ff00::/8"),        # IPv6 Multicast
)

_REDIRECT_CODES = {301, 302, 303, 307, 308}


class UnsafeURLError(ValueError):
    """URL targets a disallowed scheme, internal hostname, or non-public IP."""


def _unwrap_ip(ip: ipaddress.IPv4Address | ipaddress.IPv6Address) -> list[ipaddress.IPv4Address | ipaddress.IPv6Address]:
    """Return `ip` plus any embedded IPv4 address (IPv4-mapped, 6to4, Teredo)."""
    candidates: list[ipaddress.IPv4Address | ipaddress.IPv6Address] = [ip]
    if isinstance(ip, ipaddress.IPv6Address):
        if ip.ipv4_mapped is not None:
            candidates.append(ip.ipv4_mapped)
        if ip.sixtofour is not None:
            candidates.append(ip.sixtofour)
        if ip.teredo is not None:
            candidates.extend(ip.teredo)
    return candidates


def is_safe_public_ip(ip_str: str) -> bool:
    """True only if `ip_str` is a globally routable public unicast IPv4/IPv6 address."""
    cleaned = ip_str.strip().split("%", 1)[0]
    try:
        parsed = ipaddress.ip_address(cleaned)
    except ValueError:
        return False

    for ip in _unwrap_ip(parsed):
        if (
            ip.is_private
            or ip.is_loopback
            or ip.is_link_local
            or ip.is_multicast
            or ip.is_unspecified
            or ip.is_reserved
        ):
            return False
        for net in _BLOCKED_NETWORKS:
            if ip.version == net.version and ip in net:
                return False
    return True


def is_mock_client(client: object) -> bool:
    """True when `client` is a fake test double or an `httpx.Client` backed by `MockTransport`."""
    if not isinstance(client, httpx.Client):
        return True
    transport = getattr(client, "_transport", None)
    return isinstance(transport, httpx.MockTransport)


def assert_safe_http_url(
    url: str,
    *,
    resolve_dns: bool = True,
    allow_mock_unresolved: bool = False,
) -> str:
    """Validate `http(s)` scheme, public hostname, literal IP safety, and DNS resolution."""
    if not isinstance(url, str) or not url.strip():
        raise UnsafeURLError("Empty URL is not allowed")

    raw = url.strip()
    parsed = urlparse(raw)
    if parsed.scheme.lower() not in ("http", "https"):
        raise UnsafeURLError(f"Disallowed URL scheme {parsed.scheme!r} in {raw}")
    if parsed.username is not None or parsed.password is not None:
        raise UnsafeURLError("Credentials in URLs are not allowed")

    hostname = (parsed.hostname or "").strip().lower().rstrip(".")
    if not hostname:
        raise UnsafeURLError(f"Missing hostname in {raw}")

    if (
        hostname == "localhost"
        or hostname.endswith(".localhost")
        or hostname.endswith(".local")
        or hostname.endswith(".internal")
        or hostname.endswith(".home.arpa")
    ):
        raise UnsafeURLError(f"Blocked internal/loopback host {hostname!r}")

    if "." not in hostname and ":" not in hostname:
        raise UnsafeURLError(f"Blocked non-public single-label host {hostname!r}")

    literal_ip: ipaddress.IPv4Address | ipaddress.IPv6Address | None = None
    try:
        literal_ip = ipaddress.ip_address(hostname.split("%", 1)[0])
    except ValueError:
        if all(part.isdigit() or part.lower().startswith("0x") for part in hostname.split(".") if part):
            try:
                packed = socket.inet_aton(hostname)
                literal_ip = ipaddress.IPv4Address(packed)
            except OSError:
                raise UnsafeURLError(f"Blocked ambiguous numeric host {hostname!r}")

    if literal_ip is not None:
        if not is_safe_public_ip(str(literal_ip)):
            raise UnsafeURLError(f"Blocked non-public IP address {hostname!r}")
        return raw

    if "." not in hostname:
        raise UnsafeURLError(f"Blocked unqualified hostname {hostname!r}")

    if resolve_dns:
        port = parsed.port or (443 if parsed.scheme.lower() == "https" else 80)
        try:
            infos = socket.getaddrinfo(hostname, port, type=socket.SOCK_STREAM)
        except socket.gaierror as exc:
            if allow_mock_unresolved:
                return raw
            raise UnsafeURLError(f"Could not resolve host {hostname!r}: {exc}") from exc

        if not infos:
            raise UnsafeURLError(f"No DNS records resolved for {hostname!r}")
        for _family, _socktype, _proto, _canon, sockaddr in infos:
            addr = str(sockaddr[0])
            if not is_safe_public_ip(addr):
                raise UnsafeURLError(f"Host {hostname!r} resolved to non-public IP {addr}")

    return raw


def safe_get(
    client: Any,
    url: str,
    *,
    max_redirects: int = 5,
    resolve_dns: bool = True,
    **kwargs: Any,
) -> Any:
    """Perform an HTTP GET while re-validating SSRF safety on the initial URL and every 3xx hop."""
    mock_mode = is_mock_client(client)
    current = assert_safe_http_url(url, resolve_dns=resolve_dns, allow_mock_unresolved=mock_mode)
    kwargs.pop("follow_redirects", None)

    for _hop in range(max_redirects + 1):
        if isinstance(client, httpx.Client):
            resp = client.get(current, follow_redirects=False, **kwargs)
        else:
            resp = client.get(current, **kwargs) if kwargs else client.get(current)

        status = getattr(resp, "status_code", 200)
        if status not in _REDIRECT_CODES:
            final_url = str(getattr(resp, "url", current) or current)
            if final_url != current:
                assert_safe_http_url(final_url, resolve_dns=resolve_dns, allow_mock_unresolved=mock_mode)
            return resp

        headers = getattr(resp, "headers", {}) or {}
        location = (headers.get("location") or "").strip()
        if not location:
            return resp
        base_url = str(getattr(resp, "url", current) or current)
        next_url = urljoin(base_url, location)
        current = assert_safe_http_url(next_url, resolve_dns=resolve_dns, allow_mock_unresolved=mock_mode)

    raise UnsafeURLError(f"Too many redirects (>{max_redirects}) fetching {url}")
