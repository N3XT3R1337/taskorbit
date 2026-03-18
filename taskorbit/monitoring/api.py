from __future__ import annotations

import asyncio
import json
import time
from typing import Any, Optional

from fastapi import FastAPI, WebSocket, WebSocketDisconnect, Query, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field

from taskorbit.monitoring.collector import MetricsCollector


class StatsResponse(BaseModel):
    total_tasks: int = 0
    active_tasks: int = 0
    completed_tasks: int = 0
    failed_tasks: int = 0
    avg_runtime: float = 0.0
    tasks_per_second: float = 0.0
    total_workers: int = 0
    online_workers: int = 0
    total_queues: int = 0


class WorkerResponse(BaseModel):
    worker_id: str
    status: str
    last_heartbeat: float
    started_at: float
    tasks_completed: int = 0
    tasks_failed: int = 0
    current_task: Optional[str] = None
    queues: list[str] = Field(default_factory=list)
    concurrency: int = 1
    hostname: Optional[str] = None
    pid: Optional[int] = None
    cpu_usage: float = 0.0
    memory_usage: float = 0.0


class WorkerListResponse(BaseModel):
    total: int
    online: int
    offline: int
    workers: list[WorkerResponse]


class TaskResponse(BaseModel):
    task_id: str
    task_name: str
    queue: str
    status: str
    timestamp: float
    worker_id: Optional[str] = None
    runtime: Optional[float] = None
    error: Optional[str] = None


class TaskDetailResponse(BaseModel):
    task_id: str
    task_name: str
    queue: str
    status: str
    worker_id: Optional[str] = None
    started_at: Optional[float] = None
    runtime: Optional[float] = None
    error: Optional[str] = None
    traceback: Optional[str] = None
    retry_count: int = 0
    args: Optional[list] = None
    kwargs: Optional[dict] = None
    history: list[dict[str, Any]] = Field(default_factory=list)


class TaskListResponse(BaseModel):
    total: int
    offset: int
    limit: int
    tasks: list[TaskResponse]


class QueueInfoResponse(BaseModel):
    name: str
    started: int = 0
    completed: int = 0
    failed: int = 0
    retried: int = 0
    depth: int = 0
    consumers: int = 0


class QueueListResponse(BaseModel):
    queues: list[QueueInfoResponse]


class TimelineEventResponse(BaseModel):
    task_id: str
    task_name: str
    queue: str
    timestamp: float
    event_type: str
    worker_id: Optional[str] = None
    runtime: Optional[float] = None
    error: Optional[str] = None
    retry_count: int = 0


class TimelineResponse(BaseModel):
    events: list[TimelineEventResponse]


class FailureHeatmapResponse(BaseModel):
    heatmap: dict[str, dict[str, int]]


class ThroughputResponse(BaseModel):
    window_seconds: float
    started: int
    completed: int
    failed: int
    tasks_per_second: float
    buckets: dict[str, int]


class TopFailureResponse(BaseModel):
    task_name: str
    count: int
    last_error: Optional[str] = None
    last_occurred: float = 0.0
    queues: list[str] = Field(default_factory=list)


class TopFailuresListResponse(BaseModel):
    failures: list[TopFailureResponse]


class RetryResponse(BaseModel):
    status: str
    task_id: str
    message: str


class RevokeResponse(BaseModel):
    status: str
    task_id: str
    message: str


class PurgeResponse(BaseModel):
    status: str
    queue: str
    message: str


class ScaleRequest(BaseModel):
    concurrency: int = Field(ge=1, le=100)


class ScaleResponse(BaseModel):
    status: str
    worker_id: str
    concurrency: int
    message: str


class ConnectionManager:
    def __init__(self) -> None:
        self._connections: list[WebSocket] = []
        self._lock = asyncio.Lock()

    async def connect(self, websocket: WebSocket) -> None:
        await websocket.accept()
        async with self._lock:
            self._connections.append(websocket)

    async def disconnect(self, websocket: WebSocket) -> None:
        async with self._lock:
            if websocket in self._connections:
                self._connections.remove(websocket)

    async def broadcast(self, message: dict[str, Any]) -> None:
        async with self._lock:
            stale: list[WebSocket] = []
            for ws in self._connections:
                try:
                    await ws.send_json(message)
                except Exception:
                    stale.append(ws)
            for ws in stale:
                self._connections.remove(ws)


def create_monitoring_app(app: Any) -> FastAPI:
    monitoring = FastAPI(title="TaskOrbit Monitoring API", version="1.0.0")

    monitoring.add_middleware(
        CORSMiddleware,
        allow_origins=["*"],
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    collector = MetricsCollector()
    ws_manager = ConnectionManager()

    monitoring.state.collector = collector
    monitoring.state.ws_manager = ws_manager
    monitoring.state.taskorbit_app = app

    @monitoring.get("/api/stats", response_model=StatsResponse)
    async def get_stats() -> StatsResponse:
        task_stats = collector.get_task_stats()
        worker_stats = collector.get_worker_stats()
        queue_stats = collector.get_queue_stats()
        throughput = collector.get_throughput(60)
        avg_runtime_data = collector.get_avg_runtime(3600)

        return StatsResponse(
            total_tasks=task_stats["total_started"],
            active_tasks=task_stats["active"],
            completed_tasks=task_stats["total_completed"],
            failed_tasks=task_stats["total_failed"],
            avg_runtime=avg_runtime_data["avg_runtime"],
            tasks_per_second=throughput["tasks_per_second"],
            total_workers=worker_stats["total"],
            online_workers=worker_stats["online"],
            total_queues=len(queue_stats),
        )

    @monitoring.get("/api/workers", response_model=WorkerListResponse)
    async def get_workers() -> WorkerListResponse:
        stats = collector.get_worker_stats()
        workers = [
            WorkerResponse(**w) for w in stats["workers"].values()
        ]
        return WorkerListResponse(
            total=stats["total"],
            online=stats["online"],
            offline=stats["offline"],
            workers=workers,
        )

    @monitoring.get("/api/workers/{worker_id}", response_model=WorkerResponse)
    async def get_worker(worker_id: str) -> WorkerResponse:
        stats = collector.get_worker_stats()
        worker_data = stats["workers"].get(worker_id)
        if not worker_data:
            raise HTTPException(status_code=404, detail="Worker not found")
        return WorkerResponse(**worker_data)

    @monitoring.get("/api/tasks", response_model=TaskListResponse)
    async def get_tasks(
        status: Optional[str] = Query(None),
        queue: Optional[str] = Query(None),
        name: Optional[str] = Query(None),
        offset: int = Query(0, ge=0),
        limit: int = Query(50, ge=1, le=500),
    ) -> TaskListResponse:
        result = collector.get_all_tasks(
            status=status,
            queue=queue,
            task_name=name,
            offset=offset,
            limit=limit,
        )
        tasks = [TaskResponse(**t) for t in result["tasks"]]
        return TaskListResponse(
            total=result["total"],
            offset=result["offset"],
            limit=result["limit"],
            tasks=tasks,
        )

    @monitoring.get("/api/tasks/{task_id}", response_model=TaskDetailResponse)
    async def get_task(task_id: str) -> TaskDetailResponse:
        detail = collector.get_task_detail(task_id)
        if not detail:
            raise HTTPException(status_code=404, detail="Task not found")
        return TaskDetailResponse(**detail)

    @monitoring.get("/api/queues", response_model=QueueListResponse)
    async def get_queues() -> QueueListResponse:
        queue_stats = collector.get_queue_stats()
        worker_stats = collector.get_worker_stats()

        queue_consumers: dict[str, int] = {}
        for w in worker_stats["workers"].values():
            if w["status"] == "online":
                for q in w.get("queues", []):
                    queue_consumers[q] = queue_consumers.get(q, 0) + 1

        queues = []
        for name, stats in queue_stats.items():
            depth = stats["started"] - stats["completed"] - stats["failed"]
            queues.append(
                QueueInfoResponse(
                    name=name,
                    started=stats["started"],
                    completed=stats["completed"],
                    failed=stats["failed"],
                    retried=stats["retried"],
                    depth=max(0, depth),
                    consumers=queue_consumers.get(name, 0),
                )
            )
        return QueueListResponse(queues=queues)

    @monitoring.get("/api/timeline", response_model=TimelineResponse)
    async def get_timeline(
        start: Optional[float] = Query(None),
        end: Optional[float] = Query(None),
    ) -> TimelineResponse:
        events = collector.get_timeline(start=start, end=end)
        return TimelineResponse(
            events=[TimelineEventResponse(**e) for e in events]
        )

    @monitoring.get("/api/analytics/failures", response_model=FailureHeatmapResponse)
    async def get_failure_heatmap() -> FailureHeatmapResponse:
        heatmap = collector.get_failure_heatmap()
        return FailureHeatmapResponse(heatmap=heatmap)

    @monitoring.get("/api/analytics/throughput", response_model=ThroughputResponse)
    async def get_throughput(
        window: float = Query(3600, gt=0),
    ) -> ThroughputResponse:
        data = collector.get_throughput(window=window)
        return ThroughputResponse(
            window_seconds=data["window_seconds"],
            started=data["started"],
            completed=data["completed"],
            failed=data["failed"],
            tasks_per_second=data["tasks_per_second"],
            buckets={str(k): v for k, v in data["buckets"].items()},
        )

    @monitoring.get("/api/analytics/top-failures", response_model=TopFailuresListResponse)
    async def get_top_failures(
        n: int = Query(10, ge=1, le=100),
    ) -> TopFailuresListResponse:
        failures = collector.get_top_failures(n=n)
        return TopFailuresListResponse(
            failures=[TopFailureResponse(**f) for f in failures]
        )

    @monitoring.post("/api/tasks/{task_id}/retry", response_model=RetryResponse)
    async def retry_task(task_id: str) -> RetryResponse:
        detail = collector.get_task_detail(task_id)
        if not detail:
            raise HTTPException(status_code=404, detail="Task not found")

        taskorbit_app = monitoring.state.taskorbit_app
        try:
            if hasattr(taskorbit_app, "retry_task"):
                await taskorbit_app.retry_task(task_id)
        except Exception as exc:
            raise HTTPException(status_code=500, detail=str(exc))

        await ws_manager.broadcast({
            "type": "task_retry",
            "task_id": task_id,
            "timestamp": time.time(),
        })

        return RetryResponse(
            status="ok",
            task_id=task_id,
            message=f"Task {task_id} queued for retry",
        )

    @monitoring.post("/api/tasks/{task_id}/revoke", response_model=RevokeResponse)
    async def revoke_task(task_id: str) -> RevokeResponse:
        detail = collector.get_task_detail(task_id)
        if not detail:
            raise HTTPException(status_code=404, detail="Task not found")

        taskorbit_app = monitoring.state.taskorbit_app
        try:
            if hasattr(taskorbit_app, "revoke_task"):
                await taskorbit_app.revoke_task(task_id)
        except Exception as exc:
            raise HTTPException(status_code=500, detail=str(exc))

        await ws_manager.broadcast({
            "type": "task_revoked",
            "task_id": task_id,
            "timestamp": time.time(),
        })

        return RevokeResponse(
            status="ok",
            task_id=task_id,
            message=f"Task {task_id} revoked",
        )

    @monitoring.post("/api/queues/{queue}/purge", response_model=PurgeResponse)
    async def purge_queue(queue: str) -> PurgeResponse:
        taskorbit_app = monitoring.state.taskorbit_app
        try:
            if hasattr(taskorbit_app, "purge_queue"):
                await taskorbit_app.purge_queue(queue)
        except Exception as exc:
            raise HTTPException(status_code=500, detail=str(exc))

        await ws_manager.broadcast({
            "type": "queue_purged",
            "queue": queue,
            "timestamp": time.time(),
        })

        return PurgeResponse(
            status="ok",
            queue=queue,
            message=f"Queue {queue} purged",
        )

    @monitoring.post("/api/workers/{worker_id}/scale", response_model=ScaleResponse)
    async def scale_worker(worker_id: str, request: ScaleRequest) -> ScaleResponse:
        stats = collector.get_worker_stats()
        if worker_id not in stats["workers"]:
            raise HTTPException(status_code=404, detail="Worker not found")

        taskorbit_app = monitoring.state.taskorbit_app
        try:
            if hasattr(taskorbit_app, "scale_worker"):
                await taskorbit_app.scale_worker(worker_id, request.concurrency)
        except Exception as exc:
            raise HTTPException(status_code=500, detail=str(exc))

        await ws_manager.broadcast({
            "type": "worker_scaled",
            "worker_id": worker_id,
            "concurrency": request.concurrency,
            "timestamp": time.time(),
        })

        return ScaleResponse(
            status="ok",
            worker_id=worker_id,
            concurrency=request.concurrency,
            message=f"Worker {worker_id} scaled to {request.concurrency}",
        )

    @monitoring.websocket("/api/ws/events")
    async def websocket_events(websocket: WebSocket) -> None:
        await ws_manager.connect(websocket)
        try:
            while True:
                data = await websocket.receive_text()
                try:
                    message = json.loads(data)
                    if message.get("type") == "ping":
                        await websocket.send_json({
                            "type": "pong",
                            "timestamp": time.time(),
                        })
                except json.JSONDecodeError:
                    pass
        except WebSocketDisconnect:
            await ws_manager.disconnect(websocket)
        except Exception:
            await ws_manager.disconnect(websocket)

    return monitoring
