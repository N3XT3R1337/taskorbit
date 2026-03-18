from __future__ import annotations

import asyncio
import logging
import time
import uuid
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from typing import Any, Callable, Dict, List, Optional, Union

from taskorbit.scheduling.cron import CronExpression, CronParser

logger = logging.getLogger(__name__)


@dataclass
class PeriodicTask:
    name: str
    task_name: str
    args: tuple = ()
    kwargs: dict = field(default_factory=dict)
    schedule: Optional[float] = None
    cron: Optional[str] = None
    enabled: bool = True
    last_run: Optional[float] = None
    run_count: int = 0
    max_runs: int = 0
    queue: str = "taskorbit.default"
    priority: int = 5
    expires_after: Optional[float] = None
    task_id_prefix: str = ""
    jitter: float = 0.0
    coalesce: bool = True
    misfire_grace_time: Optional[float] = None

    _cron_expr: Optional[CronExpression] = field(default=None, repr=False, init=False)

    def __post_init__(self) -> None:
        if not self.task_id_prefix:
            self.task_id_prefix = f"periodic-{self.name}"
        if self.cron:
            self._cron_expr = CronParser.parse(self.cron)
        if not self.schedule and not self.cron:
            raise ValueError("Either schedule (interval) or cron must be set")

    def get_next_run(self, now: Optional[float] = None) -> Optional[float]:
        if not self.enabled:
            return None
        if 0 < self.max_runs <= self.run_count:
            return None
        current_time = now or time.time()
        if self.schedule:
            if self.last_run is None:
                return current_time
            return self.last_run + self.schedule
        if self._cron_expr:
            from_dt = datetime.fromtimestamp(self.last_run if self.last_run else current_time)
            next_dt = self._cron_expr.next_run(from_dt)
            return next_dt.timestamp()
        return None

    def is_due(self, now: Optional[float] = None) -> bool:
        if not self.enabled:
            return False
        if 0 < self.max_runs <= self.run_count:
            return False
        next_run = self.get_next_run(now)
        if next_run is None:
            return False
        current_time = now or time.time()
        if current_time >= next_run:
            if self.misfire_grace_time is not None:
                if current_time - next_run > self.misfire_grace_time:
                    return False
            return True
        return False

    def record_run(self, timestamp: Optional[float] = None) -> None:
        self.last_run = timestamp or time.time()
        self.run_count += 1

    def generate_task_id(self) -> str:
        return f"{self.task_id_prefix}-{uuid.uuid4().hex[:12]}"

    def to_dict(self) -> Dict[str, Any]:
        return {
            "name": self.name,
            "task_name": self.task_name,
            "args": list(self.args),
            "kwargs": self.kwargs,
            "schedule": self.schedule,
            "cron": self.cron,
            "enabled": self.enabled,
            "last_run": self.last_run,
            "run_count": self.run_count,
            "max_runs": self.max_runs,
            "queue": self.queue,
            "priority": self.priority,
            "task_id_prefix": self.task_id_prefix,
        }


class PeriodicScheduler:

    def __init__(
        self,
        publish_callback: Optional[Callable] = None,
        tick_interval: float = 1.0,
    ) -> None:
        self._tasks: Dict[str, PeriodicTask] = {}
        self._publish_callback = publish_callback
        self._tick_interval = tick_interval
        self._running = False
        self._task: Optional[asyncio.Task] = None
        self._on_task_dispatched: Optional[Callable] = None
        self._on_task_skipped: Optional[Callable] = None
        self._lock = asyncio.Lock()
        self._dispatched_count = 0
        self._skipped_count = 0
        self._started_at: Optional[float] = None

    @property
    def running(self) -> bool:
        return self._running

    @property
    def task_count(self) -> int:
        return len(self._tasks)

    async def start(self) -> None:
        if self._running:
            return
        self._running = True
        self._started_at = time.time()
        self._task = asyncio.create_task(self._scheduler_loop())
        logger.info("PeriodicScheduler started with %d tasks", len(self._tasks))

    async def stop(self) -> None:
        self._running = False
        if self._task:
            self._task.cancel()
            try:
                await self._task
            except asyncio.CancelledError:
                pass
            self._task = None
        logger.info("PeriodicScheduler stopped")

    async def add_task(self, task: PeriodicTask) -> None:
        async with self._lock:
            self._tasks[task.name] = task
        logger.info("Added periodic task: %s", task.name)

    async def remove_task(self, name: str) -> Optional[PeriodicTask]:
        async with self._lock:
            task = self._tasks.pop(name, None)
        if task:
            logger.info("Removed periodic task: %s", name)
        return task

    async def enable_task(self, name: str) -> bool:
        async with self._lock:
            task = self._tasks.get(name)
            if task:
                task.enabled = True
                logger.info("Enabled periodic task: %s", name)
                return True
        return False

    async def disable_task(self, name: str) -> bool:
        async with self._lock:
            task = self._tasks.get(name)
            if task:
                task.enabled = False
                logger.info("Disabled periodic task: %s", name)
                return True
        return False

    def get_schedule(self) -> List[Dict[str, Any]]:
        now = time.time()
        schedule = []
        for task in self._tasks.values():
            next_run = task.get_next_run(now)
            entry = task.to_dict()
            entry["next_run"] = next_run
            entry["is_due"] = task.is_due(now)
            schedule.append(entry)
        schedule.sort(key=lambda x: x.get("next_run") or float("inf"))
        return schedule

    async def tick(self) -> List[str]:
        dispatched = []
        now = time.time()
        async with self._lock:
            tasks_snapshot = list(self._tasks.values())
        for task in tasks_snapshot:
            if not task.is_due(now):
                continue
            if task.coalesce and task.last_run:
                next_run = task.get_next_run(now)
                if next_run and now - next_run > (task.schedule or 60):
                    self._skipped_count += 1
                    if self._on_task_skipped:
                        try:
                            result = self._on_task_skipped(task)
                            if asyncio.iscoroutine(result):
                                await result
                        except Exception:
                            pass
            try:
                await self._dispatch_task(task)
                task.record_run(now)
                dispatched.append(task.name)
                self._dispatched_count += 1
            except Exception as exc:
                logger.error("Failed to dispatch periodic task %s: %s", task.name, exc)
        return dispatched

    async def _dispatch_task(self, task: PeriodicTask) -> None:
        if self._publish_callback is None:
            logger.warning("No publish callback set, cannot dispatch %s", task.name)
            return
        task_id = task.generate_task_id()
        dispatch_data = {
            "task_id": task_id,
            "task_name": task.task_name,
            "args": task.args,
            "kwargs": task.kwargs,
            "queue": task.queue,
            "priority": task.priority,
        }
        if task.expires_after:
            dispatch_data["expires"] = time.time() + task.expires_after
        result = self._publish_callback(dispatch_data)
        if asyncio.iscoroutine(result):
            await result
        if self._on_task_dispatched:
            try:
                cb_result = self._on_task_dispatched(task, task_id)
                if asyncio.iscoroutine(cb_result):
                    await cb_result
            except Exception as exc:
                logger.error("Dispatch callback error: %s", exc)

    async def _scheduler_loop(self) -> None:
        while self._running:
            try:
                await self.tick()
                await asyncio.sleep(self._tick_interval)
            except asyncio.CancelledError:
                break
            except Exception as exc:
                logger.error("Scheduler loop error: %s", exc)
                await asyncio.sleep(self._tick_interval)

    def on_task_dispatched(self, callback: Callable) -> None:
        self._on_task_dispatched = callback

    def on_task_skipped(self, callback: Callable) -> None:
        self._on_task_skipped = callback

    def get_stats(self) -> Dict[str, Any]:
        uptime = time.time() - self._started_at if self._started_at else 0
        enabled = sum(1 for t in self._tasks.values() if t.enabled)
        return {
            "running": self._running,
            "total_tasks": len(self._tasks),
            "enabled_tasks": enabled,
            "dispatched_count": self._dispatched_count,
            "skipped_count": self._skipped_count,
            "tick_interval": self._tick_interval,
            "uptime": uptime,
        }
