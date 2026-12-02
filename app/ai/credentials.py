"""Thread-safe in-memory API key credential manager with ordered pool & auth-only rotation (OS-020 / OS-020A)."""

from __future__ import annotations

import logging
import threading
from typing import Any, Dict, List, Optional, Sequence, Set, Tuple

from app.ai.providers.base import ProviderErrorCategory

logger = logging.getLogger("opportunity_scout.ai.credentials")


class CredentialManager:
    """Manages ordered API key slots in volatile RAM without ever logging secrets.

    Supports numbered credential pools (``slot_1``..``slot_N``) with automatic fallback
    to legacy ``primary`` / ``fallback`` slots when numbered credentials are absent.
    Rotation is strictly restricted to confirmed credential authentication failures (HTTP 401)
    when authorized by configuration. Quota errors (429), 503s, timeouts, and permission
    blocks (403) NEVER trigger key rotation.
    """

    def __init__(
        self,
        provider_name: str,
        primary_key: Optional[str] = None,
        fallback_key: Optional[str] = None,
        rotate_on_auth_failure: bool = True,
        rotate_on_429: bool = False,
        numbered_keys: Optional[Sequence[Optional[str]]] = None,
    ) -> None:
        self.provider_name = provider_name
        self._lock = threading.Lock()
        self.rotate_on_auth_failure = rotate_on_auth_failure
        # Guardrail: quota rotation is prohibited by policy unless explicitly overridden (kept False)
        self.rotate_on_429 = bool(rotate_on_429)
        self._slots: List[Tuple[str, str]] = []
        self._slot_numbers: Dict[str, int] = {}
        self._invalid_slots: Set[str] = set()
        self._active_index: Optional[int] = None
        self._status: str = "none"
        self._using_legacy_config: bool = False
        self._load_slots(
            primary_key=primary_key,
            fallback_key=fallback_key,
            numbered_keys=numbered_keys,
        )

    def _load_slots(
        self,
        *,
        primary_key: Optional[str],
        fallback_key: Optional[str],
        numbered_keys: Optional[Sequence[Optional[str]]],
    ) -> None:
        slots: List[Tuple[str, str]] = []
        slot_numbers: Dict[str, int] = {}
        seen_keys: Set[str] = set()

        if numbered_keys:
            for raw_key in numbered_keys:
                cleaned = (raw_key or "").strip()
                if not cleaned or cleaned in seen_keys:
                    continue
                seen_keys.add(cleaned)
                slot_num = len(slots) + 1
                label = f"slot_{slot_num}"
                slots.append((label, cleaned))
                slot_numbers[label] = slot_num

        using_legacy = False
        if not slots:
            cleaned_primary = (primary_key or "").strip()
            cleaned_fallback = (fallback_key or "").strip()
            if cleaned_primary:
                seen_keys.add(cleaned_primary)
                slots.append(("primary", cleaned_primary))
                slot_numbers["primary"] = 1
            if cleaned_fallback and cleaned_fallback not in seen_keys:
                seen_keys.add(cleaned_fallback)
                slots.append(("fallback", cleaned_fallback))
                slot_numbers["fallback"] = len(slots)
            using_legacy = len(slots) > 0

        self._slots = slots
        self._slot_numbers = slot_numbers
        self._invalid_slots = set()
        self._using_legacy_config = using_legacy
        if slots:
            self._active_index = 0
            self._status = slots[0][0]
        else:
            self._active_index = None
            self._status = "none"

    @property
    def active_slot(self) -> str:
        with self._lock:
            return self._status

    @property
    def active_slot_number(self) -> Optional[int]:
        with self._lock:
            if self._active_index is None:
                return None
            label = self._slots[self._active_index][0]
            return self._slot_numbers.get(label)

    @property
    def configured_slot_count(self) -> int:
        with self._lock:
            return len(self._slots)

    @property
    def using_legacy_config(self) -> bool:
        with self._lock:
            return self._using_legacy_config

    def has_valid_key(self) -> bool:
        return self.get_active_key() is not None

    def get_active_key(self) -> Optional[str]:
        """Return the currently active API key without exposing it in logs."""
        with self._lock:
            if self._active_index is None:
                return None
            label, key = self._slots[self._active_index]
            if label in self._invalid_slots:
                return None
            return key

    def get_diagnostic_summary(self) -> Dict[str, Any]:
        """Return non-sensitive diagnostic metadata about configured credential slots."""
        with self._lock:
            active_num = None
            if self._active_index is not None:
                active_num = self._slot_numbers.get(self._slots[self._active_index][0])
            return {
                "provider": self.provider_name,
                "configured_slots": len(self._slots),
                "active_slot": self._status,
                "active_slot_number": active_num,
                "using_legacy_config": self._using_legacy_config,
                "invalid_slot_count": len(self._invalid_slots),
            }

    def handle_auth_failure(
        self,
        category: ProviderErrorCategory,
        *,
        is_confirmed_invalid_key: bool = False,
        failed_key: Optional[str] = None,
    ) -> bool:
        """Rotate sequentially to the next slot ONLY on confirmed HTTP 401 credential failure.

        Returns True if a legitimate next credential slot is active; False otherwise.
        """
        if category != ProviderErrorCategory.AUTH_401 or not is_confirmed_invalid_key:
            return False

        with self._lock:
            if self._active_index is None:
                return False

            curr_label, curr_key = self._slots[self._active_index]
            # If a concurrent caller already rotated away from failed_key, do not
            # invalidate the newly activated slot.
            if failed_key is not None and failed_key != curr_key:
                for label, key in self._slots:
                    if key == failed_key:
                        self._invalid_slots.add(label)
                return curr_label not in self._invalid_slots

            self._invalid_slots.add(curr_label)

            if self.rotate_on_auth_failure:
                for next_idx in range(self._active_index + 1, len(self._slots)):
                    next_label, _ = self._slots[next_idx]
                    if next_label not in self._invalid_slots:
                        self._active_index = next_idx
                        self._status = next_label
                        logger.warning(
                            "CREDENTIAL_ROTATED: provider=%s switched from slot=%s to slot=%s due to confirmed HTTP 401.",
                            self.provider_name,
                            curr_label,
                            next_label,
                        )
                        return True

            self._active_index = None
            self._status = "disabled"
            if len(self._slots) <= 1 or not self.rotate_on_auth_failure:
                logger.error(
                    "CREDENTIAL_EXHAUSTED: provider=%s credential invalid and no usable next slot available.",
                    self.provider_name,
                )
            else:
                logger.error(
                    "CREDENTIAL_EXHAUSTED: provider=%s all %d credential slots failed authentication.",
                    self.provider_name,
                    len(self._slots),
                )
            return False

    def refresh_credentials(
        self,
        primary_key: Optional[str] = None,
        fallback_key: Optional[str] = None,
        numbered_keys: Optional[Sequence[Optional[str]]] = None,
    ) -> None:
        """Allow graceful recovery after an administrator updates credentials in memory/env."""
        with self._lock:
            self._load_slots(
                primary_key=primary_key,
                fallback_key=fallback_key,
                numbered_keys=numbered_keys,
            )
            logger.info(
                "CREDENTIAL_REFRESHED: provider=%s active_slot=%s configured_slots=%d",
                self.provider_name,
                self._status,
                len(self._slots),
            )
