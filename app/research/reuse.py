"""Bounded public discovery reuse; no personalized responses or raw documents."""
from __future__ import annotations
import asyncio
from collections import OrderedDict
from dataclasses import dataclass
import json
import time
from app.runtime.metrics import record


class ReuseCapacityError(RuntimeError):
    pass


class BoundedStore:
    def __init__(self, entries=64, max_bytes=8*1024*1024, clock=time.monotonic):
        self.entries, self.max_bytes, self.clock = entries, max_bytes, clock
        self.data = OrderedDict()
        self.retained_bytes = 0

    def get(self, key):
        row = self.data.get(key)
        if row is None:
            record('cache.miss')
            return None
        expires, payload = row
        if self.clock() >= expires:
            self._remove(key)
            record('cache.expired')
            return None
        record('cache.hit')
        return json.loads(payload)

    def _remove(self, key):
        self.retained_bytes -= len(self.data.pop(key)[1])+len(key.encode())

    def put(self, key, value, ttl):
        if not isinstance(key,str) or len(key)>256:
            return
        payload = json.dumps(value, separators=(',', ':'), ensure_ascii=True).encode()
        cost = len(payload)+len(key.encode())
        if ttl <= 0 or cost > self.max_bytes or self.entries <= 0:
            return
        if key in self.data:
            self._remove(key)
        # FIFO eviction is deterministic and does not extend expiry on reads.
        while self.data and (len(self.data) >= self.entries or self.retained_bytes+cost > self.max_bytes):
            self._remove(next(iter(self.data)))
            record('cache.eviction')
        self.data[key] = (self.clock()+ttl, payload)
        self.retained_bytes += cost
        record('cache.bytes', self.retained_bytes)

    def clear(self):
        self.data.clear()
        self.retained_bytes = 0


@dataclass
class Flight:
    task: asyncio.Task
    waiters: int = 0


class PublicDiscoveryReuse:
    def __init__(self, *, entries=64, max_bytes=8*1024*1024, max_inflight=16,
                 max_waiters=32, lifetime=15, clock=time.monotonic):
        self.discovery = BoundedStore(entries//2, max_bytes//2, clock)
        self.extraction = BoundedStore(entries//2, max_bytes//2, clock)
        self.flights: dict[str, Flight] = {}
        self.max_inflight, self.max_waiters, self.lifetime = max_inflight, max_waiters, lifetime
        self.closing = False
        self.generation = 0
        self.cleanup_timeout = 3.0

    async def get(self, key, factory):
        caller_generation = self.generation
        if self.closing:
            raise ReuseCapacityError('Discovery closing')
        cached = self.discovery.get(key)
        if cached is not None:
            record('cache.avoided_fetch')
            record('cache.avoided_extraction')
            if isinstance(cached.get('ai_requests'), int):
                record('cache.avoided_provider', cached['ai_requests'])
            return cached, 'hit'
        flight = self.flights.get(key)
        origin = 'coalesced'
        if flight is None:
            if len(self.flights) >= self.max_inflight:
                raise ReuseCapacityError('Discovery capacity reached')
            generation = self.generation
            async def load():
                try:
                    async with asyncio.timeout(self.lifetime):
                        payload, ttl = await factory()
                        owner = self.flights.get(key)
                        if generation == self.generation and owner is not None and owner.waiters>0:
                            self.discovery.put(key, payload, ttl)
                        return payload
                except asyncio.CancelledError:
                    record('singleflight.cancelled')
                    raise
                except Exception:
                    record('singleflight.failure')
                    raise
                finally:
                    current = self.flights.get(key)
                    if current is not None and current.task is asyncio.current_task():
                        self.flights.pop(key, None)
            task = asyncio.create_task(load(), name='public_discovery')
            flight = Flight(task)
            self.flights[key] = flight
            def finished(done):
                current = self.flights.get(key)
                if current is not None and current.task is done:
                    self.flights.pop(key, None)
                if not done.cancelled():
                    done.exception()
            task.add_done_callback(finished)
            record('singleflight.operation')
            origin = 'load'
        if flight.waiters >= self.max_waiters or flight.task.cancelling():
            raise ReuseCapacityError('Discovery waiter capacity reached')
        flight.waiters += 1
        if origin == 'coalesced':
            record('singleflight.waiter')
            record('cache.avoided_fetch')
            record('cache.avoided_extraction')
        try:
            value = await asyncio.shield(flight.task)
            if caller_generation != self.generation:
                raise asyncio.CancelledError()
            if origin == 'coalesced' and isinstance(value.get('ai_requests'),int):
                record('cache.avoided_provider',value['ai_requests'])
            # Serialize each caller's snapshot; no shared mutable model escapes.
            return json.loads(json.dumps(value)), origin
        finally:
            flight.waiters -= 1
            if flight.waiters == 0 and not flight.task.done():
                flight.task.cancel()
                try:
                    await asyncio.wait_for(asyncio.shield(flight.task), timeout=self.cleanup_timeout)
                except (asyncio.CancelledError, TimeoutError, Exception):
                    pass

    async def close(self):
        self.closing = True
        self.generation += 1
        tasks = [f.task for f in self.flights.values()]
        for task in tasks:
            task.cancel()
        try:
            if tasks:
                _, pending = await asyncio.wait(tasks,timeout=self.cleanup_timeout)
                if pending:
                    raise RuntimeError('Discovery cleanup incomplete; owned tasks retained')
        finally:
            self.flights = {k:f for k,f in self.flights.items() if not f.task.done()}
            self.discovery.clear()
            self.extraction.clear()
            # Closing is terminal even after successful cleanup. Only a new
            # runtime owner may admit discovery again.
            self.closing = True
