import functools
import time
import uuid
from dataclasses import dataclass, field
from typing import Any, Callable, Dict, Optional, Tuple, Type, Union

from taskorbit.exceptions import (
    MaxRetriesExceeded,
    TaskRetryError,
    TaskTimeout,
)
from taskorbit.retry import (
    BackoffStrategy,
    ExponentialBackoff,
    JitterMode,
    RetryPolicy,
    RetryState,
    compute_backoff,
    apply_jitter,
)


@dataclass
class TaskRequest:
    task_id: str = ""
    task_name: str = ""
    args: tuple = ()
    kwargs: dict = field(default_factory=dict)
    retries: int = 0
    max_retries: int = 3
    eta: Optional[float] = None
    expires: Optional[float] = None
    priority: int = 0
    queue: str = "default"
    delivery_info: dict = field(default_factory=dict)
    hostname: str = ""
    worker_pid: int = 0
    time_start: Optional[float] = None
    acknowledged: bool = False
    called_directly: bool = False
    callbacks: list = field(default_factory=list)
    errbacks: list = field(default_factory=list)
    chain: list = field(default_factory=list)
    chord: Optional[Any] = None
    group: Optional[str] = None
    root_id: Optional[str] = None
    parent_id: Optional[str] = None
    origin: Optional[str] = None

    @property
    def is_eager(self) -> bool:
        return self.called_directly

    @property
    def elapsed(self) -> Optional[float]:
        if self.time_start is None:
            return None
        return time.monotonic() - self.time_start

    def as_dict(self) -> dict:
        return {
            "task_id": self.task_id,
            "task_name": self.task_name,
            "args": list(self.args),
            "kwargs": dict(self.kwargs),
            "retries": self.retries,
            "max_retries": self.max_retries,
            "eta": self.eta,
            "expires": self.expires,
            "priority": self.priority,
            "queue": self.queue,
            "root_id": self.root_id,
            "parent_id": self.parent_id,
            "group": self.group,
        }


class Signature:

    def __init__(
        self,
        task_name: str,
        args: tuple = (),
        kwargs: Optional[dict] = None,
        options: Optional[dict] = None,
        immutable: bool = False,
        subtask_type: Optional[str] = None,
        app: Optional[Any] = None,
        task_id: Optional[str] = None,
    ):
        self.task_name = task_name
        self.args = tuple(args) if args else ()
        self.kwargs = kwargs or {}
        self.options = options or {}
        self.immutable = immutable
        self.subtask_type = subtask_type
        self.app = app
        self.task_id = task_id or str(uuid.uuid4())

    def apply_async(
        self,
        args: Optional[tuple] = None,
        kwargs: Optional[dict] = None,
        **options,
    ) -> Any:
        effective_args = args if args is not None else self.args
        effective_kwargs = dict(self.kwargs)
        if kwargs:
            effective_kwargs.update(kwargs)
        merged_options = dict(self.options)
        merged_options.update(options)
        if self.app is not None:
            return self.app.send_task(
                self.task_name,
                args=effective_args,
                kwargs=effective_kwargs,
                task_id=self.task_id,
                **merged_options,
            )
        from taskorbit.result import AsyncResult
        return AsyncResult(task_id=self.task_id)

    def delay(self, *args, **kwargs) -> Any:
        merged_args = args if args else self.args
        merged_kwargs = dict(self.kwargs)
        merged_kwargs.update(kwargs)
        return self.apply_async(args=merged_args, kwargs=merged_kwargs)

    def clone(self, args: Optional[tuple] = None, kwargs: Optional[dict] = None) -> "Signature":
        new_args = args if args is not None else self.args
        new_kwargs = dict(self.kwargs)
        if kwargs:
            new_kwargs.update(kwargs)
        return Signature(
            task_name=self.task_name,
            args=new_args,
            kwargs=new_kwargs,
            options=dict(self.options),
            immutable=self.immutable,
            subtask_type=self.subtask_type,
            app=self.app,
            task_id=str(uuid.uuid4()),
        )

    def set(self, **options) -> "Signature":
        self.options.update(options)
        return self

    def freeze(self, task_id: Optional[str] = None) -> "Signature":
        if task_id:
            self.task_id = task_id
        return self

    def link(self, callback: "Signature") -> "Signature":
        self.options.setdefault("link", []).append(callback)
        return self

    def link_error(self, errback: "Signature") -> "Signature":
        self.options.setdefault("link_error", []).append(errback)
        return self

    def __or__(self, other: "Signature") -> Any:
        from taskorbit.canvas import chain
        if isinstance(other, Signature):
            return chain(self, other)
        return NotImplemented

    def __call__(self, *args, **kwargs) -> Any:
        return self.apply_async(args=args, kwargs=kwargs)

    def as_dict(self) -> dict:
        return {
            "task_name": self.task_name,
            "args": list(self.args),
            "kwargs": self.kwargs,
            "options": self.options,
            "immutable": self.immutable,
            "subtask_type": self.subtask_type,
            "task_id": self.task_id,
        }

    @classmethod
    def from_dict(cls, data: dict, app: Optional[Any] = None) -> "Signature":
        return cls(
            task_name=data["task_name"],
            args=tuple(data.get("args", ())),
            kwargs=data.get("kwargs", {}),
            options=data.get("options", {}),
            immutable=data.get("immutable", False),
            subtask_type=data.get("subtask_type"),
            app=app,
            task_id=data.get("task_id"),
        )

    def __repr__(self) -> str:
        return f"Signature({self.task_name!r}, args={self.args!r}, kwargs={self.kwargs!r})"


_task_registry: dict[str, "Task"] = {}


class TaskMeta(type):

    def __new__(mcs, name: str, bases: tuple, namespace: dict, **kwargs):
        cls = super().__new__(mcs, name, bases, namespace)
        if name not in ("TaskBase", "Task") and not namespace.get("_abstract", False):
            task_name = namespace.get("name") or f"{namespace.get('__module__', '__main__')}.{name}"
            cls.name = task_name
            if task_name not in _task_registry:
                _task_registry[task_name] = cls
        return cls


class TaskBase(metaclass=TaskMeta):
    _abstract = True

    name: str = ""
    bind: bool = False
    max_retries: int = 3
    default_retry_delay: float = 60.0
    rate_limit: Optional[str] = None
    time_limit: Optional[int] = None
    soft_time_limit: Optional[int] = None
    priority: int = 0
    queue: str = "default"
    serializer: Optional[str] = None
    acks_late: bool = False
    reject_on_worker_lost: bool = False
    typing: bool = True
    trail: bool = True
    autoretry_for: Tuple[Type[Exception], ...] = ()
    autoretry_backoff: bool = False
    autoretry_backoff_max: int = 600
    autoretry_jitter: bool = True
    retry_kwargs: Optional[dict] = None

    _app: Optional[Any] = None
    request: TaskRequest = None

    def __init__(self):
        if self.request is None:
            self.request = TaskRequest()

    def __init_subclass__(cls, **kwargs):
        super().__init_subclass__(**kwargs)

    def run(self, *args, **kwargs) -> Any:
        raise NotImplementedError("Task must implement run()")

    def __call__(self, *args, **kwargs) -> Any:
        self.request = TaskRequest(
            task_id=str(uuid.uuid4()),
            task_name=self.name,
            args=args,
            kwargs=kwargs,
            called_directly=True,
            time_start=time.monotonic(),
        )
        try:
            self.before_start(self.request.task_id, args, kwargs)
            if self.bind:
                result = self.run(self, *args, **kwargs)
            else:
                result = self.run(*args, **kwargs)
            self.on_success(result, self.request.task_id, args, kwargs)
            return result
        except Exception as exc:
            if self.autoretry_for and isinstance(exc, self.autoretry_for):
                try:
                    return self.retry(exc=exc)
                except MaxRetriesExceeded:
                    self.on_failure(exc, self.request.task_id, args, kwargs, None)
                    raise
            self.on_failure(exc, self.request.task_id, args, kwargs, None)
            raise
        finally:
            self.after_return(
                self.request.task_id if self.request else "",
                args,
                kwargs,
                None,
            )

    def apply_async(
        self,
        args: Optional[tuple] = None,
        kwargs: Optional[dict] = None,
        task_id: Optional[str] = None,
        countdown: Optional[float] = None,
        eta: Optional[float] = None,
        expires: Optional[float] = None,
        priority: Optional[int] = None,
        queue: Optional[str] = None,
        link: Optional[list] = None,
        link_error: Optional[list] = None,
        **options,
    ) -> Any:
        tid = task_id or str(uuid.uuid4())
        effective_queue = queue or self.queue
        effective_priority = priority if priority is not None else self.priority
        effective_eta = eta
        if countdown is not None and eta is None:
            effective_eta = time.time() + countdown

        if self._app is not None:
            return self._app.send_task(
                self.name,
                args=args or (),
                kwargs=kwargs or {},
                task_id=tid,
                queue=effective_queue,
                priority=effective_priority,
                eta=effective_eta,
                expires=expires,
                link=link,
                link_error=link_error,
                **options,
            )

        from taskorbit.result import AsyncResult
        return AsyncResult(task_id=tid)

    def delay(self, *args, **kwargs) -> Any:
        return self.apply_async(args=args, kwargs=kwargs)

    def retry(
        self,
        exc: Optional[Exception] = None,
        countdown: Optional[float] = None,
        max_retries: Optional[int] = None,
        throw: bool = True,
        **kwargs,
    ) -> Any:
        max_r = max_retries if max_retries is not None else self.max_retries
        retries = self.request.retries if self.request else 0

        if retries >= max_r:
            if exc is not None:
                raise MaxRetriesExceeded(
                    task_id=self.request.task_id if self.request else "",
                    max_retries=max_r,
                    original_exception=exc,
                )
            raise MaxRetriesExceeded(
                task_id=self.request.task_id if self.request else "",
                max_retries=max_r,
            )

        delay = countdown
        if delay is None:
            if self.autoretry_backoff:
                delay = compute_backoff(
                    retries,
                    BackoffStrategy.EXPONENTIAL,
                    base=1.0,
                    factor=2.0,
                )
                delay = min(delay, self.autoretry_backoff_max)
                if self.autoretry_jitter:
                    delay = apply_jitter(delay, JitterMode.FULL)
            else:
                delay = self.default_retry_delay

        self.on_retry(exc, self.request.task_id if self.request else "", (), {}, None)

        if throw:
            raise TaskRetryError(
                task_id=self.request.task_id if self.request else "",
                original_exception=exc,
                when=delay,
            )
        return None

    def s(self, *args, **kwargs) -> Signature:
        return Signature(
            task_name=self.name,
            args=args,
            kwargs=kwargs,
            app=self._app,
        )

    def si(self, *args, **kwargs) -> Signature:
        return Signature(
            task_name=self.name,
            args=args,
            kwargs=kwargs,
            immutable=True,
            app=self._app,
        )

    def signature(self, args: Optional[tuple] = None, kwargs: Optional[dict] = None, **options) -> Signature:
        return Signature(
            task_name=self.name,
            args=args or (),
            kwargs=kwargs or {},
            options=options,
            app=self._app,
        )

    def on_success(self, retval: Any, task_id: str, args: tuple, kwargs: dict) -> None:
        pass

    def on_failure(self, exc: Exception, task_id: str, args: tuple, kwargs: dict, einfo: Any) -> None:
        pass

    def on_retry(self, exc: Exception, task_id: str, args: tuple, kwargs: dict, einfo: Any) -> None:
        pass

    def before_start(self, task_id: str, args: tuple, kwargs: dict) -> None:
        pass

    def after_return(self, task_id: str, args: tuple, kwargs: dict, retval: Any) -> None:
        pass

    def __repr__(self) -> str:
        return f"<Task: {self.name}>"


class Task(TaskBase):
    _abstract = True


def task(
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
    typing: bool = True,
    trail: bool = True,
    autoretry_for: Tuple[Type[Exception], ...] = (),
    autoretry_backoff: bool = False,
    autoretry_backoff_max: int = 600,
    autoretry_jitter: bool = True,
    retry_kwargs: Optional[dict] = None,
    app: Optional[Any] = None,
) -> Any:

    def decorator(func: Callable) -> Task:
        task_name = name or f"{func.__module__}.{func.__qualname__}"

        class WrappedTask(Task):
            _abstract = False

        WrappedTask.name = task_name
        WrappedTask.bind = bind
        WrappedTask.max_retries = max_retries
        WrappedTask.default_retry_delay = default_retry_delay
        WrappedTask.rate_limit = rate_limit
        WrappedTask.time_limit = time_limit
        WrappedTask.soft_time_limit = soft_time_limit
        WrappedTask.priority = priority
        WrappedTask.queue = queue
        WrappedTask.serializer = serializer
        WrappedTask.acks_late = acks_late
        WrappedTask.reject_on_worker_lost = reject_on_worker_lost
        WrappedTask.typing = typing
        WrappedTask.trail = trail
        WrappedTask.autoretry_for = autoretry_for
        WrappedTask.autoretry_backoff = autoretry_backoff
        WrappedTask.autoretry_backoff_max = autoretry_backoff_max
        WrappedTask.autoretry_jitter = autoretry_jitter
        WrappedTask.retry_kwargs = retry_kwargs
        WrappedTask._app = app

        WrappedTask.run = staticmethod(func) if not bind else func

        instance = WrappedTask()
        instance.name = task_name
        instance.__name__ = func.__name__
        instance.__module__ = func.__module__
        instance.__qualname__ = func.__qualname__
        instance.__doc__ = func.__doc__
        instance.__wrapped__ = func

        _task_registry[task_name] = instance

        return instance

    if _func is not None:
        return decorator(_func)
    return decorator


def get_task_registry() -> dict[str, Any]:
    return dict(_task_registry)


def register_task(task_instance: Task) -> None:
    _task_registry[task_instance.name] = task_instance


def unregister_task(name: str) -> None:
    _task_registry.pop(name, None)
