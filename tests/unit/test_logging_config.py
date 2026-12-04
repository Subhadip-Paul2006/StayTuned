"""Unit tests for app.utils.logging_config (OS-001)."""

import logging
from app.utils.logging_config import PrivacyRedactingFilter, setup_logging


def test_redacting_filter_telegram_token():
    filt = PrivacyRedactingFilter()
    record = logging.LogRecord(
        name="test",
        level=logging.INFO,
        pathname="",
        lineno=0,
        msg="Connecting using token 123456789:ABCdefGHIjklMNOpqrSTUvwxYZ123456789 to bot",
        args=(),
        exc_info=None,
    )
    filt.filter(record)
    assert "123456789:ABCdef" not in record.msg
    assert "[REDACTED_TELEGRAM_TOKEN]" in record.msg


def test_redacting_filter_explicit_sensitive_string():
    secret_key = "AIzaSySecretCustomToken999"
    filt = PrivacyRedactingFilter(sensitive_strings=[secret_key])
    record = logging.LogRecord(
        name="test",
        level=logging.ERROR,
        pathname="",
        lineno=0,
        msg=f"Error authenticating with key {secret_key}",
        args=(),
        exc_info=None,
    )
    filt.filter(record)
    assert secret_key not in record.msg
    assert "[REDACTED]" in record.msg


def test_setup_logging_no_file_creation(tmp_path):
    logger = setup_logging(log_level="DEBUG", log_persist_to_file=False)
    assert logger.level == logging.DEBUG
    # Verify no FileHandler attached to root
    root = logging.getLogger()
    file_handlers = [h for h in root.handlers if isinstance(h, logging.FileHandler)]
    assert len(file_handlers) == 0


def test_formatted_exception_redacts_secret(capsys):
    secret = "synthetic_groq_secret_12345"
    logger = setup_logging(sensitive_tokens=[secret])
    try:
        raise ValueError(f"provider failure: {secret}")
    except ValueError:
        logger.exception("request failed")
    output = capsys.readouterr().out
    assert secret not in output
    assert "[REDACTED]" in output
