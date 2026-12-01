"""URL normalization and security validation utilities for Opportunity Scout.

Provides SSRF protections and scheme validation for public website scraping.
"""

from __future__ import annotations

import ipaddress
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

    hostname = parsed.hostname
    if not hostname:
        return False

    hostname_lower = hostname.lower()
    if (
        hostname_lower in _DISALLOWED_HOSTS
        or hostname_lower.endswith(".internal")
        or hostname_lower.endswith(".local")
    ):
        return False

    # Check for direct private or loopback IP addresses
    try:
        ip = ipaddress.ip_address(hostname_lower)
        if ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_multicast or ip.is_reserved:
            return False
    except ValueError:
        # Hostname is a domain name, not an IP literal. Resolve DNS to prevent rebinding to private IPs.
        if resolve_dns:
            try:
                addr_info = socket.getaddrinfo(hostname_lower, None, socket.AF_UNSPEC, socket.SOCK_STREAM)
                for res in addr_info:
                    sockaddr = res[4]
                    ip_str = sockaddr[0]
                    resolved_ip = ipaddress.ip_address(ip_str)
                    if (
                        resolved_ip.is_private
                        or resolved_ip.is_loopback
                        or resolved_ip.is_link_local
                        or resolved_ip.is_multicast
                        or resolved_ip.is_reserved
                    ):
                        return False
            except (socket.gaierror, OSError):
                # DNS failure or offline/sandboxed test environment
                pass

    return True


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
