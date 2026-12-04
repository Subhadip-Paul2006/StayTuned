"""Deterministic offline partial-pipeline baseline; no live providers or caching.

Run with the repository interpreter. Fixtures are injected at source transport,
not after extraction/validation/filtering. Network-disabled by construction.
"""
from __future__ import annotations

import argparse
import asyncio
from dataclasses import asdict
from datetime import datetime, timezone
import hashlib
import importlib.metadata
import json
import logging
from pathlib import Path
import platform
import statistics
import subprocess
import sys
import time
import tracemalloc
from unittest.mock import AsyncMock, MagicMock, patch
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from app.ai.schemas.opportunity_output import ExtractedOpportunity
from app.ai.validators.evidence_validator import EvidenceValidator
from app.opportunities.schemas import Opportunity, FieldEvidence
from app.opportunities.deduplication import OpportunityDeduplicator
from app.opportunities.preferences import matches
from app.ai.budget import GlobalAIBudget
from app.ai.manager import ProviderManager
from app.ai.providers.base import ProviderEnrichmentResponse, ProviderError, ProviderErrorCategory, ProviderHealth, ProviderUsage
from app.config.settings import Settings
from app.opportunities.enums import SIX_TELEGRAM_CATEGORIES
from app.opportunities.preferences import ResearchPreferences
from app.platforms.telegram.formatters.response_formatter import format_research_response
from app.research.browser import FetchedPage
from app.research.enrichment import MetadataEnricher
from app.research.orchestrator import ResearchOrchestrator
from app.runtime.in_memory_task_manager import InMemoryTaskManager, TaskManagerError
from app.runtime.metrics import Metrics, metrics_scope, provider_attempt, provider_usage, provider_model, timed
from app.runtime.request_context import RequestContext
from app.services.research_service import ResearchService
from app.sources.registry import SourceConfig, SourceRegistry

FIXTURE_VERSION = "phase23-v1"
LABELS = {"hackathons": ("Online Hackathon", "online_hackathon"),
          "competitions": ("Coding Competition", "coding_competition"),
          "ideathons": ("Ideathon", "ideathon"),
          "grants": ("Research Grant", "grant"),
          "startup_opportunities": ("Startup Accelerator", "accelerator_application"),
          "internships_ppo": ("Software Internship", "internship")}


def fixture(category: str) -> FetchedPage:
    title, _ = LABELS[category]
    text = (f"Benchmark {title}. Applications open. Online software event. "
            "Registration deadline: 2099-12-31. Free entry. "
            "Eligibility: Open to all. Prize pool: $1000 USD.")
    node = {"@type": "Event", "name": f"Benchmark {title}",
            "url": f"https://fixtures.example/{category}/event", "description": text,
            "eventAttendanceMode": "https://schema.org/OnlineEventAttendanceMode",
            "startDate": "2099-12-31", "location": {"@type": "VirtualLocation"}}
    html = f'<html><body>{text}<script type="application/ld+json">{json.dumps(node)}</script></body></html>'
    return FetchedPage(url=f"https://fixtures.example/{category}", text=text, raw_html=html,
                       title=f"Benchmark {title}", status_code=200, is_success=True, engine_used="fixture")


class Registry(SourceRegistry):
    def load_all_sources(self, force_reload=False):
        return [self.get_sources_for_request(category=c)[0] for c in LABELS]

    @timed("source_selection")
    def get_sources_for_request(self, context=None, category=None, **kwargs):
        category = category or context.category
        return [SourceConfig(id=f"fixture_{category}", name="Offline fixture", category=category,
                             url=f"https://fixtures.example/{category}", rate_limit_delay_seconds=0,
                             supported_categories=[category], opportunity_subtype=LABELS[category][1])]


class Transport:
    def __init__(self, failure=False, closed=False):
        self.calls = 0
        self.failure = failure
        self.closed = closed
    async def fetch(self, url, **kwargs):
        self.calls += 1
        await asyncio.sleep(.001)
        if self.failure:
            return FetchedPage(url=url, is_success=False, error_code="NETWORK_TIMEOUT")
        category = url.split("/")[3]
        page = fixture(category)
        if self.closed:
            page.text = page.text.replace("Applications open", "Applications closed")
            page.raw_html = page.raw_html.replace("Applications open", "Applications closed")
        return page
    async def close(self):
        pass


class ProviderFixture:
    def __init__(self, name, fail=False):
        self.name, self.fail = name, fail
    def is_configured(self):
        return True
    def get_health(self):
        return ProviderHealth(self.name)
    async def enrich_metadata(self, *args, **kwargs):
        provider_model(self.name, f"fixture/{self.name}")
        with provider_attempt(self.name):
            await asyncio.sleep(.001)
            if self.fail:
                raise ProviderError("synthetic failure", provider=self.name, category=ProviderErrorCategory.SERVER_5XX)
            usage = ProviderUsage(11, 7, 18, True)
            provider_usage(self.name, usage)
            return ProviderEnrichmentResponse(self.name, usage=usage)
    async def close(self):
        pass


def quantiles(values):
    ordered = sorted(values)
    def percentile(p):
        return ordered[min(len(ordered)-1, max(0, int((len(ordered)-1)*p)))] if ordered else None
    return {"p50_seconds": percentile(.50), "p95_seconds": percentile(.95) if len(values) >= 20 else None,
            "p99_seconds": percentile(.99) if len(values) >= 100 else None,
            "min_seconds": min(values) if values else None, "max_seconds": max(values) if values else None}


async def workload(name, count, concurrency, mixed=False, failure=False, preferences=False, metrics_enabled=True, closed=False, optimize=False, optimization_phase=24):
    settings = Settings(source_routing_enabled=optimize and optimization_phase>=25,
                        adaptive_ai_enabled=optimize and optimization_phase>=25,
                        public_cache_enabled=optimize, metrics_enabled=metrics_enabled, ai_enabled=False, ai_enrichment_enabled=False,
                        tavily_search_enabled=False, research_job_deadline_seconds=10)
    transport = Transport(failure, closed)
    # Disable optional enrichment explicitly; no inherited secrets or .env calls.
    enricher = MetadataEnricher(settings, fetcher=None)
    orchestrator = ResearchOrchestrator(settings=settings, source_registry=Registry(), fetcher=transport, enricher=enricher)
    service = ResearchService(settings, orchestrator)
    manager = InMemoryTaskManager(max_concurrent_jobs=3, max_pending_jobs=3, max_job_seconds=10)
    manager.metrics = service.metrics
    gate = asyncio.Semaphore(concurrency)
    latencies, results, diagnostics = [], [], []
    result_hashes = {}
    status = {"requested": count, "admitted": 0, "completed": 0, "rejected": 0, "cancelled": 0}
    before = tracemalloc.get_traced_memory()[0]
    began = time.monotonic()

    async def one(i):
        async with gate:
            category = list(LABELS)[i % 6] if mixed else "hackathons"
            context = RequestContext(category=category, user_id=f"synthetic-{i}",
                                     preferences=ResearchPreferences() if preferences and category == "hackathons" else None)
            started = time.monotonic()
            async def research():
                response = await service.execute_research(context)
                with metrics_scope(service.metrics):
                    format_research_response(response)
                return response
            try:
                with metrics_scope(service.metrics):
                    task = await manager.spawn_task(str(i), research)
                status["admitted"] += 1
                response = await task
                status["completed"] += 1
                latencies.append(time.monotonic()-started)
                result_row={"sample_index":i,"category": category, "job_status":response.status,
                                "titles": [o.title for o in response.opportunities],
                                "result_categories": [o.category for o in response.opportunities],
                                "items": [{**{k:v for k,v in vars(o).items() if k!='field_evidence'},
                                    'field_evidence':{k:{key:value for key,value in ev.model_dump().items() if key!='retrieved_at'}
                                                      for k,ev in o.field_evidence.items()}}
                                          for o in response.opportunities]}
                result_hashes[i]=hashlib.sha256(json.dumps(result_row,sort_keys=True).encode()).hexdigest()
                if len(results)<64:
                    results.append(result_row)
                if len(diagnostics)<64:
                    diagnostics.extend(asdict(d) for d in response.source_diagnostics)
            except TaskManagerError:
                status["rejected"] += 1
            except asyncio.CancelledError:
                status["cancelled"] += 1
                raise

    try:
        await asyncio.wait_for(asyncio.gather(*(one(i) for i in range(count))), timeout=30)
    finally:
        reuse_before_close={'entries':len(orchestrator.reuse.discovery.data)+len(orchestrator.reuse.extraction.data),
                            'serialized_bytes':orchestrator.reuse.discovery.retained_bytes+orchestrator.reuse.extraction.retained_bytes,
                            'inflight':len(orchestrator.reuse.flights)}
        await manager.cancel_all()
        await service.close()
    elapsed = time.monotonic()-began
    after, peak = tracemalloc.get_traced_memory()
    total_results = service.metrics.snapshot().get('source.verified',{}).get('sum',sum(len(r['titles']) for r in results))
    results.sort(key=lambda row:row['sample_index'])
    return {"name": name, "concurrency": concurrency, "status": status, "elapsed_seconds": elapsed,
            "latency": quantiles(latencies), "throughput_completed_per_second": status["completed"]/elapsed,
            "fetches": transport.calls, "result_yield": total_results,
            "api_requests_per_research": 0, "reported_tokens": "Unknown (no provider calls)",
            "memory_bytes": {"before": before, "after": after, "traced_peak": peak},
            "remaining_tasks": manager.active_task_count, "results": results,
            "result_digest":hashlib.sha256(''.join(result_hashes[k] for k in sorted(result_hashes)).encode()).hexdigest(),
            "reuse_before_close":reuse_before_close,
            "reuse_after_close":{'entries':len(orchestrator.reuse.discovery.data)+len(orchestrator.reuse.extraction.data),
                'serialized_bytes':orchestrator.reuse.discovery.retained_bytes+orchestrator.reuse.extraction.retained_bytes,
                'inflight':len(orchestrator.reuse.flights)},
            "sources": diagnostics, "metrics": service.metrics.snapshot(), "source_metrics": service.metrics.source_snapshot()}


async def provider_failover():
    settings = Settings(ai_enrichment_enabled=True, ai_max_requests_per_job=2, ai_max_requests_per_process=4)
    metrics = Metrics(True)
    manager = ProviderManager(settings, ProviderFixture("groq", True), ProviderFixture("gemini"), GlobalAIBudget())
    with metrics_scope(metrics):
        result = await manager.enrich_metadata_sequentially("synthetic fixture", [{"title": "Fixture"}],
                                                            RequestContext(category="hackathons"), remaining_deadline_seconds=15)
    await manager.close()
    return {"provider_used": result.provider_used, "requests": result.requests_made,
            "failover": result.failover_occurred, "usage": asdict(result.usage), "metrics": metrics.snapshot(), "models": metrics.models}


async def provider_retry():
    from app.ai.providers.google_gemma import GoogleGemmaProvider
    from app.ai.circuit_breaker import AICircuitBreaker
    response = SimpleNamespace(text='{"opportunities": [], "reasoning_summary": "fixture"}',
        usage_metadata=SimpleNamespace(prompt_token_count=11, candidates_token_count=7, total_token_count=18))
    sdk = SimpleNamespace(aio=SimpleNamespace(models=SimpleNamespace(generate_content=AsyncMock(
        side_effect=[RuntimeError("503 synthetic overload"), response])), aclose=AsyncMock()), close=MagicMock())
    provider = GoogleGemmaProvider(Settings(gemini_api_key="synthetic-fixture", ai_max_retries=1), client=sdk)
    metrics = Metrics(True)
    started = time.monotonic()
    with metrics_scope(metrics), patch("app.ai.providers.google_gemma.get_circuit_breaker", return_value=AICircuitBreaker()):
        await provider.extract_opportunities("fixture")
    await provider.close()
    return {"kind": "simulated SDK responses, real bounded retry delay", "elapsed_seconds": time.monotonic()-started,
            "metrics": metrics.snapshot(), "models": metrics.models}


def process_memory():
    """OS working set / peak; Unknown if the platform API is unavailable."""
    try:
        if sys.platform == "win32":
            import ctypes
            from ctypes import wintypes
            class Counters(ctypes.Structure):
                _fields_ = [("cb", wintypes.DWORD), ("PageFaultCount", wintypes.DWORD)] + [
                    (name, ctypes.c_size_t) for name in ("PeakWorkingSetSize", "WorkingSetSize", "QuotaPeakPagedPoolUsage", "QuotaPagedPoolUsage", "QuotaPeakNonPagedPoolUsage", "QuotaNonPagedPoolUsage", "PagefileUsage", "PeakPagefileUsage")]
            counters = Counters()
            counters.cb = ctypes.sizeof(counters)
            current_process = ctypes.windll.kernel32.GetCurrentProcess
            current_process.restype = wintypes.HANDLE
            memory_info = ctypes.windll.psapi.GetProcessMemoryInfo
            memory_info.argtypes = [wintypes.HANDLE, ctypes.POINTER(Counters), wintypes.DWORD]
            memory_info.restype = wintypes.BOOL
            handle = current_process()
            if not memory_info(handle, ctypes.byref(counters), counters.cb):
                return {"rss_bytes": None, "peak_rss_bytes": None}
            return {"rss_bytes": counters.WorkingSetSize, "peak_rss_bytes": counters.PeakWorkingSetSize}
        import resource
        return {"rss_bytes": None, "peak_rss_bytes": resource.getrusage(resource.RUSAGE_SELF).ru_maxrss * (1 if sys.platform == "darwin" else 1024)}
    except (OSError, AttributeError):
        return {"rss_bytes": None, "peak_rss_bytes": None}


def evidence_accuracy():
    validator = EvidenceValidator()
    correct, total, unsupported_accepted = 0, 0, 0
    cases = []
    for category, (label, subtype) in LABELS.items():
        title = f"Benchmark {label}"
        text = f"{title}: Applications open. Registration deadline: 2099-12-30. Prize pool: $1000 USD. Eligibility: Open to all."
        for adversarial in (False, True):
            item = ExtractedOpportunity(title=title, category=category, opportunity_subtype=subtype,
                official_source_url=f"https://fixtures.example/{category}", evidence_snippet=text,
                prize_pool="$999999 USD" if adversarial else "$1000 USD",
                registration_deadline="2099-12-29" if adversarial else "2099-12-30",
                eligibility="PhD students only" if adversarial else "Open to all")
            validated = validator.validate_opportunity(item, text)
            expected = ["Unknown"]*3 if adversarial else ["$1000 USD", "2099-12-30", "Open to all"]
            actual = [validated.prize_pool, validated.registration_deadline, validated.eligibility]
            correct += sum(a == b for a,b in zip(actual, expected))
            total += 3
            unsupported_accepted += sum(a != "Unknown" for a in actual) if adversarial else 0
            cases.append({"category": category, "adversarial": adversarial, "expected": expected, "actual": actual})
    now = datetime(2026, 12, 4, 12, tzinfo=timezone.utc)
    filter_cases = []
    for category, mode, kind, status, deadline, expected in [
        ("hackathons", "Hybrid", "software/hardware", "open", "2026-12-11T12:00:00+00:00", True),
        ("hackathons", "Hybrid", "software/hardware", "open", "2026-12-11T12:00:01+00:00", False),
        ("hackathons", "Hybrid", "software/hardware", "Unknown", "2026-12-05", False),
        ("hackathons", "Offline", "hardware", "open", "2026-12-05", False),
        ("competitions", "Online", "software", "open", "2026-12-05", False),
    ]:
        facts = dict(participation_mode=mode, hackathon_type=kind, application_status=status, registration_deadline=deadline)
        opp = Opportunity(title="Filter Hackathon", category=category, field_evidence={
            k: FieldEvidence(value=v, status="VERIFIED_VALUE", source_url="https://fixtures.example/event", evidence_excerpt="Official synthetic facts")
            for k,v in facts.items() if v != "Unknown"})
        actual = matches(opp, ResearchPreferences(mode="online", event_type="software", application_status="closes_soon"), now=now)
        filter_cases.append({"expected": expected, "actual": actual})
    duplicate = Opportunity(title="Duplicate Hackathon", official_source_url="https://fixtures.example/dup")
    deduped = OpportunityDeduplicator().deduplicate([duplicate, Opportunity.model_validate(duplicate.model_dump())])
    return {"field_assertions": total, "correct_field_assertions": correct,
            "field_accuracy": correct/total, "unsupported_claim_acceptance_rate": unsupported_accepted/18,
            "cases": cases, "filter_cases": filter_cases,
            "filter_mismatch_rate": sum(r["actual"] != r["expected"] for r in filter_cases)/len(filter_cases),
            "duplicate_detection": {"input": 2, "output": len(deduped), "expected": 1}}


async def benchmark():
    tracemalloc.start()
    rows = [await workload("A_single", 1, 1), await workload("B_repeated", 30, 1),
            await workload("C_equivalent_concurrent", 25, 25),
            await workload("D_mixed_categories", 12, 3, mixed=True, preferences=True),
            await workload("E_source_timeout", 3, 3, failure=True)]
    for users in (1, 10, 25, 50, 100):
        rows.append(await workload(f"F_{users}_users", users, users))
    negatives = await workload("G_closed_adversarial", 6, 3, mixed=True, closed=True)
    rows.append(negatives)
    # Actual outputs, not provider confidence, are compared with fixed labels.
    mixed = rows[3]["results"]
    tp = sum(f"Benchmark {LABELS[r['category']][0]}" in r["titles"] for r in mixed)
    fp = sum(sum(t != f"Benchmark {LABELS[r['category']][0]}" for t in r["titles"]) for r in mixed)
    fp += negatives["result_yield"]
    fn = len(mixed)-tp
    precision = tp/(tp+fp) if tp+fp else 0
    recall = tp/(tp+fn) if tp+fn else 0
    quality = {"true_positive": tp, "true_negative": 6-negatives["result_yield"], "false_positive": fp, "false_negative": fn,
               "precision": precision, "recall": recall,
               "f1": 2*precision*recall/(precision+recall) if precision+recall else 0,
               "category_mismatches": sum(any(c != r["category"] for c in r["result_categories"]) for r in mixed)}
    peak = tracemalloc.get_traced_memory()[1]
    tracemalloc.stop()
    def git(*args):
        return subprocess.check_output(["git", *args], cwd=ROOT, text=True, timeout=5).strip()
    from app.research.browser.playwright_client import PlaywrightClient
    browser = PlaywrightClient(Settings())
    blocked = await browser.fetch_page("https://fixtures.example/rendered")
    await browser.close()
    return {"schema_version": 1, "browser_probe": {"success": blocked.is_success, "error": blocked.error_code}, "kind": "offline_simulated_partial_pipeline", "fixture_version": FIXTURE_VERSION,
            "fixture_sha256": hashlib.sha256(''.join(fixture(c).raw_html for c in LABELS).encode()).hexdigest(),
            "environment": {"python": platform.python_version(), "os": platform.platform(),
                            "commit": git("rev-parse", "HEAD"), "dirty": bool(git("status", "--porcelain")),
                            "dependencies": {n: importlib.metadata.version(n) for n in ("aiohttp", "aiogram", "playwright", "pydantic")}},
            "process_memory": process_memory(), "evidence_accuracy": evidence_accuracy(),
            "configuration": {"active_limit": 3, "pending_limit": 3, "seed": 0,
                              "transports": ["fixture"], "browser": "fail_closed_not_benchmarked",
                              "provider_mode": "deterministic fixtures only", "sample_counts": "per scenario status.requested",
                              "clock": "monotonic", "unmeasured_stages": ["dns", "http", "browser", "telegram_delivery"],
                              "detail_page_enrichment": "disabled fixture transport; enrichment stage still instrumented", "memory": "tracemalloc Python heap plus OS process working set"},
            "scenarios": rows, "G_accuracy": quality, "provider_failover_fixture": await provider_failover(), "provider_retry_fixture": await provider_retry(),
            "peak_python_heap_bytes": peak,
            "limitations": ["No live network, Telegram delivery or browser rendering performance",
                            "No cost estimates; synthetic reported token metadata is not billed usage",
                            "Small fixture corpus is not production accuracy evidence"]}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=ROOT/"docs/loop-engineering/phase-23-evidence/baseline.json")
    args = parser.parse_args()
    logging.basicConfig(level=logging.CRITICAL)
    result = asyncio.run(benchmark())
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(result, indent=2)+"\n", encoding="utf-8")
    print(json.dumps({"artifact": str(args.output), "accuracy": result["G_accuracy"],
                      "scenarios": [{"name": r["name"], **r["status"], "yield": r["result_yield"]} for r in result["scenarios"]]}))


if __name__ == "__main__":
    main()
