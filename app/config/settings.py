"""Application settings and environment configuration for Opportunity Scout.

Enforces strict zero-database, zero-persistence invariants and validates
all operational parameters.
"""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Optional

try:
    from dotenv import load_dotenv

    load_dotenv()
except ImportError:
    pass


class ConfigurationError(ValueError):
    """Raised when configuration values are invalid or violate architecture invariants."""


@dataclass
class Settings:
    """Strongly typed application configuration."""

    # Application Configuration
    app_env: str = "development"
    app_timezone: str = "Asia/Kolkata"
    log_level: str = "INFO"

    # Telegram Public Bot
    telegram_bot_token: Optional[str] = None
    telegram_bot_username: Optional[str] = None
    bot_access_mode: str = "public"

    # Google Gemma 4 AI Intelligence Layer
    ai_enabled: bool = True
    ai_enrichment_enabled: bool = False
    gemini_enrichment_enabled: bool = False
    ai_provider: str = "google"
    gemini_api_key: Optional[str] = None
    gemini_api_key_fallback: Optional[str] = None
    gemini_api_keys: List[str] = field(default_factory=list)
    gemini_key_rotation_on_auth_failure: bool = True
    gemini_key_rotation_on_429: bool = False
    ai_model: str = "gemma-4-26b-a4b-it"
    ai_thinking_level: str = "high"
    ai_request_timeout_seconds: int = 12
    gemini_request_timeout_seconds: int = 12
    ai_max_retries: int = 1
    ai_max_concurrent_requests: int = 2
    ai_max_input_chars: int = 12000  # Token budget: ~3,000 tokens per request to respect 16k TPM limit
    ai_circuit_breaker_cooldown_seconds: float = 60.0
    ai_max_requests_per_job: int = 0
    ai_max_requests_per_process: int = 6
    ai_circuit_breaker_503_threshold: int = 2
    ai_routing_mode: str = "deterministic_first"
    ai_primary_provider: str = "groq"
    ai_fallback_provider: str = "gemini"
    ai_provider_failover_mode: str = "sequential"

    # Groq Browser Search & Structured Enrichment (OS-017, OS-018, OS-020)
    groq_api_key: Optional[str] = None
    groq_api_key_fallback: Optional[str] = None
    groq_api_keys: List[str] = field(default_factory=list)
    groq_key_rotation_on_auth_failure: bool = True
    groq_key_rotation_on_429: bool = False
    groq_api_base_url: str = "https://api.groq.com/openai/v1"
    groq_enrichment_enabled: bool = False
    groq_browser_search_enabled: bool = False
    groq_browser_search_model: str = "openai/gpt-oss-20b"
    groq_structured_extraction_model: str = "openai/gpt-oss-20b"
    groq_max_browser_search_calls_per_job: int = 2
    groq_max_enrichment_items_per_job: int = 5
    groq_request_timeout_seconds: int = 5

    # Tavily Web Discovery Search Provider (OS-018)
    tavily_api_key: Optional[str] = None
    tavily_api_base_url: str = "https://api.tavily.com"
    tavily_search_enabled: bool = True
    tavily_search_depth: str = "basic"
    tavily_max_queries_per_job: int = 2
    tavily_max_results: int = 5
    tavily_timeout_seconds: float = 15.0

    # Research Engine
    research_request_timeout_seconds: int = 30
    research_source_timeout_seconds: float = 15.0
    research_job_deadline_seconds: float = 45.0
    research_delay_between_requests_seconds: float = 2.0
    research_max_concurrent_sources: int = 3
    research_host_concurrency: int = 2
    research_max_pages_per_source: int = 10

    # Obscura Browser
    obscura_binary_path: str = "/usr/local/bin/obscura"
    obscura_timeout_seconds: int = 45

    # Playwright Fallback
    playwright_fallback_enabled: bool = True
    playwright_headless: bool = True
    playwright_timeout_ms: int = 30000

    # Ephemeral Execution & In-Memory Limits
    in_memory_max_concurrent_jobs: int = 3
    in_memory_rate_limit_per_user_per_minute: int = 5

    # Persistence Prohibitions (MUST remain False)
    persist_conversations: bool = False
    persist_research_results: bool = False
    persist_user_data: bool = False

    # Logging and Privacy
    log_request_content: bool = False
    log_user_identifiers: bool = False
    log_persist_to_file: bool = False

    # Discord Integration (Future)
    discord_bot_token: Optional[str] = None

    def validate(self) -> None:
        """Validate settings against architecture constraints and boundary rules."""
        # 1. Non-negotiable persistence checks
        if self.persist_conversations:
            raise ConfigurationError(
                "PERSIST_CONVERSATIONS=true is forbidden. Persistent conversation storage is not allowed."
            )
        if self.persist_research_results:
            raise ConfigurationError(
                "PERSIST_RESEARCH_RESULTS=true is forbidden. Persistent research storage is not allowed."
            )
        if self.persist_user_data:
            raise ConfigurationError(
                "PERSIST_USER_DATA=true is forbidden. Persistent user data storage is not allowed."
            )

        # 2. Public multi-user access check
        if self.bot_access_mode != "public":
            raise ConfigurationError(
                f"BOT_ACCESS_MODE='{self.bot_access_mode}' is invalid. Only 'public' access mode is allowed."
            )

        # 3. Numeric bounds checks
        if self.in_memory_max_concurrent_jobs <= 0:
            raise ConfigurationError("IN_MEMORY_MAX_CONCURRENT_JOBS must be greater than 0.")
        if self.in_memory_rate_limit_per_user_per_minute <= 0:
            raise ConfigurationError("IN_MEMORY_RATE_LIMIT_PER_USER_PER_MINUTE must be greater than 0.")
        if self.ai_request_timeout_seconds <= 0:
            raise ConfigurationError("AI_REQUEST_TIMEOUT_SECONDS must be greater than 0.")
        if self.gemini_request_timeout_seconds < 10:
            raise ConfigurationError(
                "GEMINI_REQUEST_TIMEOUT_SECONDS must be at least 10 seconds (minimum allowed Gemini API deadline)."
            )
        if self.ai_max_retries < 0:
            raise ConfigurationError("AI_MAX_RETRIES must be non-negative.")
        if self.ai_max_concurrent_requests <= 0:
            raise ConfigurationError("AI_MAX_CONCURRENT_REQUESTS must be greater than 0.")
        if self.ai_max_requests_per_job < 0:
            raise ConfigurationError("AI_MAX_REQUESTS_PER_JOB must be non-negative.")
        if self.ai_max_requests_per_process < 0:
            raise ConfigurationError("AI_MAX_REQUESTS_PER_PROCESS must be non-negative.")
        if self.ai_circuit_breaker_503_threshold <= 0:
            raise ConfigurationError("AI_CIRCUIT_BREAKER_503_THRESHOLD must be greater than 0.")
        if self.tavily_max_queries_per_job < 0:
            raise ConfigurationError("TAVILY_MAX_QUERIES_PER_JOB must be non-negative.")
        if self.tavily_max_results <= 0:
            raise ConfigurationError("TAVILY_MAX_RESULTS must be greater than 0.")
        if self.tavily_timeout_seconds <= 0:
            raise ConfigurationError("TAVILY_TIMEOUT_SECONDS must be greater than 0.")
        if self.research_host_concurrency <= 0:
            raise ConfigurationError("RESEARCH_HOST_CONCURRENCY must be greater than 0.")
        if self.ai_routing_mode not in ("deterministic_first", "ai_enabled"):
            raise ConfigurationError(f"AI_ROUTING_MODE='{self.ai_routing_mode}' is invalid.")
        if self.ai_provider_failover_mode not in ("sequential", "none"):
            raise ConfigurationError(f"AI_PROVIDER_FAILOVER_MODE='{self.ai_provider_failover_mode}' is invalid.")
        if self.groq_key_rotation_on_429 or self.gemini_key_rotation_on_429:
            raise ConfigurationError("Key rotation on HTTP 429 quota errors is prohibited by policy.")
        if self.groq_max_browser_search_calls_per_job < 0:
            raise ConfigurationError("GROQ_MAX_BROWSER_SEARCH_CALLS_PER_JOB must be non-negative.")
        if self.groq_max_enrichment_items_per_job < 0:
            raise ConfigurationError("GROQ_MAX_ENRICHMENT_ITEMS_PER_JOB must be non-negative.")
        if self.groq_request_timeout_seconds <= 0:
            raise ConfigurationError("GROQ_REQUEST_TIMEOUT_SECONDS must be greater than 0.")
        if self.research_request_timeout_seconds <= 0:
            raise ConfigurationError("RESEARCH_REQUEST_TIMEOUT_SECONDS must be greater than 0.")
        if self.research_source_timeout_seconds <= 0:
            raise ConfigurationError("RESEARCH_SOURCE_TIMEOUT_SECONDS must be greater than 0.")
        if self.research_job_deadline_seconds <= 0:
            raise ConfigurationError("RESEARCH_JOB_DEADLINE_SECONDS must be greater than 0.")
        if self.research_delay_between_requests_seconds < 0:
            raise ConfigurationError("RESEARCH_DELAY_BETWEEN_REQUESTS_SECONDS must be non-negative.")
        if self.research_max_concurrent_sources <= 0:
            raise ConfigurationError("RESEARCH_MAX_CONCURRENT_SOURCES must be greater than 0.")
        if self.research_max_pages_per_source <= 0:
            raise ConfigurationError("RESEARCH_MAX_PAGES_PER_SOURCE must be greater than 0.")
        if self.obscura_timeout_seconds <= 0:
            raise ConfigurationError("OBSCURA_TIMEOUT_SECONDS must be greater than 0.")
        if self.playwright_timeout_ms <= 0:
            raise ConfigurationError("PLAYWRIGHT_TIMEOUT_MS must be greater than 0.")

    def get_credential_diagnostics(self) -> Dict[str, Any]:
        """Return privacy-safe credential pool diagnostics without any secret values."""

        def _summarize(numbered: List[str], primary: Optional[str], fallback: Optional[str]) -> Dict[str, Any]:
            if numbered:
                return {
                    "configured_slots": len(numbered),
                    "active_slot_number": 1,
                    "using_legacy_config": False,
                }
            legacy_seen: List[str] = []
            for raw in (primary, fallback):
                cleaned = (raw or "").strip()
                if cleaned and cleaned not in legacy_seen:
                    legacy_seen.append(cleaned)
            count = len(legacy_seen)
            return {
                "configured_slots": count,
                "active_slot_number": 1 if count > 0 else None,
                "using_legacy_config": count > 0,
            }

        groq_diag = _summarize(self.groq_api_keys, self.groq_api_key, self.groq_api_key_fallback)
        gemini_diag = _summarize(self.gemini_api_keys, self.gemini_api_key, self.gemini_api_key_fallback)
        enabled: List[str] = []
        if groq_diag["configured_slots"] > 0:
            enabled.append("groq")
        if gemini_diag["configured_slots"] > 0:
            enabled.append("gemini")
        return {
            "groq": groq_diag,
            "gemini": gemini_diag,
            "enabled_providers": enabled,
        }

    def __repr__(self) -> str:
        """Privacy-safe representation that redacts all secrets."""
        redacted = "[REDACTED]"
        telegram_token = redacted if self.telegram_bot_token else None
        gemini_key = redacted if self.gemini_api_key else None
        gemini_fb = redacted if self.gemini_api_key_fallback else None
        groq_key = redacted if self.groq_api_key else None
        groq_fb = redacted if self.groq_api_key_fallback else None
        discord_token = redacted if self.discord_bot_token else None

        return (
            f"Settings("
            f"app_env={self.app_env!r}, "
            f"app_timezone={self.app_timezone!r}, "
            f"bot_access_mode={self.bot_access_mode!r}, "
            f"telegram_bot_token={telegram_token!r}, "
            f"gemini_api_key={gemini_key!r}, "
            f"gemini_api_key_fallback={gemini_fb!r}, "
            f"gemini_api_keys_count={len(self.gemini_api_keys)}, "
            f"groq_api_key={groq_key!r}, "
            f"groq_api_key_fallback={groq_fb!r}, "
            f"groq_api_keys_count={len(self.groq_api_keys)}, "
            f"discord_bot_token={discord_token!r}, "
            f"in_memory_max_concurrent_jobs={self.in_memory_max_concurrent_jobs}, "
            f"in_memory_rate_limit_per_user_per_minute={self.in_memory_rate_limit_per_user_per_minute}"
            f")"
        )

    def __str__(self) -> str:
        return self.__repr__()


def _parse_bool(val: Optional[str], default: bool) -> bool:
    if val is None or val == "":
        return default
    return val.strip().lower() in ("true", "1", "yes", "on")


def _parse_int(val: Optional[str], default: int) -> int:
    if val is None or val == "":
        return default
    try:
        return int(val.strip())
    except ValueError:
        return default


def _parse_float(val: Optional[str], default: float) -> float:
    if val is None or val == "":
        return default
    try:
        return float(val.strip())
    except ValueError:
        return default


def _load_numbered_api_keys(prefix: str, max_slots: int = 5) -> List[str]:
    """Load non-empty numbered API keys (e.g. PREFIX_1..PREFIX_5) in numerical order, deduplicated."""
    keys: List[str] = []
    seen = set()
    for slot in range(1, max_slots + 1):
        raw = os.getenv(f"{prefix}_{slot}")
        cleaned = (raw or "").strip()
        if not cleaned or cleaned in seen:
            continue
        seen.add(cleaned)
        keys.append(cleaned)
    return keys


def load_settings_from_env() -> Settings:
    """Load settings from process environment variables and validate."""
    raw_gemini_timeout = _parse_int(os.getenv("GEMINI_REQUEST_TIMEOUT_SECONDS"), 12)
    if raw_gemini_timeout < 10:
        import logging as _logging

        _logging.getLogger("opportunity_scout.config.settings").error(
            "GEMINI_CONFIG_CORRECTION: GEMINI_REQUEST_TIMEOUT_SECONDS=%ds is below Google GenAI minimum 10s; overriding to 12s.",
            raw_gemini_timeout,
        )
        raw_gemini_timeout = 12

    settings = Settings(
        app_env=os.getenv("APP_ENV", "development"),
        app_timezone=os.getenv("APP_TIMEZONE", "Asia/Kolkata"),
        log_level=os.getenv("LOG_LEVEL", "INFO").upper(),
        telegram_bot_token=os.getenv("TELEGRAM_BOT_TOKEN") or None,
        telegram_bot_username=os.getenv("TELEGRAM_BOT_USERNAME") or None,
        bot_access_mode=os.getenv("BOT_ACCESS_MODE", "public").lower(),
        ai_enabled=_parse_bool(os.getenv("AI_ENABLED"), True),
        ai_enrichment_enabled=_parse_bool(os.getenv("AI_ENRICHMENT_ENABLED"), False),
        gemini_enrichment_enabled=_parse_bool(os.getenv("GEMINI_ENRICHMENT_ENABLED"), False),
        ai_provider=os.getenv("AI_PROVIDER", "google"),
        gemini_api_key=os.getenv("GEMINI_API_KEY") or None,
        gemini_api_key_fallback=os.getenv("GEMINI_API_KEY_FALLBACK") or None,
        gemini_api_keys=_load_numbered_api_keys("GEMINI_API_KEY"),
        gemini_key_rotation_on_auth_failure=_parse_bool(os.getenv("GEMINI_KEY_ROTATION_ON_AUTH_FAILURE"), True),
        gemini_key_rotation_on_429=_parse_bool(os.getenv("GEMINI_KEY_ROTATION_ON_429"), False),
        ai_model=os.getenv("GEMINI_MODEL") or os.getenv("AI_MODEL", "gemma-4-26b-a4b-it"),
        ai_thinking_level=os.getenv("AI_THINKING_LEVEL", "high"),
        ai_request_timeout_seconds=_parse_int(os.getenv("AI_REQUEST_TIMEOUT_SECONDS"), 12),
        gemini_request_timeout_seconds=raw_gemini_timeout,
        ai_max_retries=_parse_int(os.getenv("AI_MAX_RETRIES"), 1),
        ai_max_concurrent_requests=_parse_int(os.getenv("AI_MAX_CONCURRENT_REQUESTS"), 2),
        ai_max_requests_per_job=_parse_int(os.getenv("AI_MAX_REQUESTS_PER_JOB"), 0),
        ai_max_requests_per_process=_parse_int(os.getenv("AI_MAX_REQUESTS_PER_PROCESS"), 6),
        ai_circuit_breaker_503_threshold=_parse_int(os.getenv("AI_CIRCUIT_BREAKER_503_THRESHOLD"), 2),
        ai_routing_mode=os.getenv("AI_ROUTING_MODE", "deterministic_first").strip().lower(),
        ai_primary_provider=os.getenv("AI_PRIMARY_PROVIDER", "groq").strip().lower(),
        ai_fallback_provider=os.getenv("AI_FALLBACK_PROVIDER", "gemini").strip().lower(),
        ai_provider_failover_mode=os.getenv("AI_PROVIDER_FAILOVER_MODE", "sequential").strip().lower(),
        groq_api_key=os.getenv("GROQ_API_KEY") or None,
        groq_api_key_fallback=os.getenv("GROQ_API_KEY_FALLBACK") or None,
        groq_api_keys=_load_numbered_api_keys("GROQ_API_KEY"),
        groq_key_rotation_on_auth_failure=_parse_bool(os.getenv("GROQ_KEY_ROTATION_ON_AUTH_FAILURE"), True),
        groq_key_rotation_on_429=_parse_bool(os.getenv("GROQ_KEY_ROTATION_ON_429"), False),
        groq_api_base_url=os.getenv("GROQ_API_BASE_URL", "https://api.groq.com/openai/v1").rstrip("/"),
        groq_enrichment_enabled=_parse_bool(os.getenv("GROQ_ENRICHMENT_ENABLED"), False),
        groq_browser_search_enabled=_parse_bool(os.getenv("GROQ_BROWSER_SEARCH_ENABLED"), False),
        groq_browser_search_model=os.getenv("GROQ_MODEL") or os.getenv("GROQ_BROWSER_SEARCH_MODEL", "openai/gpt-oss-20b"),
        groq_structured_extraction_model=os.getenv("GROQ_MODEL") or os.getenv("GROQ_STRUCTURED_EXTRACTION_MODEL", "openai/gpt-oss-20b"),
        groq_max_browser_search_calls_per_job=_parse_int(
            os.getenv("GROQ_MAX_BROWSER_SEARCH_CALLS_PER_JOB"), 2
        ),
        groq_max_enrichment_items_per_job=_parse_int(
            os.getenv("GROQ_MAX_ENRICHMENT_ITEMS_PER_JOB"), 5
        ),
        groq_request_timeout_seconds=_parse_int(os.getenv("GROQ_REQUEST_TIMEOUT_SECONDS"), 5),
        tavily_api_key=os.getenv("TAVILY_API_KEY") or None,
        tavily_api_base_url=os.getenv("TAVILY_API_BASE_URL", "https://api.tavily.com").rstrip("/"),
        tavily_search_enabled=_parse_bool(os.getenv("TAVILY_SEARCH_ENABLED"), True),
        tavily_search_depth=os.getenv("TAVILY_SEARCH_DEPTH", "basic").strip().lower(),
        tavily_max_queries_per_job=_parse_int(os.getenv("TAVILY_MAX_QUERIES_PER_JOB"), 2),
        tavily_max_results=_parse_int(os.getenv("TAVILY_MAX_RESULTS"), 5),
        tavily_timeout_seconds=_parse_float(os.getenv("TAVILY_TIMEOUT_SECONDS"), 15.0),
        research_request_timeout_seconds=_parse_int(os.getenv("RESEARCH_REQUEST_TIMEOUT_SECONDS"), 30),
        research_source_timeout_seconds=_parse_float(os.getenv("RESEARCH_SOURCE_TIMEOUT_SECONDS"), 15.0),
        research_job_deadline_seconds=_parse_float(os.getenv("RESEARCH_JOB_DEADLINE_SECONDS"), 45.0),
        research_delay_between_requests_seconds=_parse_float(
            os.getenv("RESEARCH_DELAY_BETWEEN_REQUESTS_SECONDS"), 2.0
        ),
        research_max_concurrent_sources=_parse_int(os.getenv("RESEARCH_MAX_CONCURRENT_SOURCES"), 3),
        research_host_concurrency=_parse_int(os.getenv("RESEARCH_HOST_CONCURRENCY"), 2),
        research_max_pages_per_source=_parse_int(os.getenv("RESEARCH_MAX_PAGES_PER_SOURCE"), 10),
        obscura_binary_path=os.getenv("OBSCURA_BINARY_PATH", "/usr/local/bin/obscura"),
        obscura_timeout_seconds=_parse_int(os.getenv("OBSCURA_TIMEOUT_SECONDS"), 45),
        playwright_fallback_enabled=_parse_bool(os.getenv("PLAYWRIGHT_FALLBACK_ENABLED"), True),
        playwright_headless=_parse_bool(os.getenv("PLAYWRIGHT_HEADLESS"), True),
        playwright_timeout_ms=_parse_int(os.getenv("PLAYWRIGHT_TIMEOUT_MS"), 30000),
        in_memory_max_concurrent_jobs=_parse_int(os.getenv("IN_MEMORY_MAX_CONCURRENT_JOBS"), 3),
        in_memory_rate_limit_per_user_per_minute=_parse_int(
            os.getenv("IN_MEMORY_RATE_LIMIT_PER_USER_PER_MINUTE"), 5
        ),
        persist_conversations=_parse_bool(os.getenv("PERSIST_CONVERSATIONS"), False),
        persist_research_results=_parse_bool(os.getenv("PERSIST_RESEARCH_RESULTS"), False),
        persist_user_data=_parse_bool(os.getenv("PERSIST_USER_DATA"), False),
        log_request_content=_parse_bool(os.getenv("LOG_REQUEST_CONTENT"), False),
        log_user_identifiers=_parse_bool(os.getenv("LOG_USER_IDENTIFIERS"), False),
        log_persist_to_file=_parse_bool(os.getenv("LOG_PERSIST_TO_FILE"), False),
        discord_bot_token=os.getenv("DISCORD_BOT_TOKEN") or None,
    )
    settings.validate()
    return settings


_GLOBAL_SETTINGS: Optional[Settings] = None


def get_settings(reload: bool = False) -> Settings:
    """Retrieve or initialize cached application settings."""
    global _GLOBAL_SETTINGS
    if _GLOBAL_SETTINGS is None or reload:
        _GLOBAL_SETTINGS = load_settings_from_env()
    return _GLOBAL_SETTINGS
