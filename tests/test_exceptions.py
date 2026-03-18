import pytest

from taskorbit.exceptions import (
    TaskOrbitError,
    TaskTimeout,
    MaxRetriesExceeded,
    SerializationError,
    BrokerConnectionError,
    ConfigError,
    TaskRetryError,
    WorkerShutdown,
    DependencyError,
    RateLimitExceeded,
    ResultNotReady,
    ResultExpired,
    InvalidTaskState,
    deserialize_exception,
)


class TestTaskTimeout:

    def test_task_timeout(self):
        exc = TaskTimeout(task_id="task-1", timeout=30.0)
        assert exc.task_id == "task-1"
        assert exc.timeout == 30.0
        assert "task-1" in str(exc)
        assert "30" in str(exc)

    def test_task_timeout_custom_message(self):
        exc = TaskTimeout(task_id="t1", timeout=10.0, message="Custom timeout msg")
        assert str(exc) == "Custom timeout msg"

    def test_task_timeout_as_dict(self):
        exc = TaskTimeout(task_id="t2", timeout=60.0)
        d = exc.as_dict()
        assert d["type"] == "TaskTimeout"
        assert d["task_id"] == "t2"
        assert d["timeout"] == 60.0

    def test_task_timeout_from_dict(self):
        data = {"task_id": "t3", "timeout": 45.0, "message": "restored"}
        exc = TaskTimeout.from_dict(data)
        assert exc.task_id == "t3"
        assert exc.timeout == 45.0


class TestMaxRetriesExceeded:

    def test_max_retries_exceeded(self):
        exc = MaxRetriesExceeded(task_id="retry-1", max_retries=3)
        assert exc.task_id == "retry-1"
        assert exc.max_retries == 3
        assert exc.retry_count == 3
        assert "retry-1" in str(exc)

    def test_max_retries_with_original(self):
        original = ValueError("bad input")
        exc = MaxRetriesExceeded(
            task_id="retry-2",
            max_retries=5,
            original_exception=original,
        )
        assert exc.original_exception is original

    def test_max_retries_as_dict(self):
        exc = MaxRetriesExceeded(task_id="r1", max_retries=10)
        d = exc.as_dict()
        assert d["max_retries"] == 10


class TestBrokerConnectionError:

    def test_broker_connection_error(self):
        exc = BrokerConnectionError(broker_url="redis://localhost:6379")
        assert exc.broker_url == "redis://localhost:6379"
        assert exc.is_retryable is True
        assert "redis://localhost:6379" in str(exc)

    def test_broker_connection_error_as_dict(self):
        exc = BrokerConnectionError(broker_url="amqp://rabbit:5672")
        d = exc.as_dict()
        assert d["broker_url"] == "amqp://rabbit:5672"


class TestSerializationError:

    def test_serialization_error(self):
        exc = SerializationError(
            message="Failed to encode",
            serializer_name="json",
        )
        assert exc.serializer_name == "json"
        assert "Failed to encode" in str(exc)

    def test_serialization_error_with_original(self):
        original = TypeError("not serializable")
        exc = SerializationError(
            serializer_name="msgpack",
            original_exception=original,
        )
        assert exc.original_exception is original


class TestOtherExceptions:

    def test_task_retry_error(self):
        exc = TaskRetryError(task_id="tr-1", when=5.0)
        assert exc.task_id == "tr-1"
        assert exc.when == 5.0
        assert "5" in str(exc)

    def test_worker_shutdown(self):
        exc = WorkerShutdown(worker_id="w1", reason="signal", graceful=True)
        assert exc.worker_id == "w1"
        assert exc.is_graceful is True

    def test_dependency_error(self):
        exc = DependencyError(task_id="d1", dependency_id="d0")
        assert exc.task_id == "d1"
        assert exc.dependency_id == "d0"

    def test_rate_limit_exceeded(self):
        exc = RateLimitExceeded(
            task_name="tasks.add",
            rate_limit="100/m",
            retry_after=5.0,
        )
        assert exc.should_retry is True
        assert exc.retry_after == 5.0

    def test_result_not_ready(self):
        exc = ResultNotReady(task_id="rn1", state="PENDING")
        assert exc.task_id == "rn1"
        assert exc.state == "PENDING"

    def test_result_expired(self):
        exc = ResultExpired(task_id="re1", ttl=3600)
        assert exc.task_id == "re1"
        assert exc.ttl == 3600

    def test_invalid_task_state(self):
        exc = InvalidTaskState(
            task_id="is1",
            current_state="SUCCESS",
            attempted_state="STARTED",
        )
        assert exc.current_state == "SUCCESS"
        assert exc.attempted_state == "STARTED"

    def test_invalid_task_state_validate_transition(self):
        assert InvalidTaskState.validate_transition("PENDING", "RECEIVED") is True
        assert InvalidTaskState.validate_transition("SUCCESS", "STARTED") is False
        assert InvalidTaskState.validate_transition("STARTED", "FAILURE") is True

    def test_config_error(self):
        exc = ConfigError(key="broker_url", value="bad", expected_type=str)
        assert exc.key == "broker_url"
        assert "broker_url" in str(exc)

    def test_base_exception(self):
        exc = TaskOrbitError("base error")
        assert str(exc) == "base error"
        assert repr(exc) == "TaskOrbitError('base error')"

    def test_deserialize_exception(self):
        data = {
            "type": "TaskTimeout",
            "task_id": "t1",
            "timeout": 30.0,
            "message": "timed out",
        }
        exc = deserialize_exception(data)
        assert isinstance(exc, TaskTimeout)
        assert exc.task_id == "t1"

    def test_deserialize_unknown_exception(self):
        data = {"type": "UnknownError", "message": "something happened"}
        exc = deserialize_exception(data)
        assert isinstance(exc, TaskOrbitError)
        assert "something happened" in str(exc)
