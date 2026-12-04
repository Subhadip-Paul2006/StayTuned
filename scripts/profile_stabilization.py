"""Comparable metrics/heap instrumentation profiles; inclusive times overlap."""
import argparse
import asyncio
import cProfile
import json
from pathlib import Path
import pstats
import sys
import tracemalloc

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from scripts.benchmark_research import workload


async def run():
    rows=[]
    await workload('warm_imports',1,1,optimize=True,metrics_enabled=False)
    for heap in (False,True):
        for metrics in (False,True):
            if heap:tracemalloc.start()
            profile=cProfile.Profile()
            profile.enable()
            results=[await workload('profile',25,25,optimize=True,metrics_enabled=metrics) for _ in range(4)]
            profile.disable()
            stats=pstats.Stats(profile).stats
            selected=[{'function':str(k),'calls':v[1],'own_seconds':v[2],'inclusive_seconds':v[3]}
                for k,v in stats.items() if any(part in str(k) for part in (
                    'admission','_run_with_semaphore','reuse.py','json','model_validate','hashlib',
                    '_discovery_key','structured_evidence','freshness','dedup','filters','preferences','metrics.py'))]
            rows.append({'heap':heap,'metrics':metrics,'batch_p50_seconds':[r['latency']['p50_seconds'] for r in results],
                'fetches':[r['fetches'] for r in results],'profile':sorted(selected,key=lambda r:r['inclusive_seconds'],reverse=True)})
            if heap:tracemalloc.stop()
    return {'kind':'cProfile instrumented CPU execution, not production wall latency; inclusive stages overlap',
        'registry_lock':'No registry lock exists; synchronous event-loop admission is atomic between awaits',
        'waiter_notification':'Scheduling included in reuse await/end-to-end timings; not a separate OS notification primitive',
        'source_pacing':'Fake transports do not exercise real pacing; reservation/redirect timing covered by controlled tests',
        'rows':rows}


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output',type=Path,required=True)
    args=parser.parse_args()
    import logging
    logging.basicConfig(level=logging.CRITICAL)
    args.output.write_text(json.dumps(asyncio.run(run()),indent=2)+'\n',encoding='utf-8')
