"""Pytest configuration and environment hook for Opportunity Scout."""

import sys
import ipaddress
import socket
import urllib.request
from pathlib import Path

import pytest

# Ensure local virtual environment site-packages are accessible if present
root_dir = Path(__file__).resolve().parent.parent
venv_site = root_dir / ".venv" / "Lib" / "site-packages"
if venv_site.exists() and str(venv_site) not in sys.path:
    sys.path.insert(0, str(venv_site))


class UnexpectedOfflineNetwork(BaseException):
    """Unswallowable sentinel so production retry handlers cannot hide egress."""


@pytest.fixture(autouse=True)
def forbid_unexpected_network(monkeypatch, request):
    """Offline tests fail loudly instead of silently contacting external services."""
    if request.node.get_closest_marker("live_acceptance"):
        return

    def denied(*args, **kwargs):
        raise UnexpectedOfflineNetwork("Unexpected network access in offline test")

    monkeypatch.setattr(urllib.request, "urlopen", denied)
    monkeypatch.setattr(socket, "create_connection", denied)
    def offline_getaddrinfo(host, port, family=0, type=0, proto=0, flags=0):
        """Resolve test domains synthetically so offline tests never emit DNS traffic."""
        hostname = str(host or "").strip().strip("[]").lower().rstrip(".")
        try:
            literal = ipaddress.ip_address(hostname)
        except ValueError:
            literal = None
        if literal is not None:
            sockaddr = (str(literal), port or 0, 0, 0) if literal.version == 6 else (str(literal), port or 0)
            return [(socket.AF_INET6 if literal.version == 6 else socket.AF_INET, socket.SOCK_STREAM,
                     socket.IPPROTO_TCP, "", sockaddr)]
        if hostname.endswith(".invalid"):
            raise socket.gaierror(f"Synthetic unresolved test host: {hostname}")
        if hostname in {"localhost", "localhost.localdomain"}:
            return [(socket.AF_INET, socket.SOCK_STREAM, socket.IPPROTO_TCP, "", ("127.0.0.1", port or 0))]
        if not hostname:
            raise socket.gaierror("Empty host is not permitted in offline tests")
        return [(socket.AF_INET, socket.SOCK_STREAM, socket.IPPROTO_TCP, "", ("93.184.216.34", port or 0))]

    monkeypatch.setattr(socket, "getaddrinfo", offline_getaddrinfo)
    original_connect = socket.socket.connect

    def guarded_connect(sock, address):
        host = address[0] if isinstance(address, tuple) else address
        try:
            ip = socket.getaddrinfo(host, None)[0][4][0]
            if ip not in ("127.0.0.1", "::1"):
                raise UnexpectedOfflineNetwork("Unexpected network access in offline test")
        except (socket.gaierror, OSError):
            raise UnexpectedOfflineNetwork("Unresolved network destination in offline test")
        return original_connect(sock, address)

    monkeypatch.setattr(socket.socket, "connect", guarded_connect)

    def guarded_connect_ex(sock, address):
        # asyncio/aiohttp commonly use connect_ex for non-blocking sockets,
        # so guarding connect() alone does not reliably stop their traffic.
        host = address[0] if isinstance(address, tuple) else address
        try:
            ip = socket.getaddrinfo(host, None)[0][4][0]
            if ip not in ("127.0.0.1", "::1"):
                raise UnexpectedOfflineNetwork("Unexpected network access in offline test")
        except (socket.gaierror, OSError):
            raise UnexpectedOfflineNetwork("Unresolved network destination in offline test")
        return original_connect_ex(sock, address)

    original_connect_ex = socket.socket.connect_ex
    monkeypatch.setattr(socket.socket, "connect_ex", guarded_connect_ex)

    original_sendto = socket.socket.sendto

    def guarded_sendto(sock, data, *args):
        address = args[-1] if args and isinstance(args[-1], tuple) else None
        host = address[0] if address else None
        try:
            ip = socket.getaddrinfo(host, None)[0][4][0]
        except (socket.gaierror, OSError):
            raise UnexpectedOfflineNetwork("Unresolved network destination in offline test")
        if ip not in ("127.0.0.1", "::1"):
            raise UnexpectedOfflineNetwork("Unexpected network access in offline test")
        return original_sendto(sock, data, *args)

    monkeypatch.setattr(socket.socket, "sendto", guarded_sendto)

    original_sendmsg = getattr(socket.socket, "sendmsg", None)
    if original_sendmsg is not None:
        def guarded_sendmsg(sock, buffers, *args):
            # sendmsg can address an unconnected datagram socket directly.
            address = args[-1] if args and isinstance(args[-1], tuple) else None
            if address is not None:
                host = address[0]
                try:
                    ip = socket.getaddrinfo(host, None)[0][4][0]
                except (socket.gaierror, OSError):
                    raise UnexpectedOfflineNetwork("Unresolved network destination in offline test")
                if ip not in ("127.0.0.1", "::1"):
                    raise UnexpectedOfflineNetwork("Unexpected network access in offline test")
            else:
                # Connected sendmsg must have passed the guarded connect/connect_ex path.
                peer = sock.getpeername()
                host = peer[0] if isinstance(peer, tuple) else peer
                try:
                    ip = socket.getaddrinfo(host, None)[0][4][0]
                except (socket.gaierror, OSError):
                    raise UnexpectedOfflineNetwork("Unresolved network destination in offline test")
                if ip not in ("127.0.0.1", "::1"):
                    raise UnexpectedOfflineNetwork("Unexpected network access in offline test")
            return original_sendmsg(sock, buffers, *args)

        monkeypatch.setattr(socket.socket, "sendmsg", guarded_sendmsg)

    # Chromium runs outside Python and would bypass socket monkeypatches.
    # Prevent a real browser process from starting in offline tests; clients
    # using an injected mock_fetcher still take their normal fake path.
    from app.research.browser.playwright_client import PlaywrightClient

    async def deny_browser_launch(*args, **kwargs):
        raise UnexpectedOfflineNetwork("Playwright process launch in offline test")

    if not request.node.get_closest_marker("mock_browser_process"):
        monkeypatch.setattr(PlaywrightClient, "_get_browser", deny_browser_launch)


@pytest.fixture(autouse=True)
def offline_owned_resolver(monkeypatch, request):
    if request.node.get_closest_marker("live_acceptance"):
        return
    from app.research.fetchers.async_transport import OwnedResolver
    async def synthetic(self, host, port, family):
        return [(int(r[0]), r[4][0]) for r in socket.getaddrinfo(host, port, family, socket.SOCK_STREAM)]
    monkeypatch.setattr(OwnedResolver, "_resolve_process", synthetic)
