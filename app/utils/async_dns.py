"""Bounded public-only resolver with owned, cancellable OS DNS processes."""
from __future__ import annotations
import asyncio
import ipaddress
import json
import os
import socket
import sys
import aiohttp
from app.runtime.metrics import record, timed
from app.utils.urls import is_safe_url, is_public_address


class OwnedResolver(aiohttp.abc.AbstractResolver):
    def __init__(self, limit: int = 4, timeout: float = 3.0):
        self._slots = asyncio.Semaphore(limit)
        self.timeout = timeout
        self.processes: set = set()
        self.operations: set[asyncio.Task] = set()
        self.closed = False

    @timed("dns")
    async def resolve(self, host, port=0, family=socket.AF_UNSPEC):
        task = asyncio.current_task()
        self.operations.add(task)
        try:
            return await self._resolve_bounded(host, port, family)
        finally:
            self.operations.discard(task)

    async def _resolve_bounded(self, host, port, family):
        if self.closed or not is_safe_url(f"http://[{host}]:{port or 80}" if ":" in host else f"http://{host}:{port or 80}", resolve_dns=False):
            raise OSError("Unsafe DNS destination")
        async with asyncio.timeout(self.timeout):
            async with self._slots:
                if self.closed:
                    raise OSError("Resolver is closed")
                try:
                    literal = ipaddress.ip_address(host)
                except ValueError:
                    literal = None
                if literal is not None:
                    addresses = [(socket.AF_INET6 if literal.version == 6 else socket.AF_INET, str(literal))]
                else:
                    addresses = await self._resolve_process(host, port, family)
                if not addresses or any(not is_public_address(ip) for _, ip in addresses):
                    raise OSError("DNS returned non-public or empty answer")
                return [{"hostname": host, "host": ip, "port": port, "family": af,
                         "proto": socket.IPPROTO_TCP, "flags": socket.AI_NUMERICHOST}
                        for af, ip in dict.fromkeys((int(af), ip) for af, ip in addresses)]

    async def _resolve_process(self, host, port, family):
        code = ("import socket,json,sys; print(json.dumps([(int(r[0]),r[4][0]) for r in "
                "socket.getaddrinfo(sys.argv[1],int(sys.argv[2]),int(sys.argv[3]),socket.SOCK_STREAM)]))")
        # No shell, credentials, proxy variables or user payload enter the child.
        spawn = asyncio.create_task(asyncio.create_subprocess_exec(
            sys.executable, "-I", "-c", code, host, str(port), str(int(family)),
            stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.DEVNULL,
            env={k: os.environ[k] for k in ("SystemRoot", "WINDIR", "TEMP", "TMP") if k in os.environ},
        ))
        try:
            process = await asyncio.shield(spawn)
        except asyncio.CancelledError:
            # Own process creation even if cancellation arrives during launch.
            process = await asyncio.wait_for(asyncio.shield(spawn), timeout=2)
            if process.returncode is None:
                process.kill()
            await asyncio.wait_for(process.wait(), timeout=2)
            raise
        self.processes.add(process)
        record("dns.active", len(self.processes))
        try:
            output, _ = await process.communicate()
            if process.returncode or len(output) > 65536:
                raise OSError("DNS resolution failed")
            return json.loads(output)
        finally:
            if process.returncode is None:
                process.kill()
            await asyncio.wait_for(process.wait(), timeout=2.0)
            self.processes.discard(process)
            record("dns.active", len(self.processes))

    async def close(self):
        self.closed = True
        operations = [t for t in self.operations if t is not asyncio.current_task()]
        for task in operations:
            task.cancel()
        if operations:
            # wait_for(gather(...)) can itself wait forever for a coroutine
            # that suppresses cancellation. Retain ownership after the bound.
            await asyncio.wait(operations, timeout=3)
        processes = list(self.processes)
        for process in processes:
            if process.returncode is None:
                process.kill()
        if processes:
            await asyncio.wait_for(asyncio.gather(*(p.wait() for p in processes)), timeout=2.0)
        self.processes = {p for p in self.processes if p.returncode is None}
        if any(not task.done() for task in operations) or self.processes:
            raise RuntimeError("DNS cleanup incomplete; owners retained")

