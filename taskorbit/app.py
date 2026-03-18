import uuid
import time
from typing import Any, Callable, Optional, Tuple, Type

from taskorbit.config import Config
from taskorbit.exceptions import (
    BrokerConnectionError,
    ConfigError,
    TaskOrbitError,
)
from taskorbit.result import (
    AsyncResult,
    InMemoryResultBackend,
    RedisResultBackend,
    ResultBackend,
    TaskState,
)
from taskorbit.serialization import SerializerRegistry, registry as global_registry
from taskorbit.task import (
    Signature,
    Task,
    TaskBase,
    TaskRequest,
    _task_registry,
    task as task_decorator,
)


class TaskOrbit:

    def __init__(
        self,
        name: str = "taskorbit",
        config: Optional[Config] = None,
        broker_url: Optional[str] = None,
        result_backend_url: Optional[str] = None,
    ):
        self.name = name
        self._config = config or Config()
        if broker_url:
            self._config.broker_url = broker_url
        if result_backend_url:
            self._config.result_backend_url = result_backend_url
        self._task_registry: dict[str, Any] = {}
        self._broker = None
        self._result_backend: Optional[ResultBackend] = None
        self._serializer_registry: SerializerRegistry = global_registry
        self._finalized = False

    @property
    def config(self) -> Config:
        return self._config

    @config.setter
    def config(self, value: Config) -> None:
        self._config = value

    @property
    def broker(self) -> Any:
        if self._broker is None:
            self._broker = self._create_broker()
        return self._broker

    @property
    def result_backend(self) -> ResultBackend:
        if self._result_backend is None:
            self._result_backend = self._create_result_backend()
        return self._result_backend

    @property
    def tasks(self) -> dict[str, Any]:
        merged = dict(_task_registry)
        merged.update(self._task_registry)
        return merged

    def _create_broker(self) -> Any:
        url = self._config.broker_url
        if url.startswith("redis://") or url.startswith("rediss://"):
            return self._create_redis_broker(url)
        if url.startswith("memory://") or url == "memory":
            return self._create_memory_broker()
        raise BrokerConnectionError(
            broker_url=url,
            message=f"Unsupported broker URL scheme: {url}",
        )

    def _create_redis_broker(self, url: str) -> Any:
        try:
            import redis
            return redis.Redis.from_url(url)
        except ImportError:
            raise BrokerConnectionError(
                broker_url=url,
                message="redis package is required for Redis broker",
            )
        except Exception as exc:
            raise BrokerConnectionError(
                broker_url=url,
                original_exception=exc,
            )

    def _create_memory_broker(self) -> dict:
        return {"queues": {}}

    def _create_result_backend(self) -> ResultBackend:
        url = self._config.result_backend_url
        ttl = self._config.result_ttl
        if url.startswith("redis://") or url.startswith("rediss://"):
            return RedisResultBackend(url=url, result_ttl=ttl)
        return InMemoryResultBackend(result_ttl=ttl)

    def task(
        self,
        _func: Optional[Callable] = None,
        *,
        name: Optional[str] = None,
        bind: bool = False,
        max_retries: int = 3,
        default_retry_delay: float = 60.0,
        rate_limit: Optional[str] = None,
        time_limit: Optional[int] = None,
        soft_time_limit: Optional[int] = None,
        priority: int = 0,
        queue: str = "default",
        serializer: Optional[str] = None,
        acks_late: bool = False,
        reject_on_worker_lost: bool = False,
        autoretry_for: Tuple[Type[Exception], ...] = (),
        autoretry_backoff: bool = False,
        autoretry_backoff_max: int = 600,
        autoretry_jitter: bool = True,
        **kwargs,
    ) -> Any:
        def decorator(func: Callable) -> Any:
            task_instance = task_decorator(
                func,
                name=name,
                bind=bind,
                max_retries=max_retries,
                default_retry_delay=default_retry_delay,
                rate_limit=rate_limit,
                time_limit=time_limit,
                soft_time_limit=soft_time_limit,
                priority=priority,
                queue=queue,
                serializer=serializer,
                acks_late=acks_late,
                reject_on_worker_lost=reject_on_worker_lost,
                autoretry_for=autoretry_for,
                autoretry_backoff=autoretry_backoff,
                autoretry_backoff_max=autoretry_backoff_max,
                autoretry_jitter=autoretry_jitter,
                app=self,
            )
            self.register_task(task_instance)
            return task_instance

        if _func is not None:
            return decorator(_func)
        return decorator

    def register_task(self, task_instance: Any) -> None:
        task_name = task_instance.name
        task_instance._app = self
        self._task_registry[task_name] = task_instance

    def unregister_task(self, name: str) -> None:
        self._task_registry.pop(name, None)

    def get_task(self, name: str) -> Any:
        task_instance = self._task_registry.get(name)
        if task_instance is None:
            task_instance = _task_registry.get(name)
        if task_instance is None:
            raise KeyError(f"Task {name!r} not registered")
        return task_instance

    def send_task(
        self,
        name: str,
        args: tuple = (),
        kwargs: Optional[dict] = None,
        task_id: Optional[str] = None,
        queue: Optional[str] = None,
        priority: int = 0,
        eta: Optional[float] = None,
        expires: Optional[float] = None,
        countdown: Optional[float] = None,
        link: Optional[list] = None,
        link_error: Optional[list] = None,
        **options,
    ) -> AsyncResult:
        tid = task_id or str(uuid.uuid4())
        effective_queue = queue or self._config.default_queue
        effective_eta = eta
        if countdown is not None and eta is None:
            effective_eta = time.time() + countdown

        message = {
            "task_id": tid,
            "task_name": name,
            "args": list(args),
            "kwargs": kwargs or {},
            "queue": effective_queue,
            "priority": priority,
            "eta": effective_eta,
            "expires": expires,
            "link": [s.as_dict() if isinstance(s, Signature) else s for s in (link or [])],
            "link_error": [s.as_dict() if isinstance(s, Signature) else s for s in (link_error or [])],
        }

        serializer_name = self._config.task_serializer
        serializer = self._serializer_registry.get(serializer_name)
        payload = serializer.encode(message)

        self._publish_message(effective_queue, payload)

        self.result_backend.set_result(
            tid,
            TaskState.PENDING,
            meta={"task_name": name, "args": args, "kwargs": kwargs or {}},
        )

        return AsyncResult(task_id=tid, backend=self.result_backend, task_name=name)

    def _publish_message(self, queue: str, payload: bytes) -> None:
        broker = self.broker
        if isinstance(broker, dict):
            broker.setdefault("queues", {})
            broker["queues"].setdefault(queue, [])
            broker["queues"][queue].append(payload)
        else:
            try:
                broker.lpush(f"taskorbit:queue:{queue}", payload)
            except Exception as exc:
                raise BrokerConnectionError(
                    broker_url=self._config.broker_url,
                    original_exception=exc,
                    message=f"Failed to publish message to queue {queue!r}",
                )

    def get_result(self, task_id: str) -> AsyncResult:
        return AsyncResult(task_id=task_id, backend=self.result_backend)

    def AsyncResult(self, task_id: str) -> AsyncResult:
        return AsyncResult(task_id=task_id, backend=self.result_backend)

    def start_worker(
        self,
        queues: Optional[list[str]] = None,
        concurrency: Optional[int] = None,
        **options,
    ) -> None:
        effective_queues = queues or [self._config.default_queue]
        effective_concurrency = concurrency or self._config.worker_concurrency

        worker = Worker(
            app=self,
            queues=effective_queues,
            concurrency=effective_concurrency,
            **options,
        )
        worker.start()

    def connection(self) -> Any:
        return self.broker

    def finalize(self) -> None:
        self._finalized = True

    def close(self) -> None:
        if self._broker is not None:
            if hasattr(self._broker, "close"):
                self._broker.close()
            self._broker = None
        self._result_backend = None

    def __repr__(self) -> str:
        return f"TaskOrbit(name={self.name!r}, tasks={len(self._task_registry)})"

    def __enter__(self) -> "TaskOrbit":
        return self

    def __exit__(self, *args) -> None:
        self.close()


class Worker:

    def __init__(
        self,
        app: TaskOrbit,
        queues: list[str],
        concurrency: int = 4,
        prefetch_multiplier: int = 4,
        max_tasks_per_child: Optional[int] = None,
        **options,
    ):
        self.app = app
        self.queues = queues
        self.concurrency = concurrency
        self.prefetch_multiplier = prefetch_multiplier
        self.max_tasks_per_child = max_tasks_per_child
        self._running = False
        self._tasks_processed = 0
        self._worker_id = str(uuid.uuid4())

    @property
    def worker_id(self) -> str:
        return self._worker_id

    @property
    def is_running(self) -> bool:
        return self._running

    def start(self) -> None:
        self._running = True
        try:
            self._run_loop()
        finally:
            self._running = False

    def stop(self) -> None:
        self._running = False

    def _run_loop(self) -> None:
        import concurrent.futures

        with concurrent.futures.ThreadPoolExecutor(max_workers=self.concurrency) as executor:
            while self._running:
                for queue_name in self.queues:
                    message = self._consume_message(queue_name)
                    if message is not None:
                        executor.submit(self._process_message, message)

                if self.max_tasks_per_child and self._tasks_processed >= self.max_tasks_per_child:
                    self._running = False
                    break

    def _consume_message(self, queue: str) -> Optional[bytes]:
        broker = self.app.broker
        if isinstance(broker, dict):
            messages = broker.get("queues", {}).get(queue, [])
            if messages:
                return messages.pop(0)
            return None
        try:
            result = broker.rpop(f"taskorbit:queue:{queue}")
            return result
        except Exception:
            return None

    def _process_message(self, payload: bytes) -> None:
        serializer_name = self.app.config.task_serializer
        serializer = self.app._serializer_registry.get(serializer_name)
        message = serializer.decode(payload)

        task_id = message["task_id"]
        task_name = message["task_name"]
        args = tuple(message.get("args", ()))
        kwargs = message.get("kwargs", {})

        self.app.result_backend.set_result(
            task_id,
            TaskState.STARTED,
            meta={"worker": self._worker_id},
        )

        try:
            task_instance = self.app.get_task(task_name)
            task_instance.request = TaskRequest(
                task_id=task_id,
                task_name=task_name,
                args=args,
                kwargs=kwargs,
                hostname=self._worker_id,
                time_start=time.monotonic(),
            )

            if task_instance.bind:
                result = task_instance.run(task_instance, *args, **kwargs)
            else:
                result = task_instance.run(*args, **kwargs)

            self.app.result_backend.set_result(
                task_id,
                TaskState.SUCCESS,
                result=result,
                meta={"worker": self._worker_id},
            )
        except Exception as exc:
            import traceback as tb
            self.app.result_backend.set_result(
                task_id,
                TaskState.FAILURE,
                result=str(exc),
                traceback=tb.format_exc(),
                meta={"worker": self._worker_id},
            )

        self._tasks_processed += 1

    def __repr__(self) -> str:
        return f"Worker(id={self._worker_id!r}, queues={self.queues!r})"
