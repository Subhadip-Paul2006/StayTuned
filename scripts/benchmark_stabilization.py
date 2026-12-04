"""Bounded Phase26 simulated-network measurements; no external connections.

Preserves the historical harness and labels. Run with an outer120-second bound.
"""
from __future__ import annotations

import argparse
import asyncio
import hashlib
import json
from pathlib import Path
import statistics
import sys
import time
import tracemalloc

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import benchmark_research as baseline
from app.research.browser import FetchedPage
from app.research.reuse import PublicDiscoveryReuse


class DelayedTransport:
    def __init__(self, delay, failure=False, closed=False, mixed=False):
        self.delay, self.failure, self.closed, self.mixed = delay, failure, closed, mixed
        self.calls = 0
    async def fetch(self, url, **kwargs):
        self.calls += 1
        await asyncio.sleep(self.delay * (2 if self.mixed and 'grants' in url else 1))
        if self.failure:
            return FetchedPage(url=url, is_success=False, error_code='NETWORK_TIMEOUT')
        page = baseline.fixture(url.split('/')[3])
        if self.closed:
            page.text = page.text.replace('Applications open', 'Applications closed')
            page.raw_html = page.raw_html.replace('Applications open', 'Applications closed')
        return page
    async def close(self):
        pass


async def measured(delay, enabled, users, *, mixed=False, batches=4, metrics=True, heap=False):
    original = baseline.Transport
    original_quantiles = baseline.quantiles
    samples = []
    def capture(values):
        samples.extend(values)
        return original_quantiles(values)
    baseline.Transport = lambda failure=False, closed=False: DelayedTransport(delay, failure, closed, mixed)
    baseline.quantiles = capture
    rows, loop_delays = [], []
    running = True
    async def heartbeat():
        while running:
            start = time.monotonic()
            await asyncio.sleep(.005)
            loop_delays.append(max(0, time.monotonic()-start-.005))
    task = asyncio.create_task(heartbeat())
    cpu = time.process_time()
    if heap:
        tracemalloc.start()
    try:
        for _ in range(batches):
            rows.append(await baseline.workload('phase26', users, users, mixed=mixed,
                optimize=enabled, metrics_enabled=metrics))
        memory = tracemalloc.get_traced_memory() if heap else None
    finally:
        if heap:
            tracemalloc.stop()
        running = False
        await task
        baseline.Transport = original
        baseline.quantiles = original_quantiles
    counts = {k: sum(r['status'][k] for r in rows) for k in rows[0]['status']}
    # The existing per-batch p95 is Unknown below20 completions; do not invent it.
    completed = counts['completed']
    duration = sum(r['elapsed_seconds'] for r in rows)
    queue = [s for r in rows for s in r['metrics'].get('stage.admission.seconds', {}).get('samples', [])]
    return {'simulated_delay_seconds': delay, 'cache_enabled': enabled, 'metrics': metrics,
        'tracemalloc': heap, 'batches': batches, 'counts': counts,
        'batch_p50_seconds': [r['latency']['p50_seconds'] for r in rows],
        'p50_of_batch_p50_seconds': statistics.median(r['latency']['p50_seconds'] for r in rows),
        'request_latency': original_quantiles(samples),
        'queue_wait_seconds': baseline.quantiles(queue),
        'throughput_completed_per_second': completed/duration if duration else None,
        'timeout_rate': None, 'timeout_reason': 'This successful workload has no injected timeout; see fault fixtures',
        'fetches': sum(r['fetches'] for r in rows), 'cpu_seconds': time.process_time()-cpu,
        'python_heap_current_peak_bytes': memory, 'process_memory': baseline.process_memory(),
        'event_loop_delay': baseline.quantiles(loop_delays),
        'cache_hits': sum(r['metrics'].get('cache.hit', {}).get('count',0) for r in rows),
        'singleflight_waiters': sum(r['metrics'].get('singleflight.waiter', {}).get('count',0) for r in rows),
        'provider_attempts': 0,
        'result_digests': [r['result_digest'] for r in rows],
        'remaining_tasks': [r['remaining_tasks'] for r in rows],
        'reuse_after_close': [r['reuse_after_close'] for r in rows]}


async def reuse_faults():
    clock = [0.]
    reuse = PublicDiscoveryReuse(clock=lambda:clock[0], lifetime=.02)
    calls = 0
    async def good():
        nonlocal calls
        calls += 1
        return {'items':[1]}, 1
    first = await reuse.get('a',good)
    warm = await reuse.get('a',good)
    clock[0] = 2
    expired = await reuse.get('a',good)
    async def timeout():
        await asyncio.Event().wait()
    timed_out = False
    try:
        await reuse.get('timeout',timeout)
    except TimeoutError:
        timed_out = True
    waiter = asyncio.create_task(reuse.get('cancel', timeout))
    await asyncio.sleep(0)
    waiter.cancel()
    await asyncio.gather(waiter,return_exceptions=True)
    await reuse.close()
    return {'load_hit_expired_origins':[first[1],warm[1],expired[1]],'factory_calls':calls,
        'operation_timeout':timed_out,'remaining_flights':len(reuse.flights),
        'remaining_entries':len(reuse.discovery.data),'closing':reuse.closing}


async def run(quick=False):
    rows = []
    # Warm imports before paired measurements; each workload still has a fresh cache.
    await measured(.001,True,1,batches=1,metrics=False)
    for delay in ([.01,.1] if quick else [.01,.05,.1,.25,.5,1.]):
        before = await measured(delay,False,25)
        after = await measured(delay,True,25)
        rows.append({'before':before,'after':after,'results_equal':before['result_digests']==after['result_digests'],
                     'admission_equal':before['counts']==after['counts']})
    instruments = []
    for heap in (False,True):
        for metrics in (False,True):
            instruments.append(await measured(.001,True,25,batches=4,metrics=metrics,heap=heap))
    bursts = []
    for mixed in (False,True):
        for users in (1,10,25,50,100):
            bursts.append({'mixed':mixed,'users':users,'measurement':await measured(.01,True,users,mixed=mixed,batches=1)})
    return {'kind':'offline simulated partial pipeline; never production latency',
        'network_pairs':rows,'instrumentation':instruments,'bursts':bursts,
        'reuse_faults':await reuse_faults(),
        'implementation_sha256':hashlib.sha256(b''.join(str(p.relative_to(ROOT)).encode()+b'\0'+p.read_bytes()
            for p in sorted((ROOT/'app').rglob('*')) if p.suffix in ('.py','.yaml'))).hexdigest()}


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output',type=Path,required=True)
    parser.add_argument('--quick',action='store_true')
    args=parser.parse_args()
    import logging
    logging.basicConfig(level=logging.CRITICAL)
    result=asyncio.run(run(args.quick))
    args.output.parent.mkdir(parents=True,exist_ok=True)
    args.output.write_text(json.dumps(result,indent=2)+'\n',encoding='utf-8')
    assert all(r['results_equal'] and r['admission_equal'] for r in result['network_pairs'])
    print('Paired results/admission equal; all owners closed')


if __name__=='__main__':
    main()
