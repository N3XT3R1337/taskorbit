import time

import pytest

from taskorbit.result import (
    AsyncResult,
    InMemoryResultBackend,
    TaskState,
    ResultMeta,
    ResultSet,
)


@pytest.fixture
def backend():
    return InMemoryResultBackend()


class TestResultStates:

    def test_result_pending_state(self, backend):
        result = AsyncResult(task_id="pending-1", backend=backend)
        assert result.state == TaskState.PENDING.value
        assert result.ready() is False

    def test_result_success_state(self, backend):
        backend.set_result("success-1", TaskState.SUCCESS, result=42)
        result = AsyncResult(task_id="success-1", backend=backend)
        assert result.state == TaskState.SUCCESS.value
        assert result.ready() is True
        assert result.successful() is True
        assert result.result == 42

    def test_result_failure_state(self, backend):
        backend.set_result(
            "fail-1",
            TaskState.FAILURE,
            result=None,
            traceback="Traceback...",
        )
        result = AsyncResult(task_id="fail-1", backend=backend)
        assert result.state == TaskState.FAILURE.value
        assert result.ready() is True
        assert result.failed() is True
        assert result.traceback is not None

    def test_result_revoked_state(self, backend):
        backend.set_result("revoked-1", TaskState.REVOKED)
        result = AsyncResult(task_id="revoked-1", backend=backend)
        assert result.state == TaskState.REVOKED.value

    def test_result_retry_state(self, backend):
        backend.set_result("retry-1", TaskState.RETRY)
        result = AsyncResult(task_id="retry-1", backend=backend)
        assert result.state == TaskState.RETRY.value
        assert result.ready() is False


class TestResultBackendStorage:

    def test_store_and_get_result(self, backend):
        backend.set_result("task-1", TaskState.SUCCESS, result={"data": [1, 2, 3]})
        stored = backend.get_result("task-1")
        assert stored is not None
        assert stored.status == TaskState.SUCCESS
        assert stored.result == {"data": [1, 2, 3]}

    def test_get_nonexistent(self, backend):
        stored = backend.get_result("nonexistent")
        assert stored is None

    def test_store_overwrite(self, backend):
        backend.set_result("task-2", TaskState.STARTED)
        backend.set_result("task-2", TaskState.SUCCESS, result=99)
        stored = backend.get_result("task-2")
        assert stored.status == TaskState.SUCCESS
        assert stored.result == 99

    def test_result_forget(self, backend):
        backend.set_result("forget-1", TaskState.SUCCESS, result=42)
        result = AsyncResult(task_id="forget-1", backend=backend)
        result.forget()
        stored = backend.get_result("forget-1")
        assert stored is None

    def test_result_ttl_expiry(self, backend):
        short_ttl_backend = InMemoryResultBackend(result_ttl=1)
        short_ttl_backend.set_result("ttl-1", TaskState.SUCCESS, result="data")
        short_ttl_backend._results["ttl-1"].created_at = time.time() - 2
        stored = short_ttl_backend.get_result("ttl-1")
        assert stored is None

    def test_store_multiple_results(self, backend):
        for i in range(10):
            backend.set_result(f"batch-{i}", TaskState.SUCCESS, result=i * 10)
        for i in range(10):
            stored = backend.get_result(f"batch-{i}")
            assert stored is not None
            assert stored.result == i * 10


class TestResultSet:

    def test_result_set_ready(self, backend):
        backend.set_result("rs-1", TaskState.SUCCESS, result=1)
        backend.set_result("rs-2", TaskState.SUCCESS, result=2)
        rs = ResultSet([
            AsyncResult("rs-1", backend=backend),
            AsyncResult("rs-2", backend=backend),
        ])
        assert rs.ready() is True

    def test_result_set_not_ready(self, backend):
        backend.set_result("rs-3", TaskState.SUCCESS, result=1)
        rs = ResultSet([
            AsyncResult("rs-3", backend=backend),
            AsyncResult("rs-4", backend=backend),
        ])
        assert rs.ready() is False

    def test_result_set_len(self, backend):
        rs = ResultSet([
            AsyncResult("a", backend=backend),
            AsyncResult("b", backend=backend),
        ])
        assert len(rs) == 2

    def test_result_set_completed_count(self, backend):
        backend.set_result("c-1", TaskState.SUCCESS, result=1)
        rs = ResultSet([
            AsyncResult("c-1", backend=backend),
            AsyncResult("c-2", backend=backend),
        ])
        assert rs.completed_count() == 1

    def test_async_result_repr(self, backend):
        result = AsyncResult(task_id="repr-1", backend=backend)
        assert "repr-1" in repr(result)

    def test_async_result_equality(self, backend):
        r1 = AsyncResult(task_id="eq-1", backend=backend)
        r2 = AsyncResult(task_id="eq-1", backend=backend)
        assert r1 == r2
