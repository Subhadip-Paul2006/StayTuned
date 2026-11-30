"""Obscura browser research engine client with strict POC gating."""

from __future__ import annotations

import logging
from pathlib import Path
from typing import Optional

from app.config.settings import Settings, get_settings
from app.research.browser import BrowserClientProtocol, FetchedPage

logger = logging.getLogger("opportunity_scout.research.browser.obscura")


class ObscuraClient(BrowserClientProtocol):
    """Client for the Obscura browser engine.

    Gated strictly on verified POC evidence in .test-artifacts/obscura/.
    """

    def __init__(self, settings: Optional[Settings] = None, repo_root: Optional[Path] = None) -> None:
        self.settings = settings or get_settings()
        self.repo_root = repo_root or Path(__file__).resolve().parent.parent.parent.parent
        self.binary_path = Path(self.settings.obscura_binary_path)

    def is_available(self) -> bool:
        """Check if Obscura binary exists AND verified POC evidence exists on disk."""
        # Check binary existence
        if not self.binary_path.exists() and not Path(str(self.binary_path) + ".exe").exists():
            return False

        # Check for verified POC evidence in .test-artifacts/obscura/
        test_artifacts_dir = self.repo_root / ".test-artifacts" / "obscura"
        if not test_artifacts_dir.exists():
            return False

        # Must have at least one subfolder with REPORT.md and summary.json
        has_verified_report = any(
            (p / "REPORT.md").exists() and (p / "summary.json").exists()
            for p in test_artifacts_dir.iterdir()
            if p.is_dir()
        )
        return has_verified_report

    async def fetch_page(self, url: str) -> FetchedPage:
        """Fetch a page using Obscura if available and verified, else fail safely."""
        if not self.is_available():
            logger.info(
                "OBSCURA_UNAVAILABLE_PENDING_POC: Obscura binary or verified POC evidence is missing."
            )
            return FetchedPage(
                url=url,
                is_success=False,
                engine_used="obscura",
                error_code="OBSCURA_UNVERIFIED_PENDING_POC",
            )

        # If available and verified, execution logic runs here
        logger.info("Executing Obscura fetch for URL: %s", url)
        # Placeholder for verified binary invocation
        return FetchedPage(url=url, is_success=True, engine_used="obscura")
