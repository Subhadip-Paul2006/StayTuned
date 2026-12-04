import asyncio
from datetime import datetime, timedelta, timezone
import json
from unittest.mock import AsyncMock
import pytest
from scripts.benchmark_research import Registry, Transport, fixture
from scripts.benchmark_optimization import provider_workload
from app.config.settings import Settings
from app.research.orchestrator import ResearchOrchestrator
from app.research.enrichment import MetadataEnricher
from app.runtime.request_context import RequestContext
from app.sources.registry import SourceConfig
from app.opportunities.preferences import ResearchPreferences
from app.platforms.common.response_models import JobStatus, SourceOutcome


class MultipleSources(Registry):
    def get_sources_for_request(self,context=None,category=None,**kwargs):
        return [SourceConfig(id=f'fixture_{i}',name=f'Fixture {i}',category='hackathons',
            url=f'https://fixtures.example/hackathons/{i}',supported_categories=['hackathons'],
            opportunity_subtype='online_hackathon',priority=1,rate_limit_delay_seconds=0) for i in range(3)]


async def budget_workload(strategy, unknown_first=False, failed_second=False, minimum_coverage=1):
    settings=Settings(ai_enabled=False,public_cache_enabled=True,source_routing_enabled=True,
        adaptive_ai_enabled=True,research_strategy=strategy,research_verified_result_target=1,
        research_min_source_coverage=minimum_coverage,research_max_concurrent_sources=2)
    fetcher=Transport()
    original=fetcher.fetch
    async def fetch(url,**kwargs):
        if failed_second and url.endswith('/1'):
            from app.research.browser import FetchedPage
            fetcher.calls+=1
            return FetchedPage(url=url,is_success=False,status_code=500,error_code='HTTP_500')
        if not url.endswith('/0'): await asyncio.sleep(.10)
        page=await original(url,**kwargs)
        if unknown_first and url.endswith('/0'):
            page.text=page.text.replace('Applications open','Applications status not disclosed')
            page.raw_html=page.raw_html.replace('Applications open','Applications status not disclosed')
        return page
    fetcher.fetch=fetch
    pipeline=ResearchOrchestrator(settings,source_registry=MultipleSources(),fetcher=fetcher,
                                 enricher=MetadataEnricher(settings,fetcher=None))
    started=asyncio.get_running_loop().time()
    try:
        response=await pipeline.execute_research(RequestContext(category='hackathons'))
        return response,asyncio.get_running_loop().time()-started,fetcher.calls
    finally: await pipeline.close()


@pytest.mark.asyncio
async def test_standard_budget_counts_verified_results_and_reports_partial():
    partial, elapsed, calls=await budget_workload('standard')
    full, full_elapsed, full_calls=await budget_workload('deep')
    assert partial.total_count==full.total_count==1
    assert partial.status==JobStatus.PARTIAL.value
    assert full.status==JobStatus.COMPLETED.value
    assert any(d.outcome==SourceOutcome.BUDGET_LIMITED.value for d in partial.source_diagnostics)
    assert not any('time limit' in w for w in partial.warnings)
    assert elapsed<full_elapsed and calls<full_calls


@pytest.mark.asyncio
async def test_unknown_status_does_not_satisfy_the_result_budget():
    response, elapsed, calls=await budget_workload('standard',unknown_first=True)
    assert calls>=2 and elapsed>=.09
    assert response.total_count==1


@pytest.mark.asyncio
async def test_failed_sources_do_not_satisfy_minimum_useful_coverage():
    response,elapsed,calls=await budget_workload('standard',failed_second=True,minimum_coverage=2)
    assert calls==3 and elapsed>=.09
    assert response.total_count==1 and response.status==JobStatus.COMPLETED.value


@pytest.mark.asyncio
async def test_all_hackathon_preference_combinations_share_safe_discovery():
    settings=Settings(ai_enabled=False,adaptive_ai_enabled=True)
    transport=Transport()
    original=transport.fetch
    async def fetch(url,**kwargs):
        page=await original(url,**kwargs)
        node={'@type':'Event','name':'Benchmark Online Hackathon',
              'url':'https://fixtures.example/hackathons/event',
              'eventAttendanceMode':'https://schema.org/MixedEventAttendanceMode',
              'description':f'Benchmark Online Hackathon: Applications open. Hybrid software/hardware hackathon. Registration deadline: {(datetime.now(timezone.utc)+timedelta(days=3)).date().isoformat()}.'}
        page.text=node['description']
        page.raw_html='<script type="application/ld+json">'+json.dumps(node)+'</script>'
        return page
    transport.fetch=fetch
    pipeline=ResearchOrchestrator(settings,source_registry=Registry(),fetcher=transport,
        enricher=MetadataEnricher(settings,fetcher=None))
    try:
        for mode in ('any','online','offline'):
            for status in ('open','closes_soon'):
                for kind in ('any','software','hardware'):
                    response=await pipeline.execute_research(RequestContext(category='hackathons',
                        preferences=ResearchPreferences(mode=mode,application_status=status,event_type=kind)))
                    assert response.total_count==1,(mode,status,kind)
        assert transport.calls==1
    finally: await pipeline.close()


@pytest.mark.asyncio
async def test_reused_ai_fields_remain_grounded_and_calls_are_measured():
    cold=await provider_workload(False,25)
    reused=await provider_workload(True,25)
    assert cold['results']==reused['results']
    assert cold['provider_attempts']==10 and reused['provider_attempts']==1
    assert all(row['evidence']==['VERIFIED_VALUE'] for row in reused['results'])


@pytest.mark.asyncio
async def test_unchanged_freshly_fetched_content_reuses_validated_ai_evidence():
    refreshed=await provider_workload(True,25,refresh_same_content=True)
    assert refreshed['fetches']==10
    assert refreshed['provider_attempts']==1
    assert all(row['evidence']==['VERIFIED_VALUE'] for row in refreshed['results'])
