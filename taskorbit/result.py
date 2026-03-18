import threading
import time
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Callable, Optional, Type

from taskorbit.exceptions import (
    InvalidTaskState,
    ResultExpired,
    ResultNotReady,
    TaskOrbitError,
)


class TaskState(str, Enum):
    PENDING = "PENDING"
    RECEIVED = "RECEIVED"
    STARTED = "STARTED"
    SUCCESS = "SUCCESS"
    FAILURE = "FAILURE"
    REVOKED = "REVOKED"
    REJECTED = "REJECTED"
    RETRY = "RETRY"

    @property
    def is_ready(self) -> bool:
        return self in (self.SUCCESS, self.FAILURE, self.REVOKED, self.REJECTED)

    @property
    def is_successful(self) -> bool:
        return self == self.SUCCESS

    @property
    def is_failed(self) -> bool:
        return self == self.FAILURE

    @property
    def is_terminal(self) -> bool:
        return self in (self.SUCCESS, self.FAILURE, self.REVOKED, self.REJECTED)


@dataclass
class ResultMeta:
    task_id: str
    status: TaskState = TaskState.PENDING
    result: Any = None
    traceback: Optional[str] = None
    task_name: Optional[str] = None
    args: Optional[tuple] = None
    kwargs: Optional[dict] = None
    worker: Optional[str] = None
    started_at: Optional[float] = None
    completed_at: Optional[float] = None
    retries: int = 0
    created_at: float = field(default_factory=time.time)
    children: list[str] = field(default_factory=list)


class ResultBackend(ABC):

    @abstractmethod
    def set_result(
        self,
        task_id: str,
        status: TaskState,
        result: Any = None,
        traceback: Optional[str] = None,
        meta: Optional[dict] = None,
    ) -> None:
        ...

    @abstractmethod
    def get_result(self, task_id: str) -> Optional[ResultMeta]:
        ...

    @abstractmethod
    def get_status(self, task_id: str) -> TaskState:
        ...

    @abstractmethod
    def forget(self, task_id: str) -> None:
        ...

    @abstractmethod
    def cleanup(self) -> int:
        ...


class InMemoryResultBackend(ResultBackend):

    def __init__(self, result_ttl: int = 86400):
        self._results: dict[str, ResultMeta] = {}
        self._ttl = result_ttl
        self._lock = threading.Lock()

    def set_result(
        self,
        task_id: str,
        status: TaskState,
        result: Any = None,
        traceback: Optional[str] = None,
        meta: Optional[dict] = None,
    ) -> None:
        with self._lock:
            existing = self._results.get(task_id)
            if existing is None:
                rm = ResultMeta(task_id=task_id)
            else:
                rm = existing
            rm.status = status
            rm.result = result
            rm.traceback = traceback
            if status == TaskState.STARTED:
                rm.started_at = time.time()
            if status.is_terminal:
                rm.completed_at = time.time()
            if meta:
                if "task_name" in meta:
                    rm.task_name = meta["task_name"]
                if "args" in meta:
                    rm.args = meta["args"]
                if "kwargs" in meta:
                    rm.kwargs = meta["kwargs"]
                if "worker" in meta:
                    rm.worker = meta["worker"]
                if "retries" in meta:
                    rm.retries = meta["retries"]
                if "children" in meta:
                    rm.children = meta["children"]
            self._results[task_id] = rm

    def get_result(self, task_id: str) -> Optional[ResultMeta]:
        with self._lock:
            rm = self._results.get(task_id)
            if rm is None:
                return None
            if self._is_expired(rm):
                del self._results[task_id]
                return None
            return rm

    def get_status(self, task_id: str) -> TaskState:
        rm = self.get_result(task_id)
        if rm is None:
            return TaskState.PENDING
        return rm.status

    def forget(self, task_id: str) -> None:
        with self._lock:
            self._results.pop(task_id, None)

    def cleanup(self) -> int:
        with self._lock:
            expired = []
            for task_id, rm in self._results.items():
                if self._is_expired(rm):
                    expired.append(task_id)
            for task_id in expired:
                del self._results[task_id]
            return len(expired)

    def _is_expired(self, rm: ResultMeta) -> bool:
        if self._ttl <= 0:
            return False
        age = time.time() - rm.created_at
        return age > self._ttl

    @property
    def size(self) -> int:
        with self._lock:
            return len(self._results)


class RedisResultBackend(ResultBackend):

    def __init__(self, url: str = "redis://localhost:6379/1", result_ttl: int = 86400):
        self._url = url
        self._ttl = result_ttl
        self._client = None
        self._key_prefix = "taskorbit:result:"

    def _get_client(self):
        if self._client is None:
            try:
                import redis
                self._client = redis.Redis.from_url(self._url)
            except ImportError:
                raise RuntimeError("redis package is required for RedisResultBackend")
        return self._client

    def _key(self, task_id: str) -> str:
        return f"{self._key_prefix}{task_id}"

    def set_result(
        self,
        task_id: str,
        status: TaskState,
        result: Any = None,
        traceback: Optional[str] = None,
        meta: Optional[dict] = None,
    ) -> None:
        import json
        client = self._get_client()
        data = {
            "task_id": task_id,
            "status": status.value,
            "traceback": traceback,
            "created_at": time.time(),
        }
        try:
            data["result"] = json.dumps(result)
        except (TypeError, ValueError):
            data["result"] = str(result)
        if meta:
            data["meta"] = json.dumps(meta)
        if status == TaskState.STARTED:
            data["started_at"] = time.time()
        if status.is_terminal:
            data["completed_at"] = time.time()
        key = self._key(task_id)
        client.hset(key, mapping=data)
        if self._ttl > 0:
            client.expire(key, self._ttl)

    def get_result(self, task_id: str) -> Optional[ResultMeta]:
        import json
        client = self._get_client()
        data = client.hgetall(self._key(task_id))
        if not data:
            return None
        decoded = {k.decode(): v.decode() for k, v in data.items()}
        rm = ResultMeta(task_id=task_id)
        rm.status = TaskState(decoded.get("status", "PENDING"))
        rm.traceback = decoded.get("traceback")
        try:
            rm.result = json.loads(decoded.get("result", "null"))
        except (json.JSONDecodeError, ValueError):
            rm.result = decoded.get("result")
        if "created_at" in decoded:
            rm.created_at = float(decoded["created_at"])
        if "started_at" in decoded:
            rm.started_at = float(decoded["started_at"])
        if "completed_at" in decoded:
            rm.completed_at = float(decoded["completed_at"])
        if "meta" in decoded:
            try:
                meta = json.loads(decoded["meta"])
                rm.task_name = meta.get("task_name")
                rm.worker = meta.get("worker")
                rm.retries = meta.get("retries", 0)
            except (json.JSONDecodeError, ValueError):
                pass
        return rm

    def get_status(self, task_id: str) -> TaskState:
        client = self._get_client()
        status = client.hget(self._key(task_id), "status")
        if status is None:
            return TaskState.PENDING
        return TaskState(status.decode())

    def forget(self, task_id: str) -> None:
        client = self._get_client()
        client.delete(self._key(task_id))

    def cleanup(self) -> int:
        return 0


class AsyncResult:

    def __init__(
        self,
        task_id: str,
        backend: Optional[ResultBackend] = None,
        task_name: Optional[str] = None,
    ):
        self.task_id = task_id
        self._backend = backend
        self.task_name = task_name
        self._cache: Optional[ResultMeta] = None

    def _get_meta(self) -> Optional[ResultMeta]:
        if self._cache is not None and self._cache.status.is_terminal:
            return self._cache
        if self._backend is None:
            return None
        meta = self._backend.get_result(self.task_id)
        if meta is not None and meta.status.is_terminal:
            self._cache = meta
        return meta

    @property
    def status(self) -> str:
        meta = self._get_meta()
        if meta is None:
            return TaskState.PENDING.value
        return meta.status.value

    @property
    def state(self) -> str:
        return self.status

    @property
    def result(self) -> Any:
        meta = self._get_meta()
        if meta is None:
            return None
        if meta.status == TaskState.FAILURE:
            return meta.result
        if meta.status == TaskState.SUCCESS:
            return meta.result
        return None

    @property
    def traceback(self) -> Optional[str]:
        meta = self._get_meta()
        if meta is None:
            return None
        return meta.traceback

    @property
    def info(self) -> Any:
        return self.result

    def ready(self) -> bool:
        meta = self._get_meta()
        if meta is None:
            return False
        return meta.status.is_ready

    def successful(self) -> bool:
        meta = self._get_meta()
        if meta is None:
            return False
        return meta.status.is_successful

    def failed(self) -> bool:
        meta = self._get_meta()
        if meta is None:
            return False
        return meta.status.is_failed

    def get(self, timeout: Optional[float] = None, propagate: bool = True) -> Any:
        deadline = None
        if timeout is not None:
            deadline = time.monotonic() + timeout
        while True:
            meta = self._get_meta()
            if meta is not None and meta.status.is_terminal:
                if meta.status == TaskState.FAILURE and propagate:
                    if isinstance(meta.result, Exception):
                        raise meta.result
                    raise TaskOrbitError(str(meta.result))
                if meta.status == TaskState.REVOKED:
                    raise TaskOrbitError(f"Task {self.task_id} was revoked")
                return meta.result
            if deadline is not None and time.monotonic() >= deadline:
                raise ResultNotReady(self.task_id, self.status)
            time.sleep(0.1)

    def wait(self, timeout: Optional[float] = None, propagate: bool = True) -> Any:
        return self.get(timeout=timeout, propagate=propagate)

    def forget(self) -> None:
        if self._backend:
            self._backend.forget(self.task_id)
        self._cache = None

    def revoke(self) -> None:
        if self._backend:
            self._backend.set_result(self.task_id, TaskState.REVOKED)

    def __repr__(self) -> str:
        return f"AsyncResult(task_id={self.task_id!r}, status={self.status!r})"

    def __eq__(self, other: object) -> bool:
        if isinstance(other, AsyncResult):
            return self.task_id == other.task_id
        return NotImplemented

    def __hash__(self) -> int:
        return hash(self.task_id)


class ResultSet:

    def __init__(self, results: list[AsyncResult]):
        self._results = list(results)

    def ready(self) -> bool:
        return all(r.ready() for r in self._results)

    def successful(self) -> bool:
        return all(r.successful() for r in self._results)

    def failed(self) -> bool:
        return any(r.failed() for r in self._results)

    def completed_count(self) -> int:
        return sum(1 for r in self._results if r.ready())

    def waiting(self) -> list[AsyncResult]:
        return [r for r in self._results if not r.ready()]

    def get(self, timeout: Optional[float] = None, propagate: bool = True) -> list[Any]:
        deadline = None
        if timeout is not None:
            deadline = time.monotonic() + timeout
        results = []
        for r in self._results:
            remaining = None
            if deadline is not None:
                remaining = max(0, deadline - time.monotonic())
            results.append(r.get(timeout=remaining, propagate=propagate))
        return results

    def join(self, timeout: Optional[float] = None, propagate: bool = True) -> list[Any]:
        return self.get(timeout=timeout, propagate=propagate)

    def forget(self) -> None:
        for r in self._results:
            r.forget()

    def add(self, result: AsyncResult) -> None:
        self._results.append(result)

    def remove(self, result: AsyncResult) -> None:
        self._results.remove(result)

    def __len__(self) -> int:
        return len(self._results)

    def __iter__(self):
        return iter(self._results)

    def __getitem__(self, index: int) -> AsyncResult:
        return self._results[index]

    def __repr__(self) -> str:
        return f"ResultSet(count={len(self._results)})"
