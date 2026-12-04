"""URL normalization and security validation utilities for Opportunity Scout.

Provides SSRF protections and scheme validation for public website scraping.
"""

from __future__ import annotations

import ipaddress
import re
import socket
import urllib.parse
from typing import Set

_ALLOWED_SCHEMES: Set[str] = {"http", "https"}
_DISALLOWED_HOSTS: Set[str] = {
    "localhost",
    "127.0.0.1",
    "::1",
    "0.0.0.0",
    "metadata.google.internal",
    "instance-data",
}


def is_public_address(address: str) -> bool:
    """Globally routable unicast only; is_global alone includes multicast."""
    try:
        ip = ipaddress.ip_address(address)
        return ip.is_global and not (ip.is_multicast or ip.is_reserved or ip.is_unspecified)
    except ValueError:
        return False


def resolve_public_addresses(hostname: str, port: int) -> tuple[tuple[int, int, int, str, tuple], ...]:
    """Resolve a host once and return only globally routable socket addresses.

    Transports should connect to one of these numeric addresses while preserving
    the original hostname for HTTP Host and TLS certificate/SNI validation.
    Reject mixed public/private DNS answers rather than selecting only the safe
    answer, since a subsequent resolver choice could otherwise reach the unsafe
    address.
    """
    host = (hostname or "").strip().lower().rstrip(".")
    if not host or host in _DISALLOWED_HOSTS or host.endswith((".internal", ".local")):
        raise ValueError("Unsafe destination host")
    try:
        literal = ipaddress.ip_address(host)
    except ValueError:
        literal = None
    if literal is not None:
        if not is_public_address(str(literal)):
            raise ValueError("Destination IP is not globally routable")
        family = socket.AF_INET6 if literal.version == 6 else socket.AF_INET
        sockaddr = (str(literal), port, 0, 0) if family == socket.AF_INET6 else (str(literal), port)
        return ((family, socket.SOCK_STREAM, socket.IPPROTO_TCP, "", sockaddr),)

    records = socket.getaddrinfo(host, port, socket.AF_UNSPEC, socket.SOCK_STREAM)
    if not records:
        raise socket.gaierror(f"No addresses resolved for {host}")
    for record in records:
        address = ipaddress.ip_address(record[4][0])
        if not is_public_address(str(address)):
            raise ValueError("DNS returned a non-public destination")
    # Preserve resolver order while removing duplicate address/family tuples.
    unique = {}
    for record in records:
        unique[(record[0], record[4][0])] = record
    return tuple(unique.values())


def is_safe_url(url: str, resolve_dns: bool = True) -> bool:
    """Validate that a URL uses http/https, does not target internal networks, and does not resolve to private IPs."""
    if not url or not isinstance(url, str):
        return False

    try:
        parsed = urllib.parse.urlparse(url.strip())
    except Exception:
        return False

    if parsed.scheme.lower() not in _ALLOWED_SCHEMES:
        return False

    if parsed.username is not None or parsed.password is not None:
        return False

    hostname = parsed.hostname
    if not hostname:
        return False

    hostname_lower = hostname.lower().rstrip(".")
    # Reject legacy inet_aton forms before a connector can treat them as an IP
    # literal and bypass hostname resolution (e.g. 127.1 or 0x7f000001).
    parts = hostname_lower.split(".")
    if all(part.isdigit() or re.fullmatch(r"0x[0-9a-f]+", part) for part in parts):
        try:
            ipaddress.ip_address(hostname_lower)
        except ValueError:
            return False
    if (
        hostname_lower in _DISALLOWED_HOSTS
        or hostname_lower.endswith(".internal")
        or hostname_lower.endswith(".local")
    ):
        return False

    try:
        port = parsed.port or (443 if parsed.scheme.lower() == "https" else 80)
        if not 1 <= port <= 65535:
            return False
        if resolve_dns:
            resolve_public_addresses(hostname_lower, port)
        else:
            try:
                literal = ipaddress.ip_address(hostname_lower)
                if not is_public_address(str(literal)):
                    return False
            except ValueError:
                pass
    except (socket.gaierror, OSError, ValueError):
        # An unresolved or non-public destination cannot be authorized.
        return False

    return True


def is_safe_url_reference(url: str) -> bool:
    """Check metadata syntax/public literals, never authorize a connection.

    Actual fetches require public-only resolution at the pinned transport.
    """
    return is_safe_url(url, resolve_dns=False)


def normalize_url(url: str, strip_tracking: bool = True) -> str:
    """Normalize URL by stripping fragments and optional marketing tracking parameters."""
    if not url:
        return ""

    try:
        parsed = urllib.parse.urlparse(url.strip())
    except Exception:
        return url

    # Remove tracking query parameters if requested
    query_params = urllib.parse.parse_qsl(parsed.query, keep_blank_values=True)
    if strip_tracking:
        tracking_prefixes = ("utm_", "fbclid", "gclid", "msclkid", "ref_")
        query_params = [
            (k, v) for k, v in query_params if not any(k.lower().startswith(p) for p in tracking_prefixes)
        ]

    new_query = urllib.parse.urlencode(query_params)
    normalized = urllib.parse.urlunparse(
        (
            parsed.scheme.lower(),
            parsed.netloc.lower(),
            parsed.path.rstrip("/") if parsed.path != "/" else "/",
            parsed.params,
            new_query,
            "",  # Strip fragment
        )
    )
    return normalized
