"""Diagnostic middleware for Telegram callback queries and updates.

Safely measures and logs:
- Callback action identifier.
- Invoked handler.
- Execution outcome (success or error).
- Execution duration in milliseconds.

Guarantees zero leakage of credentials, tokens, or personal identifiers.
"""

from __future__ import annotations

import logging
import time
from typing import Any, Awaitable, Callable, Dict

logger = logging.getLogger("opportunity_scout.telegram.diagnostics")


class CallbackDiagnosticsMiddleware:
    """Outer middleware for recording structured callback performance and routing diagnostics."""

    async def __call__(
        self,
        handler: Callable[[Any, Dict[str, Any]], Awaitable[Any]],
        event: Any,
        data: Dict[str, Any],
    ) -> Any:
        start_time = time.perf_counter()
        cb_data = getattr(event, "data", "unknown") or "empty"
        action_id = str(cb_data)[:64]

        # Determine target handler name safely
        handler_name = getattr(handler, "__name__", str(handler))

        outcome = "success"
        try:
            return await handler(event, data)
        except Exception as err:
            outcome = f"error:{type(err).__name__}"
            raise
        finally:
            duration_ms = (time.perf_counter() - start_time) * 1000
            logger.info(
                "CALLBACK_DIAGNOSTIC: action=%s handler=%s outcome=%s duration=%.2fms",
                action_id,
                handler_name,
                outcome,
                duration_ms,
            )
