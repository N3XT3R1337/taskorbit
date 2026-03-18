from __future__ import annotations

import asyncio
import logging
import os
import platform
import time
import uuid
from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Callable, Dict, List, Optional, Set

from taskorbit.broker.base import Broker, HeartbeatPayload

logger = logging.getLogger(__name__)


class WorkerStatus(str, Enum):
    ONLINE = "ONLINE"
    OFFLINE = "OFFLINE"
    HEARTBEAT_EXPIRED = "HEARTBEAT_EXPIRED"
    UNKNOWN = "UNKNOWN"


@dataclass
class WorkerRecord:
    worker_id: str
    hostname: str = ""
    pid: int = 0
    status: WorkerStatus = WorkerStatus.UNKNOWN
    last_heartbeat: float = 0.0
    first_seen: float = field(default_factory=time.time)
    queues: List[str] = field(default_factory=list)
    active_tasks: int = 0
    processed: int = 0
    load: float = 0.0
    software: str = ""
    platform_info: str = ""

    def is_alive(self, timeout: float = 60.0) -> bool:
        if self.last_heartbeat == 0:
            return False
        return (time.time() - self.last_heartbeat) < timeout

    def to_dict(self) -> Dict[str, Any]:
        return {
            "worker_id": self.worker_id,
            "hostname": self.hostname,
            "pid": self.pid,
            "status": self.status.value,
            "last_heartbeat": self.last_heartbeat,
            "first_seen": self.first_seen,
            "queues": self.queues,
            "active_tasks": self.active_tasks,
            "processed": self.processed,
            "load": self.load,
            "software": self.software,
            "platform_info": self.platform_info,
        }


class HeartbeatManager:

    def __init__(
        self,
        broker: Broker,
        worker_id: str,
        interval: float = 10.0,
        queues: Optional[List[str]] = None,
    ) -> None:
        self._broker = broker
        self._worker_id = worker_id
        self._interval = interval
        self._queues = queues or []
        self._running = False
        self._task: Optional[asyncio.Task] = None
        self._active_tasks: Set[str] = set()
        self._processed_count = 0
        self._hostname = platform.node()
        self._pid = os.getpid()
        self._on_heartbeat_sent: Optional[Callable] = None
        self._last_sent: float = 0.0
        self._consecutive_failures = 0
        self._max_failures = 10

    @property
    def worker_id(self) -> str:
        return self._worker_id

    @property
    def last_sent(self) -> float:
        return self._last_sent

    async def start(self) -> None:
        if self._running:
            return
        self._running = True
        self._task = asyncio.create_task(self._heartbeat_loop())
        logger.info(
            "HeartbeatManager started for worker %s (interval=%.1fs)",
            self._worker_id,
            self._interval,
        )

    async def stop(self) -> None:
        self._running = False
        if self._task:
            self._task.cancel()
            try:
                await self._task
            except asyncio.CancelledError:
                pass
            self._task = None
        logger.info("HeartbeatManager stopped for worker %s", self._worker_id)

    def task_started(self, task_id: str) -> None:
        self._active_tasks.add(task_id)

    def task_finished(self, task_id: str) -> None:
        self._active_tasks.discard(task_id)
        self._processed_count += 1

    def set_queues(self, queues: List[str]) -> None:
        self._queues = list(queues)

    def on_heartbeat_sent(self, callback: Callable) -> None:
        self._on_heartbeat_sent = callback

    async def send_heartbeat(self) -> None:
        load = self._get_load()
        payload = HeartbeatPayload(
            worker_id=self._worker_id,
            timestamp=time.time(),
            active_tasks=len(self._active_tasks),
            load=load,
            processed=self._processed_count,
            pid=self._pid,
            hostname=self._hostname,
            queues=list(self._queues),
            state="BUSY" if self._active_tasks else "RUNNING",
        )
        await self._broker.heartbeat_send(self._worker_id, payload)
        self._last_sent = time.time()
        self._consecutive_failures = 0
        if self._on_heartbeat_sent:
            try:
                result = self._on_heartbeat_sent(payload)
                if asyncio.iscoroutine(result):
                    await result
            except Exception as exc:
                logger.error("Heartbeat callback error: %s", exc)

    def _get_load(self) -> float:
        try:
            load = os.getloadavg()[0]
        except (AttributeError, OSError):
            load = 0.0
        return load

    async def _heartbeat_loop(self) -> None:
        while self._running:
            try:
                await self.send_heartbeat()
                await asyncio.sleep(self._interval)
            except asyncio.CancelledError:
                break
            except Exception as exc:
                self._consecutive_failures += 1
                logger.error(
                    "Heartbeat send failed (%d/%d): %s",
                    self._consecutive_failures,
                    self._max_failures,
                    exc,
                )
                if self._consecutive_failures >= self._max_failures:
                    logger.critical(
                        "Too many heartbeat failures, stopping heartbeat for %s",
                        self._worker_id,
                    )
                    self._running = False
                    break
                await asyncio.sleep(min(self._interval, 5.0))

    def get_stats(self) -> Dict[str, Any]:
        return {
            "worker_id": self._worker_id,
            "running": self._running,
            "interval": self._interval,
            "last_sent": self._last_sent,
            "active_tasks": len(self._active_tasks),
            "processed": self._processed_count,
            "consecutive_failures": self._consecutive_failures,
        }


class HeartbeatMonitor:

    def __init__(
        self,
        broker: Broker,
        check_interval: float = 30.0,
        dead_timeout: float = 60.0,
    ) -> None:
        self._broker = broker
        self._check_interval = check_interval
        self._dead_timeout = dead_timeout
        self._running = False
        self._task: Optional[asyncio.Task] = None
        self._on_worker_dead: Optional[Callable] = None
        self._on_worker_recovered: Optional[Callable] = None
        self._known_dead: Set[str] = set()
        self._reclaim_on_death = True

    async def start(self) -> None:
        if self._running:
            return
        self._running = True
        self._task = asyncio.create_task(self._monitor_loop())
        logger.info(
            "HeartbeatMonitor started (interval=%.1fs, timeout=%.1fs)",
            self._check_interval,
            self._dead_timeout,
        )

    async def stop(self) -> None:
        self._running = False
        if self._task:
            self._task.cancel()
            try:
                await self._task
            except asyncio.CancelledError:
                pass
            self._task = None
        logger.info("HeartbeatMonitor stopped")

    def on_worker_dead(self, callback: Callable) -> None:
        self._on_worker_dead = callback

    def on_worker_recovered(self, callback: Callable) -> None:
        self._on_worker_recovered = callback

    def set_reclaim_on_death(self, enabled: bool) -> None:
        self._reclaim_on_death = enabled

    async def check_workers(self) -> List[str]:
        dead_workers = await self._broker.get_dead_workers(timeout=self._dead_timeout)
        newly_dead = []
        for worker_id in dead_workers:
            if worker_id not in self._known_dead:
                self._known_dead.add(worker_id)
                newly_dead.append(worker_id)
                logger.warning("Worker %s detected as dead", worker_id)
                if self._reclaim_on_death:
                    try:
                        reclaimed = await self._broker.reclaim_tasks(worker_id)
                        if reclaimed:
                            logger.info(
                                "Reclaimed %d tasks from dead worker %s",
                                len(reclaimed),
                                worker_id,
                            )
                    except Exception as exc:
                        logger.error(
                            "Failed to reclaim tasks from %s: %s", worker_id, exc
                        )
                if self._on_worker_dead:
                    try:
                        result = self._on_worker_dead(worker_id)
                        if asyncio.iscoroutine(result):
                            await result
                    except Exception as exc:
                        logger.error("Dead worker callback error: %s", exc)
        recovered = self._known_dead - set(dead_workers)
        for worker_id in recovered:
            self._known_dead.discard(worker_id)
            logger.info("Worker %s recovered", worker_id)
            if self._on_worker_recovered:
                try:
                    result = self._on_worker_recovered(worker_id)
                    if asyncio.iscoroutine(result):
                        await result
                except Exception as exc:
                    logger.error("Worker recovered callback error: %s", exc)
        return newly_dead

    async def _monitor_loop(self) -> None:
        while self._running:
            try:
                await self.check_workers()
                await asyncio.sleep(self._check_interval)
            except asyncio.CancelledError:
                break
            except Exception as exc:
                logger.error("HeartbeatMonitor error: %s", exc)
                await asyncio.sleep(self._check_interval)


class WorkerRegistry:

    def __init__(self, broker: Broker, sync_interval: float = 30.0) -> None:
        self._broker = broker
        self._sync_interval = sync_interval
        self._workers: Dict[str, WorkerRecord] = {}
        self._running = False
        self._task: Optional[asyncio.Task] = None
        self._on_worker_joined: Optional[Callable] = None
        self._on_worker_left: Optional[Callable] = None

    @property
    def workers(self) -> Dict[str, WorkerRecord]:
        return dict(self._workers)

    @property
    def active_workers(self) -> List[WorkerRecord]:
        return [w for w in self._workers.values() if w.is_alive()]

    @property
    def worker_count(self) -> int:
        return len(self._workers)

    @property
    def active_count(self) -> int:
        return len(self.active_workers)

    async def start(self) -> None:
        if self._running:
            return
        self._running = True
        self._task = asyncio.create_task(self._sync_loop())
        logger.info("WorkerRegistry started (sync_interval=%.1fs)", self._sync_interval)

    async def stop(self) -> None:
        self._running = False
        if self._task:
            self._task.cancel()
            try:
                await self._task
            except asyncio.CancelledError:
                pass
            self._task = None
        logger.info("WorkerRegistry stopped")

    def on_worker_joined(self, callback: Callable) -> None:
        self._on_worker_joined = callback

    def on_worker_left(self, callback: Callable) -> None:
        self._on_worker_left = callback

    async def update_worker(self, payload: HeartbeatPayload) -> None:
        worker_id = payload.worker_id
        is_new = worker_id not in self._workers
        if is_new:
            record = WorkerRecord(
                worker_id=worker_id,
                hostname=payload.hostname,
                pid=payload.pid,
                status=WorkerStatus.ONLINE,
                first_seen=time.time(),
                queues=payload.queues,
                software="taskorbit",
                platform_info=platform.platform(),
            )
            self._workers[worker_id] = record
        else:
            record = self._workers[worker_id]
        record.last_heartbeat = payload.timestamp
        record.active_tasks = payload.active_tasks
        record.processed = payload.processed
        record.load = payload.load
        record.queues = payload.queues
        record.pid = payload.pid
        record.hostname = payload.hostname
        if payload.state == "RUNNING" or payload.state == "BUSY":
            record.status = WorkerStatus.ONLINE
        if is_new and self._on_worker_joined:
            try:
                result = self._on_worker_joined(record)
                if asyncio.iscoroutine(result):
                    await result
            except Exception as exc:
                logger.error("Worker joined callback error: %s", exc)

    async def remove_worker(self, worker_id: str) -> Optional[WorkerRecord]:
        record = self._workers.pop(worker_id, None)
        if record and self._on_worker_left:
            record.status = WorkerStatus.OFFLINE
            try:
                result = self._on_worker_left(record)
                if asyncio.iscoroutine(result):
                    await result
            except Exception as exc:
                logger.error("Worker left callback error: %s", exc)
        return record

    def get_worker(self, worker_id: str) -> Optional[WorkerRecord]:
        return self._workers.get(worker_id)

    def get_workers_for_queue(self, queue: str) -> List[WorkerRecord]:
        return [
            w for w in self._workers.values()
            if queue in w.queues and w.is_alive()
        ]

    def get_least_loaded_worker(self, queue: Optional[str] = None) -> Optional[WorkerRecord]:
        candidates = self.active_workers
        if queue:
            candidates = [w for w in candidates if queue in w.queues]
        if not candidates:
            return None
        return min(candidates, key=lambda w: w.load)

    async def _sync_loop(self) -> None:
        while self._running:
            try:
                expired = []
                for worker_id, record in self._workers.items():
                    if not record.is_alive(timeout=120.0):
                        expired.append(worker_id)
                        record.status = WorkerStatus.HEARTBEAT_EXPIRED
                for worker_id in expired:
                    await self.remove_worker(worker_id)
                    logger.info("Removed expired worker %s from registry", worker_id)
                await asyncio.sleep(self._sync_interval)
            except asyncio.CancelledError:
                break
            except Exception as exc:
                logger.error("WorkerRegistry sync error: %s", exc)
                await asyncio.sleep(self._sync_interval)

    def get_stats(self) -> Dict[str, Any]:
        by_status: Dict[str, int] = {}
        for record in self._workers.values():
            s = record.status.value
            by_status[s] = by_status.get(s, 0) + 1
        total_active = sum(w.active_tasks for w in self._workers.values())
        total_processed = sum(w.processed for w in self._workers.values())
        return {
            "total_workers": len(self._workers),
            "active_workers": self.active_count,
            "by_status": by_status,
            "total_active_tasks": total_active,
            "total_processed": total_processed,
            "workers": {wid: w.to_dict() for wid, w in self._workers.items()},
        }
