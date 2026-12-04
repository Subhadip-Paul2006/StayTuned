from unittest.mock import AsyncMock
import pytest
from app.research.optimization import SourceObservations, compact_input
from app.sources.registry import SourceConfig
from app.config.settings import Settings
from app.research.enrichment import MetadataEnricher
from app.opportunities.schemas import Opportunity
from app.runtime.request_context import RequestContext


def test_routing_is_explainable_retains_unknown_and_browser_fallback():
    sources=[SourceConfig('dynamic','Dynamic','hackathons','https://fixtures.example/js',priority=1,access_method='JAVASCRIPT_RENDERED'),
             SourceConfig('public','Public','hackathons','https://fixtures.example/http',priority=2)]
    observations=SourceObservations()
    assert [s.id for s in observations.rank(sources,'hackathons',False)]==['public','dynamic']
    assert len(observations.rank(sources,'hackathons',True))==2
    for i in range(1000): observations.observe((f'fixture-{i}','hackathons'),success=True,useful=True,evidence=1,duration=1)
    assert len(observations.rows)==64


def test_small_sample_history_does_not_exclude_or_overrule_source_priority():
    a=SourceConfig('a','A','grants','https://fixtures.example/a')
    b=SourceConfig('b','B','grants','https://fixtures.example/b')
    history=SourceObservations()
    history.observe(('b','grants'),success=True,useful=True,evidence=1,duration=.01)
    assert [s.id for s in history.rank([a,b],'grants',True)]==['a','b']
    for _ in range(4): history.observe(('b','grants'),success=True,useful=True,evidence=1,duration=.01)
    assert [s.id for s in history.rank([a,b],'grants',True)]==['b','a']


def test_compact_input_retains_literal_event_evidence_and_bounds_input():
    text='unrelated navigation '*1000+'Known Hackathon: Registration deadline: 2099-12-31. Prize pool: $1000.'
    result=compact_input(text,[{'title':'Known Hackathon'}],500)
    assert len(result)<=500 and 'Known Hackathon' in result and '2099-12-31' in result
    assert len(result)<len(text)
    assert compact_input(text,[{'title':'unaccessed event'}],500)==''


@pytest.mark.asyncio
async def test_adaptive_summary_path_does_not_make_unusable_provider_calls():
    settings=Settings(ai_enrichment_enabled=True,adaptive_ai_enabled=True)
    enricher=MetadataEnricher(settings,fetcher=None)
    enricher.provider_manager.enrich_metadata_sequentially=AsyncMock()
    result=await enricher.enrich_opportunities([Opportunity(title='Known Hackathon')],RequestContext(category='hackathons'),15)
    assert result==(0,0)
    enricher.provider_manager.enrich_metadata_sequentially.assert_not_awaited()
    await enricher.close()


def test_groq_page_claims_require_the_actually_fetched_citation():
    from app.ai.providers.groq import GroqEnrichedOpportunity, GroqEnrichedField
    from app.ai.schemas.opportunity_output import ExtractedOpportunity
    url='https://fixtures.example/listing'
    event='https://fixtures.example/event'
    text='Known Hackathon: location Online.'
    target=ExtractedOpportunity(title='Known Hackathon',category='hackathons',official_source_url=event)
    proposed=GroqEnrichedOpportunity(title=target.title,official_source_url=event,
        location=GroqEnrichedField(value='Online',source_url='https://unaccessed.example/',evidence_excerpt=text))
    enricher=MetadataEnricher()
    assert enricher.apply_grounded_page_results([target],[proposed],text,url,provider='groq')==0
    proposed.location.source_url=url
    assert enricher.apply_grounded_page_results([target],[proposed],text,url,provider='groq')==1
    assert target.location=='Online' and target.field_evidence['location'].source_url==url


@pytest.mark.asyncio
async def test_real_transport_host_pacing_reserves_starts_without_network():
    from app.research.fetchers import PageFetcher
    fetcher=PageFetcher()
    fetcher._pacing_clock=lambda:10.
    fetcher._pace_sleep=AsyncMock()
    await fetcher._pace_host('https://fixture.example/a')
    await fetcher._pace_host('https://fixture.example/b')
    await fetcher._pace_host('https://fixture.example/c')
    assert [call.args[0] for call in fetcher._pace_sleep.await_args_list]==[1.,2.]
    await fetcher.close()
    assert not fetcher._host_next_allowed


@pytest.mark.asyncio
async def test_sources_share_one_atomic_per_job_provider_budget():
    import asyncio
    from app.research.orchestrator import ResearchOrchestrator
    from app.ai.manager import ProviderManagerResult
    pipeline=ResearchOrchestrator(Settings(ai_enabled=False))
    calls=0
    async def provider(*args,job_requests_made=0,**kwargs):
        nonlocal calls
        if job_requests_made>=1:
            return ProviderManagerResult(selection_reason='per_job_budget_reached')
        calls+=1
        await asyncio.sleep(.01)
        return ProviderManagerResult(requests_made=1)
    pipeline.enricher.provider_manager.enrich_metadata_sequentially=AsyncMock(side_effect=provider)
    state={'requests_made':0,'lock':asyncio.Lock()}
    try:
        await asyncio.gather(*(pipeline._enrich_page('text',[],RequestContext(category='hackathons'),state,10) for _ in range(3)))
        assert calls==1 and state['requests_made']==1
    finally: await pipeline.close()


@pytest.mark.asyncio
async def test_shared_cleanup_failure_does_not_abort_other_resource_cleanup():
    from app.research.orchestrator import ResearchOrchestrator
    pipeline=ResearchOrchestrator(Settings(ai_enabled=False))
    pipeline.reuse.close=AsyncMock(side_effect=RuntimeError('controlled cleanup failure'))
    resources=[pipeline.ai,pipeline.fetcher,pipeline.enricher,pipeline.search_provider]
    for owner in resources:
        owner.close=AsyncMock()
    with pytest.raises(RuntimeError,match='Shared discovery cleanup incomplete'):
        await pipeline.close()
    for owner in resources:
        owner.close.assert_awaited_once()
