"""ProviderManager latency/timeout fixtures, no SDK/API credentials or requests."""
import argparse
import asyncio
import json
from pathlib import Path
import sys
import time

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from scripts.benchmark_research import ProviderFixture, quantiles
from app.ai.manager import ProviderManager
from app.ai.budget import GlobalAIBudget
from app.ai.providers.base import ProviderEnrichmentResponse,ProviderError,ProviderErrorCategory
from app.config.settings import Settings
from app.runtime.metrics import Metrics,metrics_scope,provider_attempt
from app.runtime.request_context import RequestContext


class LatencyFixture(ProviderFixture):
    def __init__(self,delay,timeout=False):
        super().__init__('gemini')
        self.delay,self.timeout=delay,timeout
    async def enrich_metadata(self,*args,**kwargs):
        with provider_attempt('gemini'):
            try:
                async with asyncio.timeout(.02 if self.timeout else 2):
                    await asyncio.sleep(self.delay)
            except TimeoutError as err:
                raise ProviderError('Synthetic provider timeout',provider='gemini',category=ProviderErrorCategory.TIMEOUT) from err
            return ProviderEnrichmentResponse('gemini') # usage genuinely unavailable


async def run():
    rows=[]
    for delay,timeout,count in ((.01,False,20),(.1,False,20),(1.,False,4),(.1,True,20)):
        settings=Settings(ai_enrichment_enabled=True,ai_primary_provider='gemini',ai_fallback_provider='groq',
            ai_max_requests_per_job=1,ai_max_requests_per_process=1000)
        manager=ProviderManager(settings,ProviderFixture('groq',True),LatencyFixture(delay,timeout),GlobalAIBudget())
        metrics=Metrics(True)
        latencies=[];requests=[]
        try:
            for i in range(count):
                began=time.monotonic()
                with metrics_scope(metrics):
                    result=await manager.enrich_metadata_sequentially('Synthetic public evidence',[{'title':'Fixture'}],
                        RequestContext(category='grants'),remaining_deadline_seconds=5)
                latencies.append(time.monotonic()-began)
                requests.append(result.requests_made)
        finally:
            await manager.close()
        rows.append({'delay_seconds':delay,'injected_timeout':timeout,'samples':count,
            'latency':quantiles(latencies),'requests_per_job':requests,'metrics':metrics.snapshot(),
            'tokens':'Unknown','billed_cost':'Unknown','scope':'ProviderManager fixture only; no opportunity/evidence acceptance claim'})
    return {'kind':'Simulated provider latency and timeout, no live API calls','cases':rows}


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output',type=Path,required=True)
    args=parser.parse_args()
    import logging
    logging.basicConfig(level=logging.CRITICAL)
    args.output.write_text(json.dumps(asyncio.run(run()),indent=2)+'\n',encoding='utf-8')
    print('Provider latency and bounded timeout fixtures saved; live calls0')
