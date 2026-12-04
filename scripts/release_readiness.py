"""Local readiness inventory, with explicit optional two-source public HTTP check."""
import argparse
import asyncio
import importlib.metadata
import importlib.util
import json
from pathlib import Path
import platform
import subprocess
import sys
from zoneinfo import ZoneInfo

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from app.config.settings import Settings
from app.sources.registry import SourceRegistry
from app.research.fetchers import PageFetcher
from app.research.browser.playwright_client import has_enforced_browser_isolation


async def controlled_startup():
    from app.main import ApplicationRuntime
    settings=Settings(telegram_bot_token=None,ai_enabled=False,ai_enrichment_enabled=False,
        tavily_search_enabled=False,playwright_fallback_enabled=False)
    settings.validate()
    runtime=ApplicationRuntime(settings)
    await runtime.start()
    await runtime.stop()
    return {'kind':'No-polling controlled startup/shutdown; no live Telegram acceptance',
        'active_tasks':runtime.task_manager.active_task_count,
        'maintenance_closed':runtime._maintenance_task is None,
        'admission_closed':runtime.task_manager.closing}


async def public_http():
    settings=Settings(ai_enabled=False,ai_enrichment_enabled=False,tavily_search_enabled=False,
        playwright_fallback_enabled=False,research_request_timeout_seconds=6)
    fetcher=PageFetcher(settings)
    rows=[]
    try:
        for url in ('https://devfolio.co/hackathons','https://unstop.com/hackathons'):
            if not SourceRegistry().is_url_allowed_for_auto_fetch(url):
                rows.append({'url':url,'status':'Restricted'})
                continue
            try:
                async with asyncio.timeout(8):
                    page=await fetcher.fetch(url,access_method='PUBLIC_HTML',timeout_seconds=6)
                rows.append({'url':url,'kind':'Bounded live public HTTP transport only; not open-opportunity acceptance',
                    'success':page.is_success,'status_code':page.status_code,
                    'error_code':page.error_code,'body_bytes':len((page.raw_html or page.text).encode()),
                    'engine':page.engine_used})
            except Exception as exc:
                rows.append({'url':url,'success':False,'error_type':type(exc).__name__})
    finally:
        await fetcher.close()
    return rows


def catalog_matrix():
    rows=[]
    for source in SourceRegistry().load_all_sources():
        browser=source.access_method=='PLAYWRIGHT_PUBLIC' or source.parser_type=='javascript_rendered'
        rows.append({'source_id':source.id,'url':source.url,'categories':source.supported_categories,
            'access_policy':source.access_method,'robots_terms_catalog_claim':source.robots_tos_status,
            'auth_required':source.auth_required,'can_auto_fetch':source.can_auto_fetch,
            'supported_transport':'blocked native browser' if browser else 'owned resolver-pinned HTTP' if source.can_auto_fetch else 'none',
            'parser':source.parser_type,'parser_availability':'generic JSON-LD and registered adapters; source-specific success unverified here',
            'evidence_capability':'Requires matching event/field access receipts; not guaranteed by catalog membership',
            'freshness':'Current open evidence required; deadline alone insufficient',
            'browser_dependency':browser,'catalog_health':source.health_status,
            'catalog_last_verified_claim':source.last_verified_at,
            'classification':'Restricted' if not source.can_auto_fetch else 'Browser dependent' if browser else 'Unknown',
            'last_verified_status':'Not individually exercised in this inventory'})
    return rows


async def run(live=False):
    p=subprocess.run([sys.executable,'-m','pip','check'],capture_output=True,text=True,timeout=30)
    versions={name:importlib.metadata.version(name) for name in ('aiogram','aiohttp','playwright','pydantic','google-genai','tzdata')}
    profiles={}
    for name,settings in [('conservative',Settings(ai_enabled=False,ai_enrichment_enabled=False,tavily_search_enabled=False,playwright_fallback_enabled=False)),
                          ('offline',Settings(ai_enabled=False,ai_enrichment_enabled=False,tavily_search_enabled=False,groq_max_enrichment_items_per_job=0))]:
        settings.validate()
        profiles[name]='VALID; no owner .env modification'
    return {'python':platform.python_version(),'platform':platform.platform(),'dependencies':versions,
        'pip_check':{'exit_code':p.returncode,'stdout':p.stdout,'stderr':p.stderr},
        'timezone':{'Asia/Kolkata':str(ZoneInfo('Asia/Kolkata')),'UTC':str(ZoneInfo('UTC'))},
        'profiles':profiles,'controlled_runtime':await controlled_startup(),
        'browser_isolation':{'available':has_enforced_browser_isolation(),'status':'BLOCKED; inherited unchanged Phase24 capability evidence; no privileged provisioning'},
        'vulnerability_scan':{'status':'NOT_RUN','scanner_installed':importlib.util.find_spec('pip_audit') is not None,
                              'reason':'No vulnerability scanner/database audit executed; pip check is compatibility only'},
        'linux_execution':'NOT_RUN: missing provisioned Linux application/browser runtime',
        'catalog':catalog_matrix(),'public_http':await public_http() if live else 'NOT_RUN',
        'telegram_live':'NOT_RUN','provider_live':'NOT_RUN: no authorized live AI budget','hook_trust':'NOT_RUN: interactive owner review'}


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output',type=Path,required=True)
    parser.add_argument('--public-http',action='store_true')
    args=parser.parse_args()
    import logging
    logging.basicConfig(level=logging.CRITICAL)
    result=asyncio.run(run(args.public_http))
    args.output.parent.mkdir(parents=True,exist_ok=True)
    args.output.write_text(json.dumps(result,indent=2)+'\n',encoding='utf-8')
    print('pip check',result['pip_check']['exit_code'],'catalog',len(result['catalog']),'browser BLOCKED')
