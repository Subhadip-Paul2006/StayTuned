"""Unit tests for SourceRegistry (OS-005)."""

from app.runtime.request_context import RequestContext
from app.sources.registry import SourceRegistry


def test_load_default_sources():
    registry = SourceRegistry()
    sources = registry.load_catalog()
    assert len(sources) >= 4
    categories = {s.category for s in sources}
    assert "hackathons" in categories
    assert "innovation_challenges" in categories


def test_ephemeral_custom_urls_merging():
    registry = SourceRegistry()
    ctx = RequestContext(
        custom_urls=["https://custom-hackathon.org/2026", "http://127.0.0.1/bad"]
    )
    sources = registry.get_sources_for_request(context=ctx, category="hackathons")

    # Safe custom URL should be merged
    custom_sources = [s for s in sources if s.url == "https://custom-hackathon.org/2026"]
    assert len(custom_sources) == 1

    # Unsafe SSRF target should NOT be merged
    assert not any(s.url == "http://127.0.0.1/bad" for s in sources)
