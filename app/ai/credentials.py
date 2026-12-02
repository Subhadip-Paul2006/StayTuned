"""Thread-safe in-memory API key credential manager with auth-only fallback rotation (OS-020)."""

from __future__ import annotations

import logging
import threading
from typing import Optional

from app.ai.providers.base import ProviderErrorCategory

logger = logging.getLogger("opportunity_scout.ai.credentials")


class CredentialManager:
    """Manages primary and fallback API key slots in volatile RAM without ever logging secrets.

    Rotation is strictly restricted to confirmed credential authentication failures (HTTP 401)
    when authorized by configuration. Quota errors (429) and permission blocks (403) NEVER
    trigger key rotation.
    """

    def __init__(
        self,
        provider_name: str,
        primary_key: Optional[str] = None,
        fallback_key: Optional[str] = None,
        rotate_on_auth_failure: bool = True,
        rotate_on_429: bool = False,
    ) -> None:
        self.provider_name = provider_name
        self._lock = threading.Lock()
        self._primary_key = (primary_key or "").strip() or None
        self._fallback_key = (fallback_key or "").strip() or None
        self.rotate_on_auth_failure = rotate_on_auth_failure
        # Guardrail: quota rotation is prohibited by policy unless explicitly overridden (kept False)
        self.rotate_on_429 = bool(rotate_on_429)
        self._primary_invalid = False
        self._fallback_invalid = False
        self._active_slot = "primary" if self._primary_key else ("fallback" if self._fallback_key else "none")

    @property
    def active_slot(self) -> str:
        with self._lock:
            return self._active_slot

    def has_valid_key(self) -> bool:
        return self.get_active_key() is not None

    def get_active_key(self) -> Optional[str]:
        """Return the currently active API key without exposing it in logs."""
        with self._lock:
            if self._active_slot == "primary" and self._primary_key and not self._primary_invalid:
                return self._primary_key
            if self._active_slot == "fallback" and self._fallback_key and not self._fallback_invalid:
                return self._fallback_key
            return None

    def handle_auth_failure(
        self,
        category: ProviderErrorCategory,
        *,
        is_confirmed_invalid_key: bool = False,
    ) -> bool:
        """Rotate to fallback key ONLY on confirmed HTTP 401 credential failure.

        Returns True if a legitimate fallback credential slot was activated; False otherwise.
        """
        if category != ProviderErrorCategory.AUTH_401 or not is_confirmed_invalid_key:
            return False

        with self._lock:
            if self._active_slot == "primary":
                self._primary_invalid = True
                if (
                    self.rotate_on_auth_failure
                    and self._fallback_key
                    and not self._fallback_invalid
                ):
                    self._active_slot = "fallback"
                    logger.warning(
                        "CREDENTIAL_ROTATED: provider=%s switched from slot=primary to slot=fallback due to confirmed HTTP 401.",
                        self.provider_name,
                    )
                    return True
                self._active_slot = "disabled"
                logger.error(
                    "CREDENTIAL_EXHAUSTED: provider=%s primary credential invalid and no usable fallback slot available.",
                    self.provider_name,
                )
                return False

            if self._active_slot == "fallback":
                self._fallback_invalid = True
                self._active_slot = "disabled"
                logger.error(
                    "CREDENTIAL_EXHAUSTED: provider=%s all credential slots failed authentication.",
                    self.provider_name,
                )
                return False

            return False

    def refresh_credentials(
        self,
        primary_key: Optional[str] = None,
        fallback_key: Optional[str] = None,
    ) -> None:
        """Allow graceful recovery after an administrator updates credentials in memory/env."""
        with self._lock:
            self._primary_key = (primary_key or "").strip() or None
            self._fallback_key = (fallback_key or "").strip() or None
            self._primary_invalid = False
            self._fallback_invalid = False
            self._active_slot = (
                "primary"
                if self._primary_key
                else ("fallback" if self._fallback_key else "none")
            )
            logger.info(
                "CREDENTIAL_REFRESHED: provider=%s active_slot=%s",
                self.provider_name,
                self._active_slot,
            )
