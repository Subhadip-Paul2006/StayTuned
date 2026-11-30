"""Unit tests for TelegramBotClient lifecycle and protocols (OS-002)."""

import pytest
from app.config.settings import Settings
from app.platforms.common.interfaces import PlatformBot
from app.platforms.telegram.client import TelegramBotClient


def test_telegram_client_protocol():
    client = TelegramBotClient()
    assert isinstance(client, PlatformBot)


@pytest.mark.asyncio
async def test_start_without_token_raises_or_warns():
    settings = Settings(telegram_bot_token=None)
    client = TelegramBotClient(settings)
    # When start is called without token and without aiogram, RuntimeError or ValueError is raised
    with pytest.raises((RuntimeError, ValueError)):
        await client.start()


@pytest.mark.asyncio
async def test_stop_when_not_polling():
    client = TelegramBotClient()
    # Calling stop when not polling should succeed gracefully
    await client.stop()
