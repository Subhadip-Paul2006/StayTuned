"""Verify the shared offline-test guard blocks non-loopback socket APIs."""

import socket

import pytest



def test_offline_guard_blocks_non_loopback_connect_ex():
    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    try:
        with pytest.raises(BaseException, match="Unexpected network access"):
            sock.connect_ex(("93.184.216.34", 443))
    finally:
        sock.close()


def test_offline_guard_blocks_non_loopback_udp_sendto():
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        with pytest.raises(BaseException, match="Unexpected network access"):
            sock.sendto(b"offline guard probe", ("93.184.216.34", 53))
    finally:
        sock.close()


def test_offline_guard_blocks_non_loopback_udp_sendmsg():
    if not hasattr(socket.socket, "sendmsg"):
        pytest.skip("socket.sendmsg is unavailable on this platform")
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        with pytest.raises(BaseException, match="Unexpected network access"):
            sock.sendmsg([b"offline guard probe"], [], 0, ("93.184.216.34", 53))
    finally:
        sock.close()


@pytest.mark.asyncio
async def test_offline_guard_blocks_chromium_process_launch():
    from app.research.browser.playwright_client import PlaywrightClient

    with pytest.raises(BaseException, match="Playwright process launch"):
        await PlaywrightClient()._get_browser()

