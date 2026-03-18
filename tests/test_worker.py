import time

import pytest

from taskorbit.broker.base import HeartbeatPayload
from taskorbit.broker.memory_broker import MemoryBroker
from taskorbit.worker.heartbeat import HeartbeatManager, HeartbeatMonitor, WorkerRegistry
from taskorbit.worker.pool import WorkerPool


@pytest.fixture
def broker():
    return MemoryBroker(url="memory://localhost")


class TestWorkerRegistry:

    def test_worker_registry_creation(self, broker):
        registry = WorkerRegistry(broker=broker)
        assert registry.worker_count == 0

    @pytest.mark.asyncio
    async def test_worker_registry_update(self, broker):
        registry = WorkerRegistry(broker=broker)
        payload = HeartbeatPayload(
            worker_id="w1",
            timestamp=time.time(),
            hostname="h1",
            pid=100,
            queues=["default"],
        )
        await registry.update_worker(payload)
        assert registry.worker_count == 1
        worker = registry.get_worker("w1")
        assert worker is not None
        assert worker.hostname == "h1"

    @pytest.mark.asyncio
    async def test_worker_registry_remove(self, broker):
        registry = WorkerRegistry(broker=broker)
        payload = HeartbeatPayload(
            worker_id="w1",
            timestamp=time.time(),
            hostname="h1",
            pid=100,
        )
        await registry.update_worker(payload)
        await registry.remove_worker("w1")
        assert registry.worker_count == 0

    @pytest.mark.asyncio
    async def test_worker_registry_active_workers(self, broker):
        registry = WorkerRegistry(broker=broker)
        for i, state in enumerate(["RUNNING", "RUNNING", "STOPPED"]):
            payload = HeartbeatPayload(
                worker_id=f"w{i}",
                timestamp=time.time(),
                hostname=f"h{i}",
                pid=100 + i,
                state=state,
            )
            await registry.update_worker(payload)
        assert registry.active_count >= 2

    @pytest.mark.asyncio
    async def test_worker_registry_get_stats(self, broker):
        registry = WorkerRegistry(broker=broker)
        payload = HeartbeatPayload(
            worker_id="w1",
            timestamp=time.time(),
            hostname="h1",
            pid=100,
        )
        await registry.update_worker(payload)
        stats = registry.get_stats()
        assert stats["total_workers"] >= 1


class TestHeartbeatManager:

    def test_heartbeat_manager_creation(self, broker):
        manager = HeartbeatManager(
            broker=broker,
            worker_id="worker-test",
            interval=10.0,
        )
        assert manager.worker_id == "worker-test"

    def test_heartbeat_manager_task_tracking(self, broker):
        manager = HeartbeatManager(
            broker=broker,
            worker_id="worker-test",
            interval=10.0,
        )
        manager.task_started("task-1")
        manager.task_started("task-2")
        stats = manager.get_stats()
        assert stats["active_tasks"] == 2

        manager.task_finished("task-1")
        stats = manager.get_stats()
        assert stats["active_tasks"] == 1


class TestHeartbeatMonitor:

    def test_heartbeat_monitor_creation(self, broker):
        monitor = HeartbeatMonitor(
            broker=broker,
            check_interval=5.0,
            dead_timeout=30.0,
        )
        assert monitor is not None


class TestWorkerPool:

    def test_worker_pool_creation(self):
        pool = WorkerPool()
        assert pool.size == 0
        assert pool.running is False

    def test_worker_pool_stats(self):
        pool = WorkerPool()
        stats = pool.get_stats()
        assert "running" in stats
        assert "concurrency" in stats
        assert "active_workers" in stats
