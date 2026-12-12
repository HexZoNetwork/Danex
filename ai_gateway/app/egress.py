"""Egress guard for model-supplied browser URLs.

The browser can reach the panel and public web.  Without a guard it can also
reach cloud metadata (169.254.169.254), loopback services, and RFC1918 hosts.
``check_url`` allows the panel host plus any explicit allowlist, and otherwise
requires every resolved address to be public.
"""

from __future__ import annotations

import ipaddress
import socket
from typing import Iterable, Optional, Set
from urllib.parse import urlsplit

from . import config


class EgressError(Exception):
    pass


def _resolve(host: str, port: int) -> list[tuple]:
    return socket.getaddrinfo(host, port, type=socket.SOCK_STREAM)


def _is_blocked(ip: ipaddress.IPv4Address | ipaddress.IPv6Address) -> bool:
    return (
        ip.is_private
        or ip.is_loopback
        or ip.is_link_local
        or ip.is_multicast
        or ip.is_reserved
        or ip.is_unspecified
    )


def check_url(
    url: str,
    allowed_hosts: Optional[Iterable[str]] = None,
    allow_private: Optional[bool] = None,
) -> None:
    parts = urlsplit(url)
    if parts.scheme not in {"http", "https"}:
        raise EgressError("only http(s) URLs are allowed")
    host = parts.hostname
    if not host:
        raise EgressError("URL has no host")
    allowed = {item.strip().lower() for item in (allowed_hosts if allowed_hosts is not None else config.BROWSER_ALLOWED_HOSTS) if item}
    if host.lower() in allowed:
        return
    if allow_private is None:
        allow_private = config.BROWSER_ALLOW_PRIVATE
    if allow_private:
        return
    port = parts.port or (443 if parts.scheme == "https" else 80)
    try:
        infos = _resolve(host, port)
    except socket.gaierror as exc:
        raise EgressError(f"cannot resolve host {host!r}") from exc
    blocked: list[str] = []
    for info in infos:
        sockaddr = info[4]
        raw = str(sockaddr[0]).split("%", 1)[0]
        try:
            ip = ipaddress.ip_address(raw)
        except ValueError:
            continue
        if _is_blocked(ip):
            blocked.append(str(ip))
    if blocked:
        raise EgressError(
            f"blocked egress to private address {blocked[0]} for host {host!r}"
        )


def allowed_hosts() -> Set[str]:
    return set(config.BROWSER_ALLOWED_HOSTS)
