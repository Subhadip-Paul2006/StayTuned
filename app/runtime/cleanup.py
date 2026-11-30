"""Guaranteed cleanup for ephemeral request resources and temporary files.

Ensures no memory leaks, unclosed file handles, or temporary disk artifacts
remain after a request completes, fails, or is cancelled.
"""

from __future__ import annotations

import logging
import shutil
from typing import Optional

from app.runtime.request_context import RequestContext

logger = logging.getLogger("opportunity_scout.runtime.cleanup")


def cleanup_request(context: Optional[RequestContext]) -> None:
    """Safely clear in-memory request buffers and remove temporary scratch directories."""
    if context is None:
        return

    # 1. Clean scratch disk directory if allocated
    if context.temp_dir and context.temp_dir.exists():
        try:
            shutil.rmtree(context.temp_dir, ignore_errors=False)
        except OSError as err:
            logger.warning(
                "CLEANUP_WARNING: Failed to remove temporary directory for request %s: %s",
                context.request_id,
                err,
            )

    # 2. Clear ephemeral metadata and URL lists
    try:
        context.custom_urls.clear()
        context.metadata.clear()
        context.temp_dir = None
    except Exception as err:
        logger.warning(
            "CLEANUP_WARNING: Error resetting context buffers for request %s: %s",
            context.request_id,
            err,
        )
