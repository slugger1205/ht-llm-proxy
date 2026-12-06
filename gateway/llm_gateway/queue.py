"""Priority gate: at most N requests reach Ollama at once; waiters leave by priority, then arrival."""

from __future__ import annotations

import asyncio
import heapq
import itertools
from collections import Counter
from typing import List, Tuple


class QueueFull(Exception):
    pass


class PriorityGate:
    def __init__(self, limit: int) -> None:
        self._limit = limit
        self._active = 0
        self._heap: List[Tuple[int, int, asyncio.Future]] = []
        self._seq = itertools.count()
        self._waiting: Counter = Counter()

    @property
    def active(self) -> int:
        return self._active

    def waiting(self, profile: str) -> int:
        return self._waiting[profile]

    async def acquire(self, profile: str, priority: int, max_queue: int, max_wait_s: float) -> None:
        """Takes a slot. Raises QueueFull when the profile already has max_queue waiters and
        asyncio.TimeoutError when no slot frees up within max_wait_s."""
        self._drop_abandoned()
        if self._active < self._limit and not self._heap:
            self._active += 1
            return
        if self._waiting[profile] >= max_queue:
            raise QueueFull(profile)
        fut: asyncio.Future = asyncio.get_running_loop().create_future()
        heapq.heappush(self._heap, (priority, next(self._seq), fut))
        self._waiting[profile] += 1
        try:
            await asyncio.wait_for(asyncio.shield(fut), max_wait_s)
        except BaseException:
            if fut.done() and not fut.cancelled():
                # The slot was handed over just as we gave up: pass it on.
                self.release()
            else:
                fut.cancel()
            raise
        finally:
            self._waiting[profile] -= 1

    def _drop_abandoned(self) -> None:
        while self._heap and self._heap[0][2].done():
            heapq.heappop(self._heap)

    def release(self) -> None:
        """Hands the slot to the best waiter still waiting, or frees it."""
        while self._heap:
            _, _, fut = heapq.heappop(self._heap)
            if not fut.done():
                fut.set_result(None)
                return
        self._active -= 1
