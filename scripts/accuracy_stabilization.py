"""Evaluate independent Phase26 labels through actual deterministic discovery."""
import asyncio
import argparse
import json
from pathlib import Path
import sys
from unittest.mock import AsyncMock

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from scripts.benchmark_research import Registry, evidence_accuracy
from app.config.settings import Settings
from app.research.browser import FetchedPage
from app.research.enrichment import MetadataEnricher
from app.research.orchestrator import ResearchOrchestrator
from app.runtime.request_context import RequestContext
from app.opportunities.preferences import ResearchPreferences

LABELS=json.loads((ROOT/'tests/fixtures/phase26_accuracy.json').read_text(encoding='utf-8'))['labels']


async def evaluate(row):
    title=row['title']
    text=title+'. '+row['description']
    node={'@type':'Event','name':title,'url':f"https://fixtures.example/{row['category']}/event",
          'description':text,'eventAttendanceMode':'https://schema.org/MixedEventAttendanceMode'}
    if row['case']=='cancelled':
        node['eventStatus']='https://schema.org/EventCancelled'
    if row['case']=='wrong_category':
        node['@type']='Grant' if row['category']=='hackathons' else 'Hackathon'
    if row['case']=='unrelated':
        node['name']='Unrelated Event'
        node['url']='https://fixtures.example/another/event'
        text=title+'. See organizer for current status.'
        node['description']=node['name']+'. '+row['description']
        # The target has a node but no claims; an unrelated node must not lend it facts.
        target={'@type':'Event','name':title,'url':f"https://fixtures.example/{row['category']}/event",'description':text}
        document={'@graph':[target,node]}
    else:
        document=node
    html=f'<html><body>{text}<script type="application/ld+json">{json.dumps(document)}</script></body></html>'
    fetcher=AsyncMock()
    fetcher.fetch.return_value=FetchedPage(url=f"https://fixtures.example/{row['category']}",text=text,raw_html=html,is_success=True,status_code=200)
    settings=Settings(ai_enabled=False,ai_enrichment_enabled=False,tavily_search_enabled=False,groq_max_enrichment_items_per_job=0)
    pipeline=ResearchOrchestrator(settings,source_registry=Registry(),fetcher=fetcher,
        enricher=MetadataEnricher(settings,fetcher=None))
    try:
        response=await pipeline.execute_research(RequestContext(category=row['category'],
            preferences=ResearchPreferences() if row['category']=='hackathons' else None))
        targets=[o for o in response.opportunities if o.title==title]
        return {'id':row['id'],'expected':row['expected_match'],'actual':bool(targets),
            'category_mismatch':any(o.category!=row['category'] for o in response.opportunities),
            'status':response.status,'returned_titles':[o.title for o in response.opportunities],
            'expected_reason':row['reason'],'expected_eligibility':row['expected_eligibility'],
            'actual_eligibility':targets[0].eligibility if targets else 'Unknown',
            'confirmed_field_count':sum(e.status=='VERIFIED_VALUE' for o in targets for e in o.field_evidence.values())}
    finally:
        await pipeline.close()


async def run():
    rows=[await evaluate(row) for row in LABELS]
    tp=sum(r['actual'] and r['expected'] for r in rows)
    fp=sum(r['actual'] and not r['expected'] for r in rows)
    fn=sum(not r['actual'] and r['expected'] for r in rows)
    tn=len(rows)-tp-fp-fn
    precision=tp/(tp+fp) if tp+fp else None
    recall=tp/(tp+fn) if tp+fn else None
    return {'kind':'Independent hand-authored synthetic labels; not production accuracy',
        'expanded':{'tp':tp,'tn':tn,'fp':fp,'fn':fn,'precision':precision,'recall':recall,
            'f1':2*precision*recall/(precision+recall) if precision and recall else 0,
            'category_mismatch':sum(r['category_mismatch'] for r in rows),'cases':rows},
        'original_field_claim_filter_corpus':evidence_accuracy()}


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output',type=Path,required=True)
    args=parser.parse_args()
    import logging
    logging.basicConfig(level=logging.CRITICAL)
    result=asyncio.run(run())
    args.output.write_text(json.dumps(result,indent=2)+'\n',encoding='utf-8')
    print({k:v for k,v in result['expanded'].items() if k!='cases'})
