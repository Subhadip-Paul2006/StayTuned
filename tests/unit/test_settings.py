"""Unit tests for app.config.settings (OS-001)."""

import os
import pytest
from app.config.settings import ConfigurationError, Settings, load_settings_from_env


def test_settings_defaults():
    settings = Settings()
    settings.validate()
    assert settings.app_env == "development"
    assert settings.bot_access_mode == "public"
    assert settings.persist_conversations is False
    assert settings.persist_research_results is False
    assert settings.persist_user_data is False
    assert settings.in_memory_max_concurrent_jobs == 3
    assert settings.in_memory_rate_limit_per_user_per_minute == 5


def test_persistence_rejection():
    # Attempting to enable any persistence must raise ConfigurationError
    with pytest.raises(ConfigurationError, match="PERSIST_CONVERSATIONS=true is forbidden"):
        Settings(persist_conversations=True).validate()

    with pytest.raises(ConfigurationError, match="PERSIST_RESEARCH_RESULTS=true is forbidden"):
        Settings(persist_research_results=True).validate()

    with pytest.raises(ConfigurationError, match="PERSIST_USER_DATA=true is forbidden"):
        Settings(persist_user_data=True).validate()


def test_invalid_access_mode():
    with pytest.raises(ConfigurationError, match="BOT_ACCESS_MODE='allowlist' is invalid"):
        Settings(bot_access_mode="allowlist").validate()


def test_invalid_numeric_bounds():
    with pytest.raises(ConfigurationError, match="IN_MEMORY_MAX_CONCURRENT_JOBS"):
        Settings(in_memory_max_concurrent_jobs=0).validate()

    with pytest.raises(ConfigurationError, match="IN_MEMORY_RATE_LIMIT_PER_USER_PER_MINUTE"):
        Settings(in_memory_rate_limit_per_user_per_minute=-1).validate()


def test_secret_masking():
    settings = Settings(
        telegram_bot_token="123456789:ABCdefGHIjklMNOpqrSTUvwxYZ123456789",
        gemini_api_key="AIzaSyA_RealSecretKeyExample123456",
        discord_bot_token="OTk5OTk5.SecretDiscordToken.123456",
    )
    repr_str = repr(settings)
    str_str = str(settings)

    assert "123456789:ABCdef" not in repr_str
    assert "AIzaSyA" not in repr_str
    assert "SecretDiscordToken" not in repr_str
    assert "[REDACTED]" in repr_str
    assert "[REDACTED]" in str_str


def test_env_loading(monkeypatch):
    monkeypatch.setenv("APP_ENV", "testing")
    monkeypatch.setenv("IN_MEMORY_MAX_CONCURRENT_JOBS", "5")
    monkeypatch.setenv("BOT_ACCESS_MODE", "public")

    settings = load_settings_from_env()
    assert settings.app_env == "testing"
    assert settings.in_memory_max_concurrent_jobs == 5
