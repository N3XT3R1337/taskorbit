from __future__ import annotations

import asyncio
import enum
import logging
import multiprocessing
import os
import signal
import sys
import time
import uuid
from dataclasses import dataclass, field
from multiprocessing import Process, Queue as MPQueue
from typing import Any, Callable, Dict, List, Optional, Set

logger = logging.getLogger(__name__)


class WorkerState(str, enum.Enum):
    STARTING = "STARTING"
    RUNNING = "RUNNING"
    BUSY = "BUSY"
    STOPPING = "STOPPING"
    STOPPED = "STOPPED"
    CRASHED = "CRASHED"


@dataclass
class WorkerInfo:
    worker_id: str
    pid: int = 0
    state: WorkerState = WorkerState.STOPPED
    started_at: float = 0.0
    last_heartbeat: float = 0.0
    tasks_processed: int = 0
    current_task: Optional[str] = None
    current_task_started: Optional[float] = None
    max_tasks: int = 0

    def is_alive(self) -> bool:
        return self.state in (WorkerState.RUNNING, WorkerState.BUSY, WorkerState.STARTING)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "worker_id": self.worker_id,
            "pid": self.pid,
            "state": self.state.value,
            "started_at": self.started_at,
            "last_heartbeat": self.last_heartbeat,
            "tasks_processed": self.tasks_processed,
            "current_task": self.current_task,
            "current_task_started": self.current_task_started,
            "max_tasks": self.max_tasks,
        }


@dataclass
class PoolConfig:
    concurrency: int = 4
    max_tasks_per_child: int = 0
    task_timeout: float = 300.0
    graceful_timeout: float = 30.0
    prefetch_multiplier: int = 4
    worker_init: Optional[Callable] = None
    worker_shutdown: Optional[Callable] = None
    pool_name: str = "taskorbit"


def _worker_process(
    worker_id: str,
    task_queue: MPQueue,
    result_queue: MPQueue,
    control_queue: MPQueue,
    max_tasks: int,
    task_timeout: float,
    init_func: Optional[Callable],
) -> None:
    tasks_done = 0
    running = True

    def _handle_sigterm(signum: int, frame: Any) -> None:
        nonlocal running
        running = False

    if sys.platform != "win32":
        signal.signal(signal.SIGTERM, _handle_sigterm)

    if init_func:
        try:
            init_func()
        except Exception as exc:
            result_queue.put({
                "type": "init_error",
                "worker_id": worker_id,
                "error": str(exc),
            })
            return

    result_queue.put({
        "type": "started",
        "worker_id": worker_id,
        "pid": os.getpid(),
    })

    while running:
        try:
            if not control_queue.empty():
                try:
                    cmd = control_queue.get_nowait()
                    if cmd.get("action") == "stop":
                        break
                except Exception:
                    pass

            try:
                task_data = task_queue.get(timeout=1.0)
            except Exception:
                continue

            if task_data is None:
                break

            task_id = task_data.get("task_id", "unknown")
            func = task_data.get("func")
            args = task_data.get("args", ())
            kwargs = task_data.get("kwargs", {})

            result_queue.put({
                "type": "task_started",
                "worker_id": worker_id,
                "task_id": task_id,
                "timestamp": time.time(),
            })

            try:
                result = func(*args, **kwargs)
                result_queue.put({
                    "type": "task_completed",
                    "worker_id": worker_id,
                    "task_id": task_id,
                    "result": result,
                    "timestamp": time.time(),
                })
            except Exception as exc:
                result_queue.put({
                    "type": "task_failed",
                    "worker_id": worker_id,
                    "task_id": task_id,
                    "error": str(exc),
                    "error_type": type(exc).__name__,
                    "timestamp": time.time(),
                })

            tasks_done += 1
            if 0 < max_tasks <= tasks_done:
                result_queue.put({
                    "type": "max_tasks_reached",
                    "worker_id": worker_id,
                    "tasks_done": tasks_done,
                })
                break

        except KeyboardInterrupt:
            break
        except Exception as exc:
            result_queue.put({
                "type": "worker_error",
                "worker_id": worker_id,
                "error": str(exc),
            })

    result_queue.put({
        "type": "stopped",
        "worker_id": worker_id,
        "tasks_done": tasks_done,
    })


class WorkerPool:

    def __init__(self, config: Optional[PoolConfig] = None) -> None:
        self._config = config or PoolConfig()
        self._workers: Dict[str, WorkerInfo] = {}
        self._processes: Dict[str, Process] = {}
        self._task_queues: Dict[str, MPQueue] = {}
        self._control_queues: Dict[str, MPQueue] = {}
        self._result_queue: MPQueue = MPQueue()
        self._running = False
        self._monitor_task: Optional[asyncio.Task] = None
        self._result_task: Optional[asyncio.Task] = None
        self._on_task_completed: Optional[Callable] = None
        self._on_task_failed: Optional[Callable] = None
        self._on_worker_crashed: Optional[Callable] = None
        self._pending_tasks: Dict[str, Dict[str, Any]] = {}
        self._total_tasks_processed = 0
        self._pool_id = f"{self._config.pool_name}-{uuid.uuid4().hex[:8]}"

    @property
    def size(self) -> int:
        return len([w for w in self._workers.values() if w.is_alive()])

    @property
    def running(self) -> bool:
        return self._running

    async def start(self) -> None:
        if self._running:
            return
        self._running = True
        for i in range(self._config.concurrency):
            await self._spawn_worker()
        self._monitor_task = asyncio.create_task(self._monitor_loop())
        self._result_task = asyncio.create_task(self._result_loop())
        logger.info(
            "WorkerPool %s started with %d workers",
            self._pool_id,
            self._config.concurrency,
        )

    async def stop(self, graceful: bool = True) -> None:
        if not self._running:
            return
        self._running = False
        if graceful:
            for worker_id, info in list(self._workers.items()):
                if info.is_alive():
                    await self._stop_worker(worker_id, graceful=True)
            deadline = time.time() + self._config.graceful_timeout
            while time.time() < deadline:
                alive = [w for w in self._workers.values() if w.is_alive()]
                if not alive:
                    break
                await asyncio.sleep(0.5)
        for worker_id, process in list(self._processes.items()):
            if process.is_alive():
                process.terminate()
                process.join(timeout=5)
                if process.is_alive():
                    process.kill()
                    process.join(timeout=2)
        if self._monitor_task:
            self._monitor_task.cancel()
            try:
                await self._monitor_task
            except asyncio.CancelledError:
                pass
        if self._result_task:
            self._result_task.cancel()
            try:
                await self._result_task
            except asyncio.CancelledError:
                pass
        self._processes.clear()
        self._workers.clear()
        self._task_queues.clear()
        self._control_queues.clear()
        logger.info("WorkerPool %s stopped", self._pool_id)

    async def scale_up(self, count: int = 1) -> List[str]:
        new_workers = []
        for _ in range(count):
            worker_id = await self._spawn_worker()
            new_workers.append(worker_id)
        logger.info("Scaled up by %d workers, total: %d", count, self.size)
        return new_workers

    async def scale_down(self, count: int = 1) -> List[str]:
        removed = []
        idle_workers = [
            w for w in self._workers.values()
            if w.state == WorkerState.RUNNING
        ]
        idle_workers.sort(key=lambda w: w.tasks_processed)
        for worker_info in idle_workers[:count]:
            await self._stop_worker(worker_info.worker_id, graceful=True)
            removed.append(worker_info.worker_id)
        logger.info("Scaled down by %d workers, total: %d", len(removed), self.size)
        return removed

    async def restart_worker(self, worker_id: str) -> Optional[str]:
        if worker_id not in self._workers:
            return None
        await self._stop_worker(worker_id, graceful=True)
        deadline = time.time() + self._config.graceful_timeout
        while time.time() < deadline:
            info = self._workers.get(worker_id)
            if info is None or info.state == WorkerState.STOPPED:
                break
            await asyncio.sleep(0.5)
        self._cleanup_worker(worker_id)
        new_id = await self._spawn_worker()
        logger.info("Restarted worker %s as %s", worker_id, new_id)
        return new_id

    def get_stats(self) -> Dict[str, Any]:
        workers_by_state: Dict[str, int] = {}
        for info in self._workers.values():
            state = info.state.value
            workers_by_state[state] = workers_by_state.get(state, 0) + 1
        return {
            "pool_id": self._pool_id,
            "running": self._running,
            "concurrency": self._config.concurrency,
            "active_workers": self.size,
            "total_workers": len(self._workers),
            "workers_by_state": workers_by_state,
            "total_tasks_processed": self._total_tasks_processed,
            "pending_tasks": len(self._pending_tasks),
            "workers": {wid: w.to_dict() for wid, w in self._workers.items()},
        }

    def submit_task(self, worker_id: str, task_data: Dict[str, Any]) -> bool:
        if worker_id not in self._task_queues:
            return False
        info = self._workers.get(worker_id)
        if info is None or not info.is_alive():
            return False
        task_id = task_data.get("task_id", uuid.uuid4().hex)
        self._pending_tasks[task_id] = task_data
        self._task_queues[worker_id].put(task_data)
        return True

    def get_idle_worker(self) -> Optional[str]:
        for worker_id, info in self._workers.items():
            if info.state == WorkerState.RUNNING:
                return worker_id
        return None

    async def _spawn_worker(self) -> str:
        worker_id = f"{self._pool_id}-worker-{uuid.uuid4().hex[:8]}"
        task_queue = MPQueue()
        control_queue = MPQueue()
        info = WorkerInfo(
            worker_id=worker_id,
            state=WorkerState.STARTING,
            started_at=time.time(),
            max_tasks=self._config.max_tasks_per_child,
        )
        self._workers[worker_id] = info
        self._task_queues[worker_id] = task_queue
        self._control_queues[worker_id] = control_queue
        process = Process(
            target=_worker_process,
            args=(
                worker_id,
                task_queue,
                self._result_queue,
                control_queue,
                self._config.max_tasks_per_child,
                self._config.task_timeout,
                self._config.worker_init,
            ),
            daemon=True,
            name=worker_id,
        )
        process.start()
        self._processes[worker_id] = process
        info.pid = process.pid or 0
        logger.debug("Spawned worker %s (pid=%d)", worker_id, info.pid)
        return worker_id

    async def _stop_worker(self, worker_id: str, graceful: bool = True) -> None:
        info = self._workers.get(worker_id)
        if info is None:
            return
        info.state = WorkerState.STOPPING
        if graceful and worker_id in self._control_queues:
            try:
                self._control_queues[worker_id].put({"action": "stop"})
            except Exception:
                pass
        if worker_id in self._task_queues:
            try:
                self._task_queues[worker_id].put(None)
            except Exception:
                pass

    def _cleanup_worker(self, worker_id: str) -> None:
        process = self._processes.pop(worker_id, None)
        if process and process.is_alive():
            process.terminate()
            process.join(timeout=2)
        self._task_queues.pop(worker_id, None)
        self._control_queues.pop(worker_id, None)
        self._workers.pop(worker_id, None)

    async def _monitor_loop(self) -> None:
        while self._running:
            try:
                for worker_id, process in list(self._processes.items()):
                    info = self._workers.get(worker_id)
                    if info is None:
                        continue
                    if not process.is_alive() and info.state not in (
                        WorkerState.STOPPED,
                        WorkerState.STOPPING,
                    ):
                        exit_code = process.exitcode
                        logger.warning(
                            "Worker %s crashed (exit=%s)", worker_id, exit_code
                        )
                        info.state = WorkerState.CRASHED
                        if self._on_worker_crashed:
                            try:
                                self._on_worker_crashed(worker_id, exit_code)
                            except Exception:
                                pass
                        self._cleanup_worker(worker_id)
                        if self._running:
                            await self._spawn_worker()
                    elif info.state == WorkerState.BUSY and info.current_task_started:
                        elapsed = time.time() - info.current_task_started
                        if elapsed > self._config.task_timeout:
                            logger.warning(
                                "Task timeout for worker %s (%.1fs)",
                                worker_id,
                                elapsed,
                            )
                            process.terminate()
                            process.join(timeout=5)
                            if process.is_alive():
                                process.kill()
                                process.join(timeout=2)
                            info.state = WorkerState.CRASHED
                            self._cleanup_worker(worker_id)
                            if self._running:
                                await self._spawn_worker()
                await asyncio.sleep(1)
            except asyncio.CancelledError:
                break
            except Exception as exc:
                logger.error("Monitor loop error: %s", exc)
                await asyncio.sleep(1)

    async def _result_loop(self) -> None:
        loop = asyncio.get_event_loop()
        while self._running:
            try:
                try:
                    msg = await loop.run_in_executor(
                        None, lambda: self._result_queue.get(timeout=0.5)
                    )
                except Exception:
                    continue
                msg_type = msg.get("type")
                worker_id = msg.get("worker_id")
                info = self._workers.get(worker_id)
                if msg_type == "started":
                    if info:
                        info.state = WorkerState.RUNNING
                        info.pid = msg.get("pid", 0)
                        info.last_heartbeat = time.time()
                    logger.debug("Worker %s started (pid=%d)", worker_id, msg.get("pid", 0))
                elif msg_type == "task_started":
                    if info:
                        info.state = WorkerState.BUSY
                        info.current_task = msg.get("task_id")
                        info.current_task_started = msg.get("timestamp")
                        info.last_heartbeat = time.time()
                elif msg_type == "task_completed":
                    task_id = msg.get("task_id")
                    if info:
                        info.state = WorkerState.RUNNING
                        info.current_task = None
                        info.current_task_started = None
                        info.tasks_processed += 1
                        info.last_heartbeat = time.time()
                    self._total_tasks_processed += 1
                    self._pending_tasks.pop(task_id, None)
                    if self._on_task_completed:
                        try:
                            self._on_task_completed(task_id, msg.get("result"))
                        except Exception:
                            pass
                elif msg_type == "task_failed":
                    task_id = msg.get("task_id")
                    if info:
                        info.state = WorkerState.RUNNING
                        info.current_task = None
                        info.current_task_started = None
                        info.tasks_processed += 1
                        info.last_heartbeat = time.time()
                    self._total_tasks_processed += 1
                    self._pending_tasks.pop(task_id, None)
                    if self._on_task_failed:
                        try:
                            self._on_task_failed(
                                task_id, msg.get("error"), msg.get("error_type")
                            )
                        except Exception:
                            pass
                elif msg_type == "max_tasks_reached":
                    logger.info(
                        "Worker %s reached max tasks (%d)",
                        worker_id,
                        msg.get("tasks_done", 0),
                    )
                elif msg_type == "stopped":
                    if info:
                        info.state = WorkerState.STOPPED
                    logger.debug("Worker %s stopped", worker_id)
                elif msg_type == "init_error":
                    logger.error(
                        "Worker %s init failed: %s", worker_id, msg.get("error")
                    )
                    if info:
                        info.state = WorkerState.CRASHED
                elif msg_type == "worker_error":
                    logger.error(
                        "Worker %s error: %s", worker_id, msg.get("error")
                    )
            except asyncio.CancelledError:
                break
            except Exception as exc:
                logger.error("Result loop error: %s", exc)
                await asyncio.sleep(0.5)

    def set_callbacks(
        self,
        on_task_completed: Optional[Callable] = None,
        on_task_failed: Optional[Callable] = None,
        on_worker_crashed: Optional[Callable] = None,
    ) -> None:
        self._on_task_completed = on_task_completed
        self._on_task_failed = on_task_failed
        self._on_worker_crashed = on_worker_crashed
