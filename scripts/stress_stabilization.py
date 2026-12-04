"""Bounded 1000-request soak and admission comparisons; synthetic transports."""
import argparse
import asyncio
import json
from pathlib import Path
import sys
import tracemalloc

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
import scripts.benchmark_research as baseline
from app.runtime.rate_limiter import RateLimiter
from app.runtime.in_memory_task_manager import InMemoryTaskManager


async def run():
    soak=[]
    tracemalloc.start()
    limiter=RateLimiter(max_users=128)
    for interval in range(10):
        row=await baseline.workload('soak',100,1,optimize=True,metrics_enabled=False)
        for user in range(interval*100,(interval+1)*100):
            await limiter.is_allowed(str(user))
        soak.append({'requests_completed':(interval+1)*100,'counts':row['status'],
            'cache_before_close':row['reuse_before_close'],'cache_after_close':row['reuse_after_close'],
            'remaining_tasks':row['remaining_tasks'],'rate_registry':limiter.active_user_count,
            'heap_current_peak':tracemalloc.get_traced_memory(),'process_memory':baseline.process_memory()})
    tracemalloc.stop()
    await limiter.reset()
    capacity=[]
    original=baseline.InMemoryTaskManager
    try:
        for active,pending in ((2,2),(3,3),(3,6),(4,4)):
            baseline.InMemoryTaskManager=lambda **kwargs:InMemoryTaskManager(active,pending,max_job_seconds=10)
            row=await baseline.workload('capacity',100,100,optimize=True,mixed=True)
            capacity.append({'active':active,'pending':pending,'counts':row['status'],
                'latency':row['latency'],'throughput':row['throughput_completed_per_second'],
                'fetches':row['fetches'],'retained':row['reuse_before_close'],
                'after_close':row['reuse_after_close'],'remaining_tasks':row['remaining_tasks']})
    finally:
        baseline.InMemoryTaskManager=original
    return {'kind':'Synthetic fixture stress; no production capacity claim','soak':soak,
        'rate_registry_after_reset':limiter.active_user_count,'capacity':capacity,
        'provider_failover_fixture':await baseline.provider_failover(),
        'provider_retry_fixture':await baseline.provider_retry(),
        'decision':'Retain3 active+3 pending. Tiny simulated workloads do not justify higher production limits.'}


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output',type=Path,required=True)
    args=parser.parse_args()
    import logging
    logging.basicConfig(level=logging.CRITICAL)
    result=asyncio.run(run())
    args.output.write_text(json.dumps(result,indent=2)+'\n',encoding='utf-8')
    assert all(r['remaining_tasks']==0 and r['rate_registry']<=128 and r['cache_after_close']['entries']==0 for r in result['soak'])
    print('1000 requests completed; bounded retained state, zero owners after cleanup')
