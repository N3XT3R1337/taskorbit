from __future__ import annotations

import asyncio
import heapq
import logging
import time
from dataclasses import dataclass, field
from typing import Any, Callable, Dict, List, Optional, Set, Tuple

logger = logging.getLogger(__name__)


@dataclass
class DelayedEntry:
    task_id: str
    eta: float
    queue: str
    metadata: Dict[str, Any] = field(default_factory=dict)
    created_at: float = field(default_factory=time.time)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "task_id": self.task_id,
            "eta": self.eta,
            "queue": self.queue,
            "metadata": self.metadata,
            "created_at": self.created_at,
        }


class _HeapEntry:
    __slots__ = ("eta", "sequence", "entry")

    _counter = 0

    def __init__(self, entry: DelayedEntry) -> None:
        self.eta = entry.eta
        _HeapEntry._counter += 1
        self.sequence = _HeapEntry._counter
        self.entry = entry

    def __lt__(self, other: _HeapEntry) -> bool:
        if self.eta == other.eta:
            return self.sequence < other.sequence
        return self.eta < other.eta


class DelayedTaskScheduler:

    def __init__(
        self,
        dispatch_callback: Optional[Callable] = None,
        tick_interval: float = 0.5,
    ) -> None:
        self._dispatch_callback = dispatch_callback
        self._tick_interval = tick_interval
        self._heap: List[_HeapEntry] = []
        self._entries: Dict[str, _HeapEntry] = {}
        self._cancelled: Set[str] = set()
        self._running = False
        self._task: Optional[asyncio.Task] = None
        self._lock = asyncio.Lock()
        self._dispatched_count = 0
        self._cancelled_count = 0
        self._on_dispatch: Optional[Callable] = None
        self._on_cancel: Optional[Callable] = None
        self._started_at: Optional[float] = None

    @property
    def running(self) -> bool:
        return self._running

    @property
    def pending_count(self) -> int:
        return len(self._entries) - len(self._cancelled)

    async def start(self) -> None:
        if self._running:
            return
        self._running = True
        self._started_at = time.time()
        self._task = asyncio.create_task(self._scheduler_loop())
        logger.info("DelayedTaskScheduler started")

    async def stop(self) -> None:
        self._running = False
        if self._task:
            self._task.cancel()
            try:
                await self._task
            except asyncio.CancelledError:
                pass
            self._task = None
        logger.info("DelayedTaskScheduler stopped")

    async def schedule(
        self,
        task_id: str,
        eta: float,
        queue: str,
        metadata: Optional[Dict[str, Any]] = None,
    ) -> DelayedEntry:
        entry = DelayedEntry(
            task_id=task_id,
            eta=eta,
            queue=queue,
            metadata=metadata or {},
        )
        heap_entry = _HeapEntry(entry)
        async with self._lock:
            if task_id in self._entries:
                self._cancelled.add(task_id)
            self._entries[task_id] = heap_entry
            heapq.heappush(self._heap, heap_entry)
            self._cancelled.discard(task_id)
        logger.debug("Scheduled task %s for ETA %.2f on queue %s", task_id, eta, queue)
        return entry

    async def cancel(self, task_id: str) -> bool:
        async with self._lock:
            if task_id in self._entries and task_id not in self._cancelled:
                self._cancelled.add(task_id)
                self._cancelled_count += 1
                logger.debug("Cancelled delayed task %s", task_id)
                if self._on_cancel:
                    entry = self._entries[task_id].entry
                    try:
                        result = self._on_cancel(entry)
                        if asyncio.iscoroutine(result):
                            await result
                    except Exception as exc:
                        logger.error("Cancel callback error: %s", exc)
                return True
        return False

    async def get_pending(self) -> List[DelayedEntry]:
        async with self._lock:
            return [
                he.entry
                for he in self._heap
                if he.entry.task_id not in self._cancelled
                and he.entry.task_id in self._entries
                and self._entries[he.entry.task_id] is he
            ]

    async def reschedule(self, task_id: str, new_eta: float) -> Optional[DelayedEntry]:
        async with self._lock:
            old = self._entries.get(task_id)
            if old is None or task_id in self._cancelled:
                return None
            queue = old.entry.queue
            metadata = old.entry.metadata
            self._cancelled.add(task_id)
        entry = DelayedEntry(
            task_id=task_id,
            eta=new_eta,
            queue=queue,
            metadata=metadata,
        )
        heap_entry = _HeapEntry(entry)
        async with self._lock:
            self._entries[task_id] = heap_entry
            heapq.heappush(self._heap, heap_entry)
            self._cancelled.discard(task_id)
        logger.debug("Rescheduled task %s to ETA %.2f", task_id, new_eta)
        return entry

    async def tick(self) -> List[str]:
        dispatched = []
        now = time.time()
        async with self._lock:
            while self._heap and self._heap[0].eta <= now:
                heap_entry = heapq.heappop(self._heap)
                task_id = heap_entry.entry.task_id
                if task_id in self._cancelled:
                    self._cancelled.discard(task_id)
                    self._entries.pop(task_id, None)
                    continue
                current = self._entries.get(task_id)
                if current is not heap_entry:
                    continue
                self._entries.pop(task_id, None)
                dispatched.append(task_id)
                entry = heap_entry.entry
                if self._dispatch_callback:
                    try:
                        result = self._dispatch_callback(entry)
                        if asyncio.iscoroutine(result):
                            await result
                    except Exception as exc:
                        logger.error(
                            "Failed to dispatch delayed task %s: %s", task_id, exc
                        )
                        continue
                self._dispatched_count += 1
                if self._on_dispatch:
                    try:
                        result = self._on_dispatch(entry)
                        if asyncio.iscoroutine(result):
                            await result
                    except Exception as exc:
                        logger.error("Dispatch callback error: %s", exc)
        return dispatched

    async def _scheduler_loop(self) -> None:
        while self._running:
            try:
                await self.tick()
                await asyncio.sleep(self._tick_interval)
            except asyncio.CancelledError:
                break
            except Exception as exc:
                logger.error("DelayedTaskScheduler loop error: %s", exc)
                await asyncio.sleep(self._tick_interval)

    async def _compact(self) -> None:
        async with self._lock:
            new_heap = []
            for he in self._heap:
                tid = he.entry.task_id
                if tid not in self._cancelled and self._entries.get(tid) is he:
                    new_heap.append(he)
            heapq.heapify(new_heap)
            self._heap = new_heap
            self._cancelled.clear()

    def on_dispatch(self, callback: Callable) -> None:
        self._on_dispatch = callback

    def on_cancel(self, callback: Callable) -> None:
        self._on_cancel = callback

    def get_stats(self) -> Dict[str, Any]:
        uptime = time.time() - self._started_at if self._started_at else 0
        return {
            "running": self._running,
            "pending": self.pending_count,
            "heap_size": len(self._heap),
            "cancelled": len(self._cancelled),
            "dispatched_count": self._dispatched_count,
            "cancelled_count": self._cancelled_count,
            "tick_interval": self._tick_interval,
            "uptime": uptime,
        }

    async def clear(self) -> int:
        async with self._lock:
            count = len(self._entries) - len(self._cancelled)
            self._heap.clear()
            self._entries.clear()
            self._cancelled.clear()
            return count
