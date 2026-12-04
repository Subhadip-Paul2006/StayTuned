"""Privacy-safe operational logging configuration for Opportunity Scout.

Enforces redaction of secret tokens, API keys, and sensitive user data.
"""

from __future__ import annotations

import logging
import re
import sys
from typing import Optional

# Regex for common secret formats (e.g. Telegram tokens: 123456789:ABCdef..., generic bearer/api keys)
_TELEGRAM_TOKEN_PATTERN = re.compile(r"\b\d{8,10}:[A-Za-z0-9_-]{35}\b")
_BEARER_PATTERN = re.compile(r"(?i)bearer\s+[A-Za-z0-9_\-\.]{20,}")


class PrivacyRedactingFilter(logging.Filter):
    """Logging filter that scrubs sensitive credentials from log records."""

    def __init__(self, sensitive_strings: Optional[list[str]] = None) -> None:
        super().__init__()
        self._sensitive_strings = [s for s in (sensitive_strings or []) if s and len(s) >= 4]

    def filter(self, record: logging.LogRecord) -> bool:
        if isinstance(record.msg, str):
            record.msg = self._redact(record.msg)
        if record.args:
            if isinstance(record.args, dict):
                record.args = {k: self._redact(v) if isinstance(v, str) else v for k, v in record.args.items()}
            elif isinstance(record.args, tuple):
                record.args = tuple(self._redact(v) if isinstance(v, str) else v for v in record.args)
        return True

    def _redact(self, text: str) -> str:
        for s in self._sensitive_strings:
            text = text.replace(s, "[REDACTED]")
        text = _TELEGRAM_TOKEN_PATTERN.sub("[REDACTED_TELEGRAM_TOKEN]", text)
        text = _BEARER_PATTERN.sub("Bearer [REDACTED_BEARER]", text)
        return text


class PrivacyRedactingFormatter(logging.Formatter):
    """Redact the complete rendered record, including exception tracebacks."""

    def __init__(self, *args: object, redactor: PrivacyRedactingFilter, **kwargs: object) -> None:
        super().__init__(*args, **kwargs)
        self._redactor = redactor

    def format(self, record: logging.LogRecord) -> str:
        return self._redactor._redact(super().format(record))


def setup_logging(
    log_level: str = "INFO",
    log_persist_to_file: bool = False,
    sensitive_tokens: Optional[list[str]] = None,
) -> logging.Logger:
    """Configure root and application loggers with privacy protections."""
    numeric_level = getattr(logging, log_level.upper(), logging.INFO)

    root_logger = logging.getLogger()
    root_logger.setLevel(numeric_level)

    # Clear existing handlers
    for handler in list(root_logger.handlers):
        root_logger.removeHandler(handler)

    # Console handler (stdout)
    redactor = PrivacyRedactingFilter(sensitive_tokens)
    formatter = PrivacyRedactingFormatter(
        fmt="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
        datefmt="%Y-%m-%dT%H:%M:%SZ",
        redactor=redactor,
    )
    console_handler = logging.StreamHandler(sys.stdout)
    console_handler.setLevel(numeric_level)
    console_handler.setFormatter(formatter)

    # Add redacting filter
    console_handler.addFilter(redactor)
    root_logger.addHandler(console_handler)

    # Log to file only if explicitly permitted (strictly disabled in MVP)
    if log_persist_to_file:
        file_handler = logging.FileHandler("opportunity_scout.log", encoding="utf-8")
        file_handler.setLevel(numeric_level)
        file_handler.setFormatter(formatter)
        file_handler.addFilter(redactor)
        root_logger.addHandler(file_handler)

    app_logger = logging.getLogger("opportunity_scout")
    app_logger.setLevel(numeric_level)
    return app_logger
