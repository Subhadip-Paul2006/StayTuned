"""Controlled tests for connection-time DNS validation and address pinning."""

from __future__ import annotations

import socket
import urllib.request

import pytest

from app.research.fetchers import _PinnedHTTPConnection, _PinnedHTTPSConnection, _PinnedHTTPSHandler
from app.research.browser.playwright_client import PlaywrightClient, _is_public_ip_url
from app.utils.urls import resolve_public_addresses


def test_dns_answer_must_be_entirely_public(monkeypatch):
    public = (socket.AF_INET, socket.SOCK_STREAM, socket.IPPROTO_TCP, "", ("93.184.216.34", 80))
    private = (socket.AF_INET, socket.SOCK_STREAM, socket.IPPROTO_TCP, "", ("127.0.0.1", 80))
    monkeypatch.setattr(socket, "getaddrinfo", lambda *args: [public, private])

    with pytest.raises(ValueError, match="non-public"):
        resolve_public_addresses("events.example", 80)


def test_playwright_route_policy_accepts_only_public_ip_http_urls():
    assert _is_public_ip_url("https://93.184.216.34/events") is True
    assert _is_public_ip_url("http://127.0.0.1/admin") is False
    assert _is_public_ip_url("https://events.example/event") is False
    assert _is_public_ip_url("file://93.184.216.34/etc/passwd") is False


def test_pinned_http_connection_connects_to_checked_numeric_address(monkeypatch):
    resolved = ((socket.AF_INET, socket.SOCK_STREAM, socket.IPPROTO_TCP, "", ("93.184.216.34", 80)),)
    monkeypatch.setattr("app.research.fetchers.resolve_public_addresses", lambda host, port: resolved)

    class FakeSocket:
        def __init__(self, *args):
            self.connected_to = None
            self.closed = False

        def settimeout(self, timeout):
            pass

        def connect(self, address):
            self.connected_to = address

        def close(self):
            self.closed = True

    created = []
    def fake_socket(*args):
        result = FakeSocket(*args)
        created.append(result)
        return result

    monkeypatch.setattr("app.research.fetchers.socket.socket", fake_socket)
    connection = _PinnedHTTPConnection("events.example", timeout=2)
    connection.connect()

    assert created[0].connected_to == ("93.184.216.34", 80)
    assert connection.host == "events.example"


def test_pinned_https_keeps_origin_host_for_certificate_validation(monkeypatch):
    resolved = ((socket.AF_INET, socket.SOCK_STREAM, socket.IPPROTO_TCP, "", ("93.184.216.34", 443)),)
    monkeypatch.setattr("app.research.fetchers.resolve_public_addresses", lambda host, port: resolved)

    class FakeSocket:
        def settimeout(self, timeout):
            pass

        def connect(self, address):
            self.connected_to = address

        def close(self):
            pass

    class FakeTLSContext:
        def wrap_socket(self, sock, server_hostname):
            self.server_hostname = server_hostname
            return sock

    tls = FakeTLSContext()
    monkeypatch.setattr("app.research.fetchers.socket.socket", lambda *args: FakeSocket())
    connection = _PinnedHTTPSConnection("events.example", timeout=2, context=tls)
    connection.connect()

    assert tls.server_hostname == "events.example"
    assert connection.sock.connected_to == ("93.184.216.34", 443)


def test_pinned_https_handler_uses_stdlib_tls_context_without_private_attribute(monkeypatch):
    handler = _PinnedHTTPSHandler()
    observed = {}

    def fake_do_open(connection_class, request, **kwargs):
        observed["connection_class"] = connection_class
        observed["request"] = request
        observed["kwargs"] = kwargs
        return "opened"

    monkeypatch.setattr(handler, "do_open", fake_do_open)
    result = handler.https_open(urllib.request.Request("https://events.example/"))

    assert result == "opened"
    assert observed["connection_class"] is _PinnedHTTPSConnection
    assert observed["kwargs"]["context"] is handler._context
    assert handler._context.check_hostname is True
    assert "check_hostname" not in observed["kwargs"]


@pytest.mark.asyncio
async def test_playwright_hostname_navigation_fails_closed_before_browser_start(monkeypatch):
    client = PlaywrightClient()
    monkeypatch.setattr("app.research.browser.playwright_client.is_safe_url", lambda _url: True)
    monkeypatch.setattr(client, "_get_browser", pytest.fail)

    result = await client.fetch_page("https://events.example/hackathon")

    assert result.is_success is False
    assert result.error_code == "PLAYWRIGHT_DNS_PINNING_UNAVAILABLE"


@pytest.mark.asyncio
async def test_fetcher_blocks_manual_only_catalog_host_before_transport(monkeypatch):
    from app.research.fetchers import PageFetcher

    fetcher = PageFetcher()
    monkeypatch.setattr(fetcher, "_fetch_with_fallback", pytest.fail)

    result = await fetcher.fetch("https://www.linkedin.com/jobs/")

    assert result.is_success is False
    assert result.error_code == "SOURCE_POLICY_REJECTED"


def test_http_redirect_cannot_enter_manual_only_catalog_host(monkeypatch):
    from app.research.fetchers import PageFetcher

    fetcher = PageFetcher()
    captured = {}

    class RedirectProbeOpener:
        def open(self, request, timeout):
            redirect_handler = next(
                handler for handler in captured["handlers"]
                if isinstance(handler, urllib.request.HTTPRedirectHandler)
            )
            redirect_handler.redirect_request(
                request, None, 302, "Found", {}, "https://linkedin.com/jobs/"
            )
            pytest.fail("restricted redirect was not rejected")

    def fake_build_opener(*handlers):
        captured["handlers"] = handlers
        return RedirectProbeOpener()

    monkeypatch.setattr(urllib.request, "build_opener", fake_build_opener)
    result = fetcher._fetch_http_lightweight("https://start.example/event", timeout=2)

    assert result.is_success is False
    assert result.status_code == 403
    assert result.error_code == "HTTP_403_FORBIDDEN"
