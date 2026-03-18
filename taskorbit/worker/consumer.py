from __future__ import annotations

import asyncio
import logging
import time
import traceback
import uuid
from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Callable, Coroutine, Dict, List, Optional, Set

from taskorbit.broker.base import Broker, MessageEnvelope

logger = logging.getLogger(__name__)


class TaskState(str, Enum):
    PENDING = "PENDING"
    RECEIVED = "RECEIVED"
    STARTED = "STARTED"
    SUCCESS = "SUCCESS"
    FAILURE = "FAILURE"
    RETRY = "RETRY"
    REVOKED = "REVOKED"
    REJECTED = "REJECTED"


@dataclass
class TaskEvent:
    event_type: str
    task_id: str
    task_name: str
    timestamp: float = field(default_factory=time.time)
    worker_id: Optional[str] = None
    result: Any = None
    exception: Optional[str] = None
    traceback: Optional[str] = None
    retries: int = 0
    eta: Optional[float] = None
    queue: Optional[str] = None
    runtime: Optional[float] = None

    def to_dict(self) -> Dict[str, Any]:
        return {
            "event_type": self.event_type,
            "task_id": self.task_id,
            "task_name": self.task_name,
            "timestamp": self.timestamp,
            "worker_id": self.worker_id,
            "result": self.result,
            "exception": self.exception,
            "traceback": self.traceback,
            "retries": self.retries,
            "eta": self.eta,
            "queue": self.queue,
            "runtime": self.runtime,
        }


@dataclass
class ConsumerConfig:
    worker_id: str = ""
    queues: List[str] = field(default_factory=lambda: ["taskorbit.default"])
    prefetch_count: int = 4
    max_retries: int = 3
    task_timeout: float = 300.0
    ack_late: bool = False
    result_ttl: int = 86400
    rate_limit: Optional[float] = None
    task_events: bool = True

    def __post_init__(self) -> None:
        if not self.worker_id:
            self.worker_id = f"consumer-{uuid.uuid4().hex[:8]}"


class RateLimiter:

    def __init__(self, rate: float) -> None:
        self._rate = rate
        self._interval = 1.0 / rate if rate > 0 else 0
        self._last_check = 0.0
        self._lock = asyncio.Lock()

    async def acquire(self) -> None:
        if self._rate <= 0:
            return
        async with self._lock:
            now = time.time()
            elapsed = now - self._last_check
            if elapsed < self._interval:
                await asyncio.sleep(self._interval - elapsed)
            self._last_check = time.time()


class Consumer:

    def __init__(
        self,
        broker: Broker,
        task_registry: Dict[str, Callable],
        config: Optional[ConsumerConfig] = None,
    ) -> None:
        self._broker = broker
        self._task_registry = task_registry
        self._config = config or ConsumerConfig()
        self._running = False
        self._active_tasks: Dict[str, asyncio.Task] = {}
        self._revoked_tasks: Set[str] = set()
        self._event_handlers: Dict[str, List[Callable]] = {}
        self._rate_limiters: Dict[str, RateLimiter] = {}
        self._semaphore = asyncio.Semaphore(self._config.prefetch_count)
        self._tasks_processed = 0
        self._tasks_failed = 0
        self._tasks_retried = 0
        self._started_at: Optional[float] = None
        if self._config.rate_limit:
            self._default_limiter = RateLimiter(self._config.rate_limit)
        else:
            self._default_limiter = None

    @property
    def worker_id(self) -> str:
        return self._config.worker_id

    @property
    def active_count(self) -> int:
        return len(self._active_tasks)

    async def start(self) -> None:
        if self._running:
            return
        self._running = True
        self._started_at = time.time()
        for queue in self._config.queues:
            await self._broker.declare_queue(queue)
            await self._broker.consume(
                queue, self._dispatch, prefetch_count=self._config.prefetch_count
            )
        logger.info(
            "Consumer %s started on queues: %s",
            self._config.worker_id,
            self._config.queues,
        )

    async def stop(self, graceful: bool = True) -> None:
        self._running = False
        if graceful and self._active_tasks:
            logger.info(
                "Waiting for %d active tasks to complete", len(self._active_tasks)
            )
            await asyncio.gather(*self._active_tasks.values(), return_exceptions=True)
        else:
            for task in self._active_tasks.values():
                task.cancel()
            if self._active_tasks:
                await asyncio.gather(*self._active_tasks.values(), return_exceptions=True)
        self._active_tasks.clear()
        logger.info("Consumer %s stopped", self._config.worker_id)

    async def _dispatch(self, envelope: MessageEnvelope) -> None:
        if not self._running:
            await self._broker.reject(envelope.delivery_tag, requeue=True)
            return
        await self._semaphore.acquire()
        task = asyncio.create_task(self._handle_task(envelope))
        self._active_tasks[envelope.task_id] = task
        task.add_done_callback(
            lambda t: self._task_done(envelope.task_id)
        )

    def _task_done(self, task_id: str) -> None:
        self._active_tasks.pop(task_id, None)
        self._semaphore.release()

    async def _handle_task(self, envelope: MessageEnvelope) -> None:
        task_id = envelope.task_id
        task_name = envelope.task_name

        if task_id in self._revoked_tasks:
            await self.on_task_revoked(envelope)
            return

        if envelope.is_expired():
            logger.debug("Task %s expired, dropping", task_id)
            await self._broker.acknowledge(envelope.delivery_tag)
            return

        handler = self._task_registry.get(task_name)
        if handler is None:
            await self.on_task_rejected(envelope, f"Unknown task: {task_name}")
            return

        if not self._config.ack_late:
            await self._broker.acknowledge(envelope.delivery_tag)

        await self.on_task_received(envelope)

        if self._default_limiter:
            await self._default_limiter.acquire()
        task_limiter = self._rate_limiters.get(task_name)
        if task_limiter:
            await task_limiter.acquire()

        await self.on_task_started(envelope)
        start_time = time.time()

        try:
            result = await asyncio.wait_for(
                self._execute_task(handler, envelope),
                timeout=self._config.task_timeout,
            )
            runtime = time.time() - start_time
            await self.on_task_succeeded(envelope, result, runtime)
            if self._config.ack_late:
                await self._broker.acknowledge(envelope.delivery_tag)
        except asyncio.TimeoutError:
            runtime = time.time() - start_time
            error_msg = f"Task {task_id} timed out after {self._config.task_timeout}s"
            await self.on_task_failed(envelope, TimeoutError(error_msg), runtime)
            if self._config.ack_late:
                await self._broker.reject(envelope.delivery_tag, requeue=False)
        except Exception as exc:
            runtime = time.time() - start_time
            should_retry = (
                envelope.retries < envelope.max_retries
                and not isinstance(exc, (KeyboardInterrupt, SystemExit))
            )
            if should_retry:
                await self.on_task_retried(envelope, exc)
            else:
                await self.on_task_failed(envelope, exc, runtime)
                if self._config.ack_late:
                    await self._broker.reject(envelope.delivery_tag, requeue=False)

    async def _execute_task(
        self, handler: Callable, envelope: MessageEnvelope
    ) -> Any:
        args = envelope.args
        kwargs = envelope.kwargs
        if asyncio.iscoroutinefunction(handler):
            return await handler(*args, **kwargs)
        loop = asyncio.get_event_loop()
        return await loop.run_in_executor(None, lambda: handler(*args, **kwargs))

    async def on_task_received(self, envelope: MessageEnvelope) -> None:
        self._emit_event(TaskEvent(
            event_type="task-received",
            task_id=envelope.task_id,
            task_name=envelope.task_name,
            worker_id=self._config.worker_id,
            retries=envelope.retries,
            eta=envelope.eta,
            queue=envelope.queue,
        ))

    async def on_task_started(self, envelope: MessageEnvelope) -> None:
        self._emit_event(TaskEvent(
            event_type="task-started",
            task_id=envelope.task_id,
            task_name=envelope.task_name,
            worker_id=self._config.worker_id,
        ))

    async def on_task_succeeded(
        self, envelope: MessageEnvelope, result: Any, runtime: float
    ) -> None:
        self._tasks_processed += 1
        result_data = {
            "status": "SUCCESS",
            "result": result,
            "task_id": envelope.task_id,
            "task_name": envelope.task_name,
            "runtime": runtime,
            "worker_id": self._config.worker_id,
            "timestamp": time.time(),
        }
        try:
            await self._broker.store_result(
                envelope.task_id, result_data, ttl=self._config.result_ttl
            )
        except Exception as exc:
            logger.error("Failed to store result for %s: %s", envelope.task_id, exc)
        self._emit_event(TaskEvent(
            event_type="task-succeeded",
            task_id=envelope.task_id,
            task_name=envelope.task_name,
            worker_id=self._config.worker_id,
            result=result,
            runtime=runtime,
        ))

    async def on_task_failed(
        self, envelope: MessageEnvelope, exc: Exception, runtime: float
    ) -> None:
        self._tasks_failed += 1
        tb = traceback.format_exception(type(exc), exc, exc.__traceback__)
        result_data = {
            "status": "FAILURE",
            "error": str(exc),
            "error_type": type(exc).__name__,
            "traceback": "".join(tb),
            "task_id": envelope.task_id,
            "task_name": envelope.task_name,
            "runtime": runtime,
            "worker_id": self._config.worker_id,
            "timestamp": time.time(),
        }
        try:
            await self._broker.store_result(
                envelope.task_id, result_data, ttl=self._config.result_ttl
            )
        except Exception as store_exc:
            logger.error(
                "Failed to store failure for %s: %s", envelope.task_id, store_exc
            )
        self._emit_event(TaskEvent(
            event_type="task-failed",
            task_id=envelope.task_id,
            task_name=envelope.task_name,
            worker_id=self._config.worker_id,
            exception=str(exc),
            traceback="".join(tb),
            runtime=runtime,
        ))

    async def on_task_retried(
        self, envelope: MessageEnvelope, exc: Exception
    ) -> None:
        self._tasks_retried += 1
        envelope.retries += 1
        queue = envelope.queue or self._config.queues[0]
        await self._broker.publish(queue, envelope, priority=envelope.priority)
        if self._config.ack_late:
            await self._broker.acknowledge(envelope.delivery_tag)
        self._emit_event(TaskEvent(
            event_type="task-retried",
            task_id=envelope.task_id,
            task_name=envelope.task_name,
            worker_id=self._config.worker_id,
            exception=str(exc),
            retries=envelope.retries,
        ))
        logger.info(
            "Retrying task %s (attempt %d/%d)",
            envelope.task_id,
            envelope.retries,
            envelope.max_retries,
        )

    async def on_task_rejected(
        self, envelope: MessageEnvelope, reason: str
    ) -> None:
        await self._broker.reject(envelope.delivery_tag, requeue=False)
        result_data = {
            "status": "REJECTED",
            "reason": reason,
            "task_id": envelope.task_id,
            "task_name": envelope.task_name,
            "worker_id": self._config.worker_id,
            "timestamp": time.time(),
        }
        try:
            await self._broker.store_result(envelope.task_id, result_data)
        except Exception:
            pass
        self._emit_event(TaskEvent(
            event_type="task-rejected",
            task_id=envelope.task_id,
            task_name=envelope.task_name,
            worker_id=self._config.worker_id,
            exception=reason,
        ))
        logger.warning("Rejected task %s: %s", envelope.task_id, reason)

    async def on_task_revoked(self, envelope: MessageEnvelope) -> None:
        await self._broker.acknowledge(envelope.delivery_tag)
        self._revoked_tasks.discard(envelope.task_id)
        self._emit_event(TaskEvent(
            event_type="task-revoked",
            task_id=envelope.task_id,
            task_name=envelope.task_name,
            worker_id=self._config.worker_id,
        ))
        logger.info("Task %s revoked", envelope.task_id)

    def revoke_task(self, task_id: str, terminate: bool = False) -> None:
        self._revoked_tasks.add(task_id)
        if terminate and task_id in self._active_tasks:
            self._active_tasks[task_id].cancel()

    def set_rate_limit(self, task_name: str, rate: float) -> None:
        self._rate_limiters[task_name] = RateLimiter(rate)

    def on(self, event_type: str, handler: Callable) -> None:
        if event_type not in self._event_handlers:
            self._event_handlers[event_type] = []
        self._event_handlers[event_type].append(handler)

    def _emit_event(self, event: TaskEvent) -> None:
        if not self._config.task_events:
            return
        handlers = self._event_handlers.get(event.event_type, [])
        wildcard_handlers = self._event_handlers.get("*", [])
        for handler in handlers + wildcard_handlers:
            try:
                result = handler(event)
                if asyncio.iscoroutine(result):
                    asyncio.ensure_future(result)
            except Exception as exc:
                logger.error("Event handler error: %s", exc)

    def get_stats(self) -> Dict[str, Any]:
        uptime = time.time() - self._started_at if self._started_at else 0
        return {
            "worker_id": self._config.worker_id,
            "queues": self._config.queues,
            "prefetch_count": self._config.prefetch_count,
            "active_tasks": len(self._active_tasks),
            "tasks_processed": self._tasks_processed,
            "tasks_failed": self._tasks_failed,
            "tasks_retried": self._tasks_retried,
            "uptime": uptime,
            "running": self._running,
        }

    async def process_task(self, envelope: MessageEnvelope) -> Any:
        handler = self._task_registry.get(envelope.task_name)
        if handler is None:
            raise KeyError(f"Unknown task: {envelope.task_name}")
        return await self._execute_task(handler, envelope)
