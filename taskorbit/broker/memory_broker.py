from __future__ import annotations

import asyncio
import copy
import heapq
import logging
import time
import uuid
from collections import defaultdict
from typing import Any, Callable, Dict, List, Optional, Set, Tuple

from taskorbit.broker.base import (
    Broker,
    HeartbeatPayload,
    MessageEnvelope,
    MessagePriority,
    QueueInfo,
)

logger = logging.getLogger(__name__)


class _PriorityItem:
    __slots__ = ("priority", "sequence", "envelope")

    _counter = 0

    def __init__(self, priority: int, envelope: MessageEnvelope) -> None:
        self.priority = -priority
        _PriorityItem._counter += 1
        self.sequence = _PriorityItem._counter
        self.envelope = envelope

    def __lt__(self, other: _PriorityItem) -> bool:
        if self.priority == other.priority:
            return self.sequence < other.sequence
        return self.priority < other.priority


class MemoryBroker(Broker):

    def __init__(self, url: str = "memory://", **kwargs: Any) -> None:
        super().__init__(url, **kwargs)
        self._queues: Dict[str, List[_PriorityItem]] = defaultdict(list)
        self._queue_events: Dict[str, asyncio.Event] = {}
        self._results: Dict[str, Dict[str, Any]] = {}
        self._result_expiry: Dict[str, float] = {}
        self._heartbeats: Dict[str, HeartbeatPayload] = {}
        self._heartbeat_timestamps: Dict[str, float] = {}
        self._unacked: Dict[str, MessageEnvelope] = {}
        self._delivery_to_queue: Dict[str, str] = {}
        self._delayed: List[Tuple[float, str, str, MessageEnvelope]] = []
        self._consume_tasks: Dict[str, asyncio.Task] = {}
        self._delayed_task: Optional[asyncio.Task] = None
        self._cleanup_task: Optional[asyncio.Task] = None
        self._stopping = False
        self._lock = asyncio.Lock()
        self._declared_queues: Set[str] = set()
        self._worker_tasks: Dict[str, List[MessageEnvelope]] = defaultdict(list)
        self._event_handlers: List[Callable] = []

    async def connect(self) -> None:
        if self._connected:
            return
        self._stopping = False
        self._delayed_task = asyncio.create_task(self._delayed_loop())
        self._cleanup_task = asyncio.create_task(self._cleanup_loop())
        self._connected = True
        logger.info("MemoryBroker connected")

    async def disconnect(self) -> None:
        self._stopping = True
        for task in self._consume_tasks.values():
            task.cancel()
        if self._delayed_task:
            self._delayed_task.cancel()
        if self._cleanup_task:
            self._cleanup_task.cancel()
        tasks = list(self._consume_tasks.values())
        if self._delayed_task:
            tasks.append(self._delayed_task)
        if self._cleanup_task:
            tasks.append(self._cleanup_task)
        if tasks:
            await asyncio.gather(*tasks, return_exceptions=True)
        self._consume_tasks.clear()
        self._connected = False
        logger.info("MemoryBroker disconnected")

    def _get_event(self, queue: str) -> asyncio.Event:
        if queue not in self._queue_events:
            self._queue_events[queue] = asyncio.Event()
        return self._queue_events[queue]

    async def publish(
        self,
        queue: str,
        message: MessageEnvelope,
        priority: int = MessagePriority.NORMAL,
        eta: Optional[float] = None,
    ) -> str:
        message.generate_delivery_tag()
        message.queue = queue
        msg_copy = copy.deepcopy(message)
        effective_eta = eta or message.eta
        if effective_eta and effective_eta > time.time():
            async with self._lock:
                heapq.heappush(
                    self._delayed,
                    (effective_eta, msg_copy.task_id, queue, msg_copy),
                )
            logger.debug("Delayed task %s until %s", msg_copy.task_id, effective_eta)
        else:
            async with self._lock:
                item = _PriorityItem(priority, msg_copy)
                heapq.heappush(self._queues[queue], item)
                self._declared_queues.add(queue)
            event = self._get_event(queue)
            event.set()
            logger.debug("Published task %s to queue %s", msg_copy.task_id, queue)
        return message.delivery_tag

    async def consume(
        self,
        queue: str,
        callback: Callable[[MessageEnvelope], Any],
        prefetch_count: int = 1,
    ) -> None:
        self._declared_queues.add(queue)

        async def _consumer_loop() -> None:
            while not self._stopping:
                try:
                    event = self._get_event(queue)
                    envelope = None
                    async with self._lock:
                        if self._queues[queue]:
                            item = heapq.heappop(self._queues[queue])
                            envelope = item.envelope
                            if not self._queues[queue]:
                                event.clear()
                    if envelope is None:
                        event.clear()
                        try:
                            await asyncio.wait_for(event.wait(), timeout=1.0)
                        except asyncio.TimeoutError:
                            pass
                        continue
                    if envelope.is_expired():
                        logger.debug("Dropped expired task %s", envelope.task_id)
                        continue
                    envelope.generate_delivery_tag()
                    self._unacked[envelope.delivery_tag] = envelope
                    self._delivery_to_queue[envelope.delivery_tag] = queue
                    try:
                        await callback(envelope)
                    except Exception as exc:
                        logger.error(
                            "Callback error for task %s: %s", envelope.task_id, exc
                        )
                        await self.reject(envelope.delivery_tag, requeue=True)
                except asyncio.CancelledError:
                    break
                except Exception as exc:
                    logger.error("Consumer error on queue %s: %s", queue, exc)
                    await asyncio.sleep(0.1)

        task = asyncio.create_task(_consumer_loop())
        self._consume_tasks[queue] = task

    async def acknowledge(self, delivery_tag: str) -> None:
        self._unacked.pop(delivery_tag, None)
        self._delivery_to_queue.pop(delivery_tag, None)

    async def reject(self, delivery_tag: str, requeue: bool = True) -> None:
        envelope = self._unacked.pop(delivery_tag, None)
        queue = self._delivery_to_queue.pop(delivery_tag, None)
        if envelope and requeue and queue:
            async with self._lock:
                item = _PriorityItem(envelope.priority, envelope)
                heapq.heappush(self._queues[queue], item)
            event = self._get_event(queue)
            event.set()

    async def get_queue_length(self, queue: str) -> int:
        async with self._lock:
            return len(self._queues.get(queue, []))

    async def purge(self, queue: str) -> int:
        async with self._lock:
            length = len(self._queues.get(queue, []))
            self._queues[queue] = []
            return length

    async def declare_queue(self, queue: str) -> None:
        self._declared_queues.add(queue)
        if queue not in self._queues:
            self._queues[queue] = []

    async def heartbeat_send(self, worker_id: str, payload: HeartbeatPayload) -> None:
        self._heartbeats[worker_id] = payload
        self._heartbeat_timestamps[worker_id] = time.time()

    async def heartbeat_check(self, worker_id: str) -> Optional[HeartbeatPayload]:
        return self._heartbeats.get(worker_id)

    async def get_dead_workers(self, timeout: float = 60.0) -> List[str]:
        cutoff = time.time() - timeout
        dead = []
        for worker_id, ts in self._heartbeat_timestamps.items():
            if ts < cutoff:
                dead.append(worker_id)
        return dead

    async def reclaim_tasks(self, worker_id: str) -> List[MessageEnvelope]:
        reclaimed = []
        tasks = self._worker_tasks.pop(worker_id, [])
        for envelope in tasks:
            queue = envelope.queue or self._default_queue
            async with self._lock:
                item = _PriorityItem(envelope.priority, envelope)
                heapq.heappush(self._queues[queue], item)
            event = self._get_event(queue)
            event.set()
            reclaimed.append(envelope)
        self._heartbeats.pop(worker_id, None)
        self._heartbeat_timestamps.pop(worker_id, None)
        return reclaimed

    async def store_result(
        self, task_id: str, result: Dict[str, Any], ttl: Optional[int] = None
    ) -> None:
        self._results[task_id] = copy.deepcopy(result)
        effective_ttl = ttl or self._result_ttl
        self._result_expiry[task_id] = time.time() + effective_ttl

    async def get_result(self, task_id: str) -> Optional[Dict[str, Any]]:
        expiry = self._result_expiry.get(task_id)
        if expiry and time.time() > expiry:
            self._results.pop(task_id, None)
            self._result_expiry.pop(task_id, None)
            return None
        result = self._results.get(task_id)
        if result is not None:
            return copy.deepcopy(result)
        return None

    async def delete_result(self, task_id: str) -> bool:
        removed = self._results.pop(task_id, None) is not None
        self._result_expiry.pop(task_id, None)
        return removed

    async def get_queue_info(self, queue: str) -> QueueInfo:
        async with self._lock:
            length = len(self._queues.get(queue, []))
        unacked = sum(
            1 for q in self._delivery_to_queue.values() if q == queue
        )
        return QueueInfo(name=queue, length=length, unacked=unacked)

    async def _delayed_loop(self) -> None:
        while not self._stopping:
            try:
                now = time.time()
                to_publish = []
                async with self._lock:
                    while self._delayed and self._delayed[0][0] <= now:
                        eta, task_id, queue, envelope = heapq.heappop(self._delayed)
                        to_publish.append((queue, envelope))
                for queue, envelope in to_publish:
                    envelope.eta = None
                    async with self._lock:
                        item = _PriorityItem(envelope.priority, envelope)
                        heapq.heappush(self._queues[queue], item)
                    event = self._get_event(queue)
                    event.set()
                await asyncio.sleep(0.1)
            except asyncio.CancelledError:
                break
            except Exception as exc:
                logger.error("Delayed loop error: %s", exc)
                await asyncio.sleep(0.5)

    async def _cleanup_loop(self) -> None:
        while not self._stopping:
            try:
                now = time.time()
                expired_keys = [
                    k for k, v in self._result_expiry.items() if v < now
                ]
                for key in expired_keys:
                    self._results.pop(key, None)
                    self._result_expiry.pop(key, None)
                await asyncio.sleep(30)
            except asyncio.CancelledError:
                break
            except Exception as exc:
                logger.error("Cleanup loop error: %s", exc)
                await asyncio.sleep(30)

    async def register_worker_task(
        self, worker_id: str, envelope: MessageEnvelope
    ) -> None:
        self._worker_tasks[worker_id].append(envelope)

    async def unregister_worker_task(
        self, worker_id: str, task_id: str
    ) -> None:
        tasks = self._worker_tasks.get(worker_id, [])
        self._worker_tasks[worker_id] = [
            t for t in tasks if t.task_id != task_id
        ]

    def get_stats(self) -> Dict[str, Any]:
        total_messages = sum(len(q) for q in self._queues.values())
        return {
            "queues": len(self._queues),
            "total_messages": total_messages,
            "results": len(self._results),
            "unacked": len(self._unacked),
            "delayed": len(self._delayed),
            "workers": len(self._heartbeats),
            "declared_queues": list(self._declared_queues),
        }

    async def reset(self) -> None:
        async with self._lock:
            self._queues.clear()
            self._results.clear()
            self._result_expiry.clear()
            self._heartbeats.clear()
            self._heartbeat_timestamps.clear()
            self._unacked.clear()
            self._delivery_to_queue.clear()
            self._delayed.clear()
            self._worker_tasks.clear()
            self._declared_queues.clear()
            self._queue_events.clear()
