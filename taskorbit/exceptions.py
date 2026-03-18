import traceback
from typing import Optional, Tuple, Type


class TaskOrbitError(Exception):

    def __init__(self, message: str = "", *args, **kwargs):
        self.message = message
        super().__init__(message, *args)

    def __str__(self):
        return self.message or self.__class__.__name__

    def __repr__(self):
        return f"{self.__class__.__name__}({self.message!r})"

    def as_dict(self) -> dict:
        return {
            "type": self.__class__.__name__,
            "message": self.message,
            "module": self.__class__.__module__,
        }

    @classmethod
    def from_dict(cls, data: dict) -> "TaskOrbitError":
        return cls(message=data.get("message", ""))


class TaskTimeout(TaskOrbitError):

    def __init__(self, task_id: str, timeout: float, message: str = ""):
        self.task_id = task_id
        self.timeout = timeout
        msg = message or f"Task {task_id} exceeded timeout of {timeout}s"
        super().__init__(msg)

    def as_dict(self) -> dict:
        d = super().as_dict()
        d.update({"task_id": self.task_id, "timeout": self.timeout})
        return d

    @classmethod
    def from_dict(cls, data: dict) -> "TaskTimeout":
        return cls(
            task_id=data.get("task_id", ""),
            timeout=data.get("timeout", 0),
            message=data.get("message", ""),
        )


class TaskRetryError(TaskOrbitError):

    def __init__(
        self,
        task_id: str,
        original_exception: Optional[Exception] = None,
        when: Optional[float] = None,
        message: str = "",
    ):
        self.task_id = task_id
        self.original_exception = original_exception
        self.when = when
        msg = message or f"Task {task_id} scheduled for retry"
        if when is not None:
            msg += f" in {when}s"
        super().__init__(msg)

    @property
    def original_traceback(self) -> Optional[str]:
        if self.original_exception:
            return "".join(
                traceback.format_exception(
                    type(self.original_exception),
                    self.original_exception,
                    self.original_exception.__traceback__,
                )
            )
        return None

    def as_dict(self) -> dict:
        d = super().as_dict()
        d.update({
            "task_id": self.task_id,
            "when": self.when,
            "original_exception_type": (
                type(self.original_exception).__name__
                if self.original_exception
                else None
            ),
        })
        return d


class MaxRetriesExceeded(TaskOrbitError):

    def __init__(
        self,
        task_id: str,
        max_retries: int,
        original_exception: Optional[Exception] = None,
        message: str = "",
    ):
        self.task_id = task_id
        self.max_retries = max_retries
        self.original_exception = original_exception
        msg = message or f"Task {task_id} exceeded max retries ({max_retries})"
        super().__init__(msg)

    @property
    def retry_count(self) -> int:
        return self.max_retries

    def as_dict(self) -> dict:
        d = super().as_dict()
        d.update({
            "task_id": self.task_id,
            "max_retries": self.max_retries,
        })
        return d


class SerializationError(TaskOrbitError):

    def __init__(
        self,
        message: str = "",
        serializer_name: str = "",
        original_exception: Optional[Exception] = None,
    ):
        self.serializer_name = serializer_name
        self.original_exception = original_exception
        msg = message or f"Serialization error with {serializer_name}"
        super().__init__(msg)

    def as_dict(self) -> dict:
        d = super().as_dict()
        d.update({"serializer_name": self.serializer_name})
        return d


class BrokerConnectionError(TaskOrbitError):

    def __init__(
        self,
        broker_url: str = "",
        message: str = "",
        original_exception: Optional[Exception] = None,
    ):
        self.broker_url = broker_url
        self.original_exception = original_exception
        msg = message or f"Failed to connect to broker at {broker_url}"
        super().__init__(msg)

    @property
    def is_retryable(self) -> bool:
        return True

    def as_dict(self) -> dict:
        d = super().as_dict()
        d.update({"broker_url": self.broker_url})
        return d


class WorkerShutdown(TaskOrbitError):

    def __init__(
        self,
        worker_id: str = "",
        reason: str = "",
        graceful: bool = True,
        message: str = "",
    ):
        self.worker_id = worker_id
        self.reason = reason
        self.graceful = graceful
        msg = message or f"Worker {worker_id} shutting down: {reason}"
        super().__init__(msg)

    @property
    def is_graceful(self) -> bool:
        return self.graceful

    def as_dict(self) -> dict:
        d = super().as_dict()
        d.update({
            "worker_id": self.worker_id,
            "reason": self.reason,
            "graceful": self.graceful,
        })
        return d


class DependencyError(TaskOrbitError):

    def __init__(
        self,
        task_id: str,
        dependency_id: str,
        message: str = "",
    ):
        self.task_id = task_id
        self.dependency_id = dependency_id
        msg = message or f"Task {task_id} dependency {dependency_id} failed"
        super().__init__(msg)

    def as_dict(self) -> dict:
        d = super().as_dict()
        d.update({
            "task_id": self.task_id,
            "dependency_id": self.dependency_id,
        })
        return d


class RateLimitExceeded(TaskOrbitError):

    def __init__(
        self,
        task_name: str = "",
        rate_limit: str = "",
        retry_after: Optional[float] = None,
        message: str = "",
    ):
        self.task_name = task_name
        self.rate_limit = rate_limit
        self.retry_after = retry_after
        msg = message or f"Rate limit exceeded for {task_name}: {rate_limit}"
        if retry_after is not None:
            msg += f" (retry after {retry_after}s)"
        super().__init__(msg)

    @property
    def should_retry(self) -> bool:
        return self.retry_after is not None

    def as_dict(self) -> dict:
        d = super().as_dict()
        d.update({
            "task_name": self.task_name,
            "rate_limit": self.rate_limit,
            "retry_after": self.retry_after,
        })
        return d


class ResultNotReady(TaskOrbitError):

    def __init__(self, task_id: str, state: str = "PENDING", message: str = ""):
        self.task_id = task_id
        self.state = state
        msg = message or f"Result for task {task_id} not ready (state: {state})"
        super().__init__(msg)

    def as_dict(self) -> dict:
        d = super().as_dict()
        d.update({"task_id": self.task_id, "state": self.state})
        return d


class ResultExpired(TaskOrbitError):

    def __init__(self, task_id: str, ttl: Optional[int] = None, message: str = ""):
        self.task_id = task_id
        self.ttl = ttl
        msg = message or f"Result for task {task_id} has expired"
        if ttl is not None:
            msg += f" (TTL: {ttl}s)"
        super().__init__(msg)

    def as_dict(self) -> dict:
        d = super().as_dict()
        d.update({"task_id": self.task_id, "ttl": self.ttl})
        return d


class InvalidTaskState(TaskOrbitError):

    VALID_TRANSITIONS: dict = {
        "PENDING": {"RECEIVED", "REVOKED"},
        "RECEIVED": {"STARTED", "REVOKED", "REJECTED"},
        "STARTED": {"SUCCESS", "FAILURE", "REVOKED", "RETRY"},
        "RETRY": {"RECEIVED", "REVOKED"},
        "SUCCESS": set(),
        "FAILURE": set(),
        "REVOKED": set(),
        "REJECTED": set(),
    }

    def __init__(
        self,
        task_id: str,
        current_state: str,
        attempted_state: str,
        message: str = "",
    ):
        self.task_id = task_id
        self.current_state = current_state
        self.attempted_state = attempted_state
        msg = message or (
            f"Invalid state transition for task {task_id}: "
            f"{current_state} -> {attempted_state}"
        )
        super().__init__(msg)

    @classmethod
    def validate_transition(cls, current: str, target: str) -> bool:
        valid = cls.VALID_TRANSITIONS.get(current, set())
        return target in valid

    def as_dict(self) -> dict:
        d = super().as_dict()
        d.update({
            "task_id": self.task_id,
            "current_state": self.current_state,
            "attempted_state": self.attempted_state,
        })
        return d


class ConfigError(TaskOrbitError):

    def __init__(
        self,
        key: str = "",
        value: object = None,
        expected_type: Optional[Type] = None,
        message: str = "",
    ):
        self.key = key
        self.value = value
        self.expected_type = expected_type
        msg = message or f"Configuration error for {key!r}"
        if expected_type is not None:
            msg += f" (expected {expected_type.__name__}, got {type(value).__name__})"
        super().__init__(msg)

    def as_dict(self) -> dict:
        d = super().as_dict()
        d.update({"key": self.key})
        return d


EXCEPTION_REGISTRY: dict[str, Type[TaskOrbitError]] = {
    "TaskTimeout": TaskTimeout,
    "TaskRetryError": TaskRetryError,
    "MaxRetriesExceeded": MaxRetriesExceeded,
    "SerializationError": SerializationError,
    "BrokerConnectionError": BrokerConnectionError,
    "WorkerShutdown": WorkerShutdown,
    "DependencyError": DependencyError,
    "RateLimitExceeded": RateLimitExceeded,
    "ResultNotReady": ResultNotReady,
    "ResultExpired": ResultExpired,
    "InvalidTaskState": InvalidTaskState,
    "ConfigError": ConfigError,
}


def deserialize_exception(data: dict) -> TaskOrbitError:
    exc_type = data.get("type", "TaskOrbitError")
    cls = EXCEPTION_REGISTRY.get(exc_type, TaskOrbitError)
    if hasattr(cls, "from_dict"):
        return cls.from_dict(data)
    return cls(message=data.get("message", ""))
