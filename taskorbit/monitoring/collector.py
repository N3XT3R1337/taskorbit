import time
import threading
from collections import deque, defaultdict
from dataclasses import dataclass, field
from typing import Any, Optional


@dataclass
class TaskEvent:
    task_id: str
    task_name: str
    queue: str
    timestamp: float
    event_type: str
    worker_id: Optional[str] = None
    runtime: Optional[float] = None
    error: Optional[str] = None
    traceback: Optional[str] = None
    retry_count: int = 0
    args: Optional[tuple] = None
    kwargs: Optional[dict] = None


@dataclass
class WorkerInfo:
    worker_id: str
    status: str = "online"
    last_heartbeat: float = 0.0
    started_at: float = 0.0
    tasks_completed: int = 0
    tasks_failed: int = 0
    current_task: Optional[str] = None
    queues: list = field(default_factory=list)
    concurrency: int = 1
    hostname: Optional[str] = None
    pid: Optional[int] = None
    cpu_usage: float = 0.0
    memory_usage: float = 0.0


class MetricsCollector:

    DEFAULT_WINDOW_SIZE = 10000
    DEFAULT_TIME_WINDOW = 3600

    def __init__(self, window_size: int = DEFAULT_WINDOW_SIZE):
        self._lock = threading.Lock()
        self._window_size = window_size

        self._task_started_events: deque[TaskEvent] = deque(maxlen=window_size)
        self._task_completed_events: deque[TaskEvent] = deque(maxlen=window_size)
        self._task_failed_events: deque[TaskEvent] = deque(maxlen=window_size)
        self._task_retried_events: deque[TaskEvent] = deque(maxlen=window_size)
        self._all_events: deque[TaskEvent] = deque(maxlen=window_size * 4)

        self._workers: dict[str, WorkerInfo] = {}

        self._active_tasks: dict[str, TaskEvent] = {}
        self._task_history: dict[str, list[TaskEvent]] = defaultdict(list)

        self._queue_stats: dict[str, dict[str, int]] = defaultdict(
            lambda: {"started": 0, "completed": 0, "failed": 0, "retried": 0}
        )

        self._total_started = 0
        self._total_completed = 0
        self._total_failed = 0
        self._total_retried = 0

    def task_started(
        self,
        task_id: str,
        task_name: str,
        queue: str,
        worker_id: Optional[str] = None,
        args: Optional[tuple] = None,
        kwargs: Optional[dict] = None,
    ) -> None:
        with self._lock:
            event = TaskEvent(
                task_id=task_id,
                task_name=task_name,
                queue=queue,
                timestamp=time.time(),
                event_type="started",
                worker_id=worker_id,
                args=args,
                kwargs=kwargs,
            )
            self._task_started_events.append(event)
            self._all_events.append(event)
            self._active_tasks[task_id] = event
            self._task_history[task_id].append(event)
            self._queue_stats[queue]["started"] += 1
            self._total_started += 1

            if worker_id and worker_id in self._workers:
                self._workers[worker_id].current_task = task_id

    def task_completed(
        self,
        task_id: str,
        task_name: str,
        queue: str,
        runtime: float,
        worker_id: Optional[str] = None,
    ) -> None:
        with self._lock:
            event = TaskEvent(
                task_id=task_id,
                task_name=task_name,
                queue=queue,
                timestamp=time.time(),
                event_type="completed",
                worker_id=worker_id,
                runtime=runtime,
            )
            self._task_completed_events.append(event)
            self._all_events.append(event)
            self._active_tasks.pop(task_id, None)
            self._task_history[task_id].append(event)
            self._queue_stats[queue]["completed"] += 1
            self._total_completed += 1

            if worker_id and worker_id in self._workers:
                self._workers[worker_id].tasks_completed += 1
                self._workers[worker_id].current_task = None

    def task_failed(
        self,
        task_id: str,
        task_name: str,
        queue: str,
        error: str,
        traceback: Optional[str] = None,
        runtime: Optional[float] = None,
        worker_id: Optional[str] = None,
    ) -> None:
        with self._lock:
            event = TaskEvent(
                task_id=task_id,
                task_name=task_name,
                queue=queue,
                timestamp=time.time(),
                event_type="failed",
                worker_id=worker_id,
                runtime=runtime,
                error=error,
                traceback=traceback,
            )
            self._task_failed_events.append(event)
            self._all_events.append(event)
            self._active_tasks.pop(task_id, None)
            self._task_history[task_id].append(event)
            self._queue_stats[queue]["failed"] += 1
            self._total_failed += 1

            if worker_id and worker_id in self._workers:
                self._workers[worker_id].tasks_failed += 1
                self._workers[worker_id].current_task = None

    def task_retried(
        self,
        task_id: str,
        task_name: str,
        queue: str,
        retry_count: int,
        error: Optional[str] = None,
        worker_id: Optional[str] = None,
    ) -> None:
        with self._lock:
            event = TaskEvent(
                task_id=task_id,
                task_name=task_name,
                queue=queue,
                timestamp=time.time(),
                event_type="retried",
                worker_id=worker_id,
                retry_count=retry_count,
                error=error,
            )
            self._task_retried_events.append(event)
            self._all_events.append(event)
            self._task_history[task_id].append(event)
            self._queue_stats[queue]["retried"] += 1
            self._total_retried += 1

    def worker_online(
        self,
        worker_id: str,
        queues: Optional[list[str]] = None,
        concurrency: int = 1,
        hostname: Optional[str] = None,
        pid: Optional[int] = None,
    ) -> None:
        with self._lock:
            now = time.time()
            self._workers[worker_id] = WorkerInfo(
                worker_id=worker_id,
                status="online",
                last_heartbeat=now,
                started_at=now,
                queues=queues or [],
                concurrency=concurrency,
                hostname=hostname,
                pid=pid,
            )

    def worker_offline(self, worker_id: str) -> None:
        with self._lock:
            if worker_id in self._workers:
                self._workers[worker_id].status = "offline"
                self._workers[worker_id].current_task = None

    def worker_heartbeat(
        self,
        worker_id: str,
        cpu_usage: float = 0.0,
        memory_usage: float = 0.0,
        current_task: Optional[str] = None,
    ) -> None:
        with self._lock:
            if worker_id in self._workers:
                worker = self._workers[worker_id]
                worker.last_heartbeat = time.time()
                worker.cpu_usage = cpu_usage
                worker.memory_usage = memory_usage
                if current_task is not None:
                    worker.current_task = current_task

    def get_task_stats(self) -> dict[str, Any]:
        with self._lock:
            return {
                "total_started": self._total_started,
                "total_completed": self._total_completed,
                "total_failed": self._total_failed,
                "total_retried": self._total_retried,
                "active": len(self._active_tasks),
                "success_rate": (
                    self._total_completed / self._total_started * 100
                    if self._total_started > 0
                    else 0.0
                ),
            }

    def get_worker_stats(self) -> dict[str, Any]:
        with self._lock:
            online = sum(1 for w in self._workers.values() if w.status == "online")
            offline = sum(1 for w in self._workers.values() if w.status == "offline")
            return {
                "total": len(self._workers),
                "online": online,
                "offline": offline,
                "workers": {
                    wid: {
                        "worker_id": w.worker_id,
                        "status": w.status,
                        "last_heartbeat": w.last_heartbeat,
                        "started_at": w.started_at,
                        "tasks_completed": w.tasks_completed,
                        "tasks_failed": w.tasks_failed,
                        "current_task": w.current_task,
                        "queues": w.queues,
                        "concurrency": w.concurrency,
                        "hostname": w.hostname,
                        "pid": w.pid,
                        "cpu_usage": w.cpu_usage,
                        "memory_usage": w.memory_usage,
                    }
                    for wid, w in self._workers.items()
                },
            }

    def get_queue_stats(self) -> dict[str, dict[str, int]]:
        with self._lock:
            return dict(self._queue_stats)

    def get_throughput(self, window: float = DEFAULT_TIME_WINDOW) -> dict[str, Any]:
        with self._lock:
            now = time.time()
            cutoff = now - window

            completed_in_window = sum(
                1
                for e in self._task_completed_events
                if e.timestamp >= cutoff
            )
            failed_in_window = sum(
                1
                for e in self._task_failed_events
                if e.timestamp >= cutoff
            )
            started_in_window = sum(
                1
                for e in self._task_started_events
                if e.timestamp >= cutoff
            )

            tasks_per_second = completed_in_window / window if window > 0 else 0.0

            buckets: dict[int, int] = defaultdict(int)
            bucket_size = max(window / 60, 1)
            for e in self._task_completed_events:
                if e.timestamp >= cutoff:
                    bucket = int((e.timestamp - cutoff) / bucket_size)
                    buckets[bucket] += 1

            return {
                "window_seconds": window,
                "started": started_in_window,
                "completed": completed_in_window,
                "failed": failed_in_window,
                "tasks_per_second": round(tasks_per_second, 4),
                "buckets": dict(buckets),
            }

    def get_failure_rate(self, window: float = DEFAULT_TIME_WINDOW) -> dict[str, Any]:
        with self._lock:
            now = time.time()
            cutoff = now - window

            total_in_window = sum(
                1
                for e in self._all_events
                if e.timestamp >= cutoff and e.event_type in ("completed", "failed")
            )
            failed_in_window = sum(
                1
                for e in self._task_failed_events
                if e.timestamp >= cutoff
            )

            rate = (
                failed_in_window / total_in_window * 100
                if total_in_window > 0
                else 0.0
            )

            return {
                "window_seconds": window,
                "total_finished": total_in_window,
                "failed": failed_in_window,
                "failure_rate_percent": round(rate, 2),
            }

    def get_avg_runtime(self, window: float = DEFAULT_TIME_WINDOW) -> dict[str, Any]:
        with self._lock:
            now = time.time()
            cutoff = now - window

            runtimes = [
                e.runtime
                for e in self._task_completed_events
                if e.timestamp >= cutoff and e.runtime is not None
            ]

            if not runtimes:
                return {
                    "window_seconds": window,
                    "count": 0,
                    "avg_runtime": 0.0,
                    "min_runtime": 0.0,
                    "max_runtime": 0.0,
                    "p50_runtime": 0.0,
                    "p95_runtime": 0.0,
                    "p99_runtime": 0.0,
                }

            sorted_runtimes = sorted(runtimes)
            count = len(sorted_runtimes)

            def percentile(data: list[float], p: float) -> float:
                idx = int(len(data) * p / 100)
                idx = min(idx, len(data) - 1)
                return data[idx]

            return {
                "window_seconds": window,
                "count": count,
                "avg_runtime": round(sum(runtimes) / count, 4),
                "min_runtime": round(sorted_runtimes[0], 4),
                "max_runtime": round(sorted_runtimes[-1], 4),
                "p50_runtime": round(percentile(sorted_runtimes, 50), 4),
                "p95_runtime": round(percentile(sorted_runtimes, 95), 4),
                "p99_runtime": round(percentile(sorted_runtimes, 99), 4),
            }

    def get_timeline(
        self,
        start: Optional[float] = None,
        end: Optional[float] = None,
    ) -> list[dict[str, Any]]:
        with self._lock:
            now = time.time()
            start = start or (now - self.DEFAULT_TIME_WINDOW)
            end = end or now

            events = []
            for e in self._all_events:
                if start <= e.timestamp <= end:
                    events.append({
                        "task_id": e.task_id,
                        "task_name": e.task_name,
                        "queue": e.queue,
                        "timestamp": e.timestamp,
                        "event_type": e.event_type,
                        "worker_id": e.worker_id,
                        "runtime": e.runtime,
                        "error": e.error,
                        "retry_count": e.retry_count,
                    })

            return sorted(events, key=lambda x: x["timestamp"])

    def get_failure_heatmap(self) -> dict[str, Any]:
        with self._lock:
            heatmap: dict[str, dict[int, int]] = defaultdict(lambda: defaultdict(int))

            for e in self._task_failed_events:
                task_name = e.task_name
                hour = int(e.timestamp // 3600) % 24
                heatmap[task_name][hour] += 1

            result = {}
            for task_name, hours in heatmap.items():
                result[task_name] = {str(h): count for h, count in sorted(hours.items())}

            return result

    def get_top_failures(self, n: int = 10) -> list[dict[str, Any]]:
        with self._lock:
            failure_counts: dict[str, dict[str, Any]] = {}

            for e in self._task_failed_events:
                key = e.task_name
                if key not in failure_counts:
                    failure_counts[key] = {
                        "task_name": e.task_name,
                        "count": 0,
                        "last_error": None,
                        "last_occurred": 0.0,
                        "queues": set(),
                    }
                failure_counts[key]["count"] += 1
                failure_counts[key]["last_error"] = e.error
                failure_counts[key]["last_occurred"] = max(
                    failure_counts[key]["last_occurred"], e.timestamp
                )
                failure_counts[key]["queues"].add(e.queue)

            sorted_failures = sorted(
                failure_counts.values(), key=lambda x: x["count"], reverse=True
            )[:n]

            for item in sorted_failures:
                item["queues"] = list(item["queues"])

            return sorted_failures

    def get_task_detail(self, task_id: str) -> Optional[dict[str, Any]]:
        with self._lock:
            history = self._task_history.get(task_id)
            if not history:
                return None

            latest = history[-1]
            started_event = next(
                (e for e in history if e.event_type == "started"), None
            )

            return {
                "task_id": task_id,
                "task_name": latest.task_name,
                "queue": latest.queue,
                "status": latest.event_type,
                "worker_id": latest.worker_id,
                "started_at": started_event.timestamp if started_event else None,
                "runtime": latest.runtime,
                "error": latest.error,
                "traceback": latest.traceback,
                "retry_count": max(e.retry_count for e in history),
                "args": started_event.args if started_event else None,
                "kwargs": started_event.kwargs if started_event else None,
                "history": [
                    {
                        "event_type": e.event_type,
                        "timestamp": e.timestamp,
                        "worker_id": e.worker_id,
                        "error": e.error,
                    }
                    for e in history
                ],
            }

    def get_all_tasks(
        self,
        status: Optional[str] = None,
        queue: Optional[str] = None,
        task_name: Optional[str] = None,
        offset: int = 0,
        limit: int = 50,
    ) -> dict[str, Any]:
        with self._lock:
            tasks = []
            seen: set[str] = set()

            for e in reversed(list(self._all_events)):
                if e.task_id in seen:
                    continue
                seen.add(e.task_id)

                if status and e.event_type != status:
                    continue
                if queue and e.queue != queue:
                    continue
                if task_name and task_name not in e.task_name:
                    continue

                tasks.append({
                    "task_id": e.task_id,
                    "task_name": e.task_name,
                    "queue": e.queue,
                    "status": e.event_type,
                    "timestamp": e.timestamp,
                    "worker_id": e.worker_id,
                    "runtime": e.runtime,
                    "error": e.error,
                })

            total = len(tasks)
            paginated = tasks[offset : offset + limit]

            return {
                "total": total,
                "offset": offset,
                "limit": limit,
                "tasks": paginated,
            }

    def reset(self) -> None:
        with self._lock:
            self._task_started_events.clear()
            self._task_completed_events.clear()
            self._task_failed_events.clear()
            self._task_retried_events.clear()
            self._all_events.clear()
            self._workers.clear()
            self._active_tasks.clear()
            self._task_history.clear()
            self._queue_stats.clear()
            self._total_started = 0
            self._total_completed = 0
            self._total_failed = 0
            self._total_retried = 0
