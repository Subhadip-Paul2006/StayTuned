"""Comparable offline Phase 24/25 workloads; never invokes live AI or sources."""
from __future__ import annotations
import argparse
import asyncio
from dataclasses import asdict
import json
from pathlib import Path
import sys
import tracemalloc
import hashlib
import platform
import importlib.metadata
import subprocess
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from scripts.benchmark_research import workload, Registry, Transport, ProviderFixture, fixture, evidence_accuracy, process_memory
from app.ai.manager import ProviderManager
from app.ai.budget import GlobalAIBudget
from app.ai.providers.base import ProviderEnrichmentResponse, ProviderUsage
from app.ai.schemas.opportunity_output import ExtractedOpportunity
from app.config.settings import Settings
from app.research.enrichment import MetadataEnricher
from app.research.orchestrator import ResearchOrchestrator
from app.services.research_service import ResearchService
from app.runtime.request_context import RequestContext
from app.runtime.metrics import provider_attempt, provider_usage, provider_model


class GroundedProvider(ProviderFixture):
    async def enrich_metadata(self, text, candidates, **kwargs):
        provider_model('gemini','fixture/grounded')
        with provider_attempt('gemini'):
            usage=ProviderUsage(50,20,70,True)
            provider_usage('gemini',usage)
            page=fixture('hackathons')
            return ProviderEnrichmentResponse('gemini',usage=usage,items=[ExtractedOpportunity(
                title='Benchmark Online Hackathon',category='hackathons',
                official_source_url='https://fixtures.example/hackathons/event',
                evidence_snippet=page.text, participation_mode='Online',participation_fee='Free',
                registration_deadline='2099-12-31', location='Online',prize_pool='$1000 USD',eligibility='Open to all')])


async def provider_workload(enabled, phase, refresh_same_content=False):
    settings=Settings(public_cache_enabled=enabled,metrics_enabled=True,ai_enabled=True,
                      ai_enrichment_enabled=True,ai_primary_provider='gemini',ai_fallback_provider='groq',
                      ai_max_requests_per_job=1,ai_max_requests_per_process=100,
                      adaptive_ai_enabled=phase>=25)
    fetcher=Transport()
    pm=ProviderManager(settings,ProviderFixture('groq',True),GroundedProvider('gemini'),GlobalAIBudget())
    enricher=MetadataEnricher(settings,fetcher=None,provider_manager=pm)
    service=ResearchService(settings,ResearchOrchestrator(settings,source_registry=Registry(),fetcher=fetcher,enricher=enricher))
    results=[]
    try:
        for i in range(10):
            if refresh_same_content:
                service.orchestrator.reuse.discovery.clear()
            response=await service.execute_research(RequestContext(category='hackathons'))
            results.append({'titles':[o.title for o in response.opportunities],
                            'eligibility':[o.eligibility for o in response.opportunities],
                            'evidence':[o.field_evidence.get('eligibility').status if o.field_evidence.get('eligibility') else None for o in response.opportunities]})
        metrics=service.metrics.snapshot()
        return {'kind':'synthetic response usage, not billed tokens', 'requests':10,'fetches':fetcher.calls,
                'provider_attempts':metrics.get('provider.gemini.attempt',{}).get('count',0),
                'reported_input_tokens':metrics.get('provider.gemini.input_tokens',{}).get('sum'),
                'reported_output_tokens':metrics.get('provider.gemini.output_tokens',{}).get('sum'),
                'results':results,'metrics':metrics}
    finally: await service.close()


async def run(phase):
    tracemalloc.start()
    rows=[]
    cases=[('A_single',1,1,{}),('B_repeated',30,1,{}),('C_equivalent_concurrent',25,25,{}),
           ('D_mixed',12,3,{'mixed':True,'preferences':True}),('E_failures',3,3,{'failure':True}),
           ('G_closed',6,3,{'mixed':True,'closed':True})]
    cases += [(f'F_{users}_users',users,users,{}) for users in (1,10,25,50,100)]
    cases += [('retention_300',300,1,{})]
    for name,count,concurrency,opts in cases:
        before=await workload(name,count,concurrency,optimize=False,**opts)
        after=await workload(name,count,concurrency,optimize=True,optimization_phase=phase,**opts)
        rows.append({'scenario':name,'before':before,'after':after,
                     'counts_equal':before['status']==after['status'],
                     'results_equal':before['results']==after['results'] and before['result_digest']==after['result_digest'],
                     'fetches_avoided':before['fetches']-after['fetches'],
                     'extractions_avoided':before['metrics'].get('stage.extraction.seconds',{}).get('count',0)-after['metrics'].get('stage.extraction.seconds',{}).get('count',0)})
    tracemalloc.stop()
    before=await provider_workload(False,23)
    after=await provider_workload(True,phase)
    return {'phase':phase,'kind':'offline simulated partial pipeline','fixture_version':'phase23-v1 unchanged labels',
            'environment':{'python':platform.python_version(),'os':platform.platform(),
                'dependencies':{name:importlib.metadata.version(name) for name in ('aiohttp','aiogram','playwright','pydantic')},
                'commit':subprocess.check_output(['git','rev-parse','HEAD'],cwd=ROOT,text=True,timeout=5).strip(),
                'dirty':bool(subprocess.check_output(['git','status','--porcelain'],cwd=ROOT,text=True,timeout=5).strip())},
            'implementation_sha256':hashlib.sha256(b''.join(str(path.relative_to(ROOT)).encode()+b'\0'+path.read_bytes()
                for path in sorted((ROOT/'app').rglob('*')) if path.suffix in ('.py','.yaml'))).hexdigest(),
            'baseline':'phase-23-evidence/baseline.json','admission':{'active':3,'pending':3},
            'cases':rows,'provider_fixture':{'before':before,'after':after,'results_equal':before['results']==after['results']},
            'fingerprint_provider_fixture':await provider_workload(True,phase,refresh_same_content=True),
            'evidence_accuracy':evidence_accuracy(),'process_memory':process_memory(),
            'limits':['No live billing saving claim','No live browser/DNS/HTTP/Telegram timing','Small fixed corpus; not production accuracy']}


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--phase',type=int,choices=(24,25),required=True)
    parser.add_argument('--output',type=Path,required=True)
    args=parser.parse_args()
    import logging
    logging.basicConfig(level=logging.CRITICAL)
    data=asyncio.run(run(args.phase))
    args.output.parent.mkdir(parents=True,exist_ok=True)
    args.output.write_text(json.dumps(data,indent=2)+'\n',encoding='utf-8')
    print(json.dumps({'phase':args.phase,'all_counts_equal':all(r['counts_equal'] for r in data['cases']),
                      'all_results_equal':all(r['results_equal'] for r in data['cases']),
                      'provider_results_equal':data['provider_fixture']['results_equal'],
                      'provider_before':data['provider_fixture']['before']['provider_attempts'],
                      'provider_after':data['provider_fixture']['after']['provider_attempts']}))


if __name__=='__main__': main()
