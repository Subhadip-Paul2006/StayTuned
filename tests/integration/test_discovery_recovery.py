import asyncio
import json
from unittest.mock import AsyncMock
import pytest
from scripts.benchmark_research import Registry, Transport, fixture, evidence_accuracy
from app.config.settings import Settings
from app.research.enrichment import MetadataEnricher
from app.research.orchestrator import ResearchOrchestrator
from app.runtime.request_context import RequestContext
from app.opportunities.preferences import ResearchPreferences, verified_value
from app.opportunities.schemas import Opportunity
from app.research.extractors.structured_evidence import ground_structured_fields, reference_valid


def make_pipeline():
    settings=Settings(ai_enabled=False,public_cache_enabled=True)
    fetcher=Transport()
    pipeline=ResearchOrchestrator(settings,source_registry=Registry(),fetcher=fetcher,
                                  enricher=MetadataEnricher(settings,fetcher=None))
    return pipeline,fetcher


@pytest.mark.asyncio
async def test_public_discovery_shared_across_users_but_preferences_are_independent():
    pipeline,fetcher=make_pipeline()
    try:
        contexts=[RequestContext(category='hackathons',user_id=str(i),preferences=ResearchPreferences(mode=mode))
                  for i,mode in enumerate(('online','offline','online'))]
        responses=await asyncio.gather(*(pipeline.execute_research(c) for c in contexts))
        assert [r.total_count for r in responses]==[1,0,1]
        assert fetcher.calls==1
        responses[0].opportunities[0].field_evidence.clear()
        result=await pipeline.execute_research(RequestContext(category='hackathons',preferences=ResearchPreferences()))
        assert result.total_count==1 and result.opportunities[0].field_evidence
        assert fetcher.calls==1
    finally: await pipeline.close()
    assert not pipeline.reuse.flights and pipeline.reuse.discovery.retained_bytes==0


@pytest.mark.asyncio
async def test_policy_category_custom_and_fingerprint_boundaries(monkeypatch):
    pipeline,fetcher=make_pipeline()
    try:
        await pipeline.execute_research(RequestContext(category='hackathons'))
        await pipeline.execute_research(RequestContext(category='grants'))
        assert fetcher.calls==2
        pipeline.reuse.discovery.clear() # expired source response, same fresh bytes
        before=pipeline.deterministic_extractor.extract
        pipeline.deterministic_extractor.extract=lambda *a,**kw:pytest.fail('fingerprint should reuse compatible deterministic extraction')
        assert (await pipeline.execute_research(RequestContext(category='hackathons'))).total_count==1
        assert fetcher.calls==3
        pipeline.deterministic_extractor.extract=before
        monkeypatch.setattr(pipeline.registry,'is_url_allowed_for_auto_fetch',lambda url:False)
        # Lookup is denied; no shared entry is returned, even if warm.
        assert pipeline._discovery_key(Registry().get_source_by_id('fixture_hackathons'),RequestContext(category='hackathons')) is None
        assert (await pipeline.execute_research(RequestContext(category='hackathons'))).total_count==0
        assert fetcher.calls==3
        assert pipeline._discovery_key(Registry().get_source_by_id('fixture_hackathons'),RequestContext(category='hackathons',custom_urls=['https://private.example/'])) is None
    finally: await pipeline.close()


def test_structured_provenance_exact_event_and_adversarial_objects():
    page=fixture('hackathons')
    title='Benchmark Online Hackathon'
    target=Opportunity(title=title,official_source_url='https://fixtures.example/hackathons/event')
    ground_structured_fields(target,page)
    assert verified_value(target,'application_status')=='open'
    evidence=target.field_evidence['application_status']
    assert reference_valid(evidence,title,target.official_source_url,'application_status',page.raw_html)
    assert not reference_valid(evidence,'Other Event',target.official_source_url,'application_status',page.raw_html)
    assert not reference_valid(evidence,title,target.official_source_url,'application_status','unaccessed document')
    changed=page.raw_html.replace('Applications open','Applications closed')
    assert not reference_valid(evidence,title,target.official_source_url,'application_status',changed)
    # Scheduled event/offer availability/future event date do not prove open registration.
    node={'@type':'Event','name':title,'url':target.official_source_url,'eventStatus':'https://schema.org/EventScheduled',
          'startDate':'2099-12-31','offers':{'availability':'https://schema.org/InStock','validThrough':'2099-12-31'}}
    page.raw_html='<script type="application/ld+json">'+json.dumps(node)+'</script>'
    other=Opportunity(title=title,official_source_url=target.official_source_url)
    ground_structured_fields(other,page)
    assert verified_value(other,'application_status') is None
    assert verified_value(other,'registration_deadline') is None
    assert evidence_accuracy()['unsupported_claim_acceptance_rate']==0


@pytest.mark.asyncio
async def test_cached_opportunities_are_reevaluated_against_current_time(monkeypatch):
    from datetime import datetime, timezone
    import app.freshness.checker as checker
    pipeline,fetcher=make_pipeline()
    try:
        assert (await pipeline.execute_research(RequestContext(category='hackathons'))).total_count==1
        import app.utils.dates as dates
        monkeypatch.setattr(checker,'get_current_time',lambda zone:datetime(2100,1,1,tzinfo=timezone.utc))
        monkeypatch.setattr(dates,'get_current_time',lambda zone:datetime(2100,1,1,tzinfo=timezone.utc))
        assert (await pipeline.execute_research(RequestContext(category='hackathons'))).total_count==0
        assert fetcher.calls==1
    finally: await pipeline.close()


@pytest.mark.asyncio
async def test_changed_content_and_configuration_do_not_reuse_extraction():
    from unittest.mock import MagicMock
    pipeline,fetcher=make_pipeline()
    try:
        await pipeline.execute_research(RequestContext(category='hackathons'))
        pipeline.reuse.discovery.clear()
        original=fetcher.fetch
        async def changed(url,**kwargs):
            page=await original(url,**kwargs)
            page.text=page.text.replace('$1000','$2000')
            page.raw_html=page.raw_html.replace('$1000','$2000')
            return page
        fetcher.fetch=changed
        spy=MagicMock(wraps=pipeline.deterministic_extractor.extract)
        pipeline.deterministic_extractor.extract=spy
        await pipeline.execute_research(RequestContext(category='hackathons'))
        assert spy.call_count==1 and fetcher.calls==2
        pipeline.settings.ai_model='different-model'
        await pipeline.execute_research(RequestContext(category='hackathons'))
        assert spy.call_count==2 and fetcher.calls==3
    finally: await pipeline.close()


def test_structured_registration_differs_from_event_availability_and_future_start():
    from datetime import datetime, timedelta, timezone
    from app.opportunities.preferences import matches
    title='Benchmark Online Hackathon'
    page=fixture('hackathons')
    node={'@type':'Event','name':title,'url':'https://fixtures.example/hackathons/event',
          'description':'Applications open on 2099-01-01.'}
    def ground(values):
        page.raw_html='<script type="application/ld+json">'+json.dumps(values)+'</script>'
        opp=Opportunity(title=title,official_source_url=node['url'])
        ground_structured_fields(opp,page)
        return opp
    assert verified_value(ground(node),'application_status') is None
    assert verified_value(ground(node),'registration_start_date')=='2099-01-01'
    from app.freshness.checker import FreshnessChecker
    past=dict(node,description='Applications open until 2020-01-01.')
    expired=ground(past)
    assert verified_value(expired,'registration_deadline')=='2020-01-01'
    assert not FreshnessChecker().evaluate_opportunity(expired).is_verified_open
    node.update(registrationStatus='open',registrationStartDate=(datetime.now(timezone.utc)+timedelta(days=3)).isoformat())
    assert not matches(ground(node),ResearchPreferences())
    node.update(eventStatus='https://schema.org/EventCancelled')
    cancelled=ground(node)
    assert verified_value(cancelled,'application_status') is None
    assert verified_value(cancelled,'event_availability')=='cancelled'
    assert not matches(cancelled,ResearchPreferences())
    # Duplicate structured records cannot leave an open claim overriding a
    # separately verified cancellation for the identical event.
    open_node=dict(node,eventStatus='https://schema.org/EventScheduled',description='Applications open.')
    open_node.pop('registrationStartDate',None)
    combined=ground({'@graph':[open_node,node]})
    assert not matches(combined,ResearchPreferences())


def test_structured_reference_cannot_claim_an_unaccessed_citation():
    from app.ai.schemas.opportunity_output import ExtractedOpportunity
    from app.ai.validators.evidence_validator import EvidenceValidator
    page=fixture('hackathons')
    target=Opportunity(title='Benchmark Online Hackathon',official_source_url='https://fixtures.example/hackathons/event')
    ground_structured_fields(target,page)
    target.field_evidence['application_status'].source_url='https://unaccessed.example/'
    item=ExtractedOpportunity(title=target.title,category='hackathons',official_source_url=target.official_source_url,
                              field_evidence=target.field_evidence)
    validated=EvidenceValidator().validate_opportunity(item,page.text+page.raw_html,accessed_source_url=page.url)
    assert 'application_status' not in validated.field_evidence


@pytest.mark.asyncio
async def test_explicit_empty_is_reused_but_unsupported_extraction_is_not():
    from app.research.browser import FetchedPage
    for text,expected_fetches in [('No upcoming hackathons found.',1),('Hackathon news archive.',2)]:
        pipeline,fetcher=make_pipeline()
        calls=0
        async def fetch(url,**kwargs):
            nonlocal calls
            calls+=1
            return FetchedPage(url=url,is_success=True,status_code=200,text=text,raw_html='<p>'+text+'</p>')
        fetcher.fetch=fetch
        try:
            for _ in range(2):
                assert (await pipeline.execute_research(RequestContext(category='hackathons'))).total_count==0
            assert calls==expected_fetches
        finally: await pipeline.close()
