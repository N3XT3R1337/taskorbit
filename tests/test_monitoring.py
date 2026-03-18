import pytest

from taskorbit.monitoring.collector import MetricsCollector


@pytest.fixture
def collector():
    return MetricsCollector()


class TestMetricsCollector:

    def test_collector_track_task_started(self, collector):
        collector.task_started("task-1", "tasks.add", "default", worker_id="w1")
        stats = collector.get_task_stats()
        assert stats["total_started"] == 1

    def test_collector_track_task_completed(self, collector):
        collector.task_started("task-2", "tasks.add", "default")
        collector.task_completed("task-2", "tasks.add", "default", runtime=0.5)
        stats = collector.get_task_stats()
        assert stats["total_completed"] == 1
        assert stats["active"] == 0

    def test_collector_track_task_failed(self, collector):
        collector.task_started("task-3", "tasks.add", "default")
        collector.task_failed("task-3", "tasks.add", "default", error="ValueError")
        stats = collector.get_task_stats()
        assert stats["total_failed"] == 1

    def test_collector_track_task_retried(self, collector):
        collector.task_retried("task-4", "tasks.add", "default", retry_count=1)
        stats = collector.get_task_stats()
        assert stats["total_retried"] == 1

    def test_collector_combined_stats(self, collector):
        collector.task_started("t1", "tasks.add", "default", worker_id="w1")
        collector.task_completed("t1", "tasks.add", "default", runtime=0.1)
        collector.task_started("t2", "tasks.mul", "default", worker_id="w1")
        collector.task_failed("t2", "tasks.mul", "default", error="Error")

        stats = collector.get_task_stats()
        assert stats["total_started"] == 2
        assert stats["total_completed"] == 1
        assert stats["total_failed"] == 1

    def test_collector_worker_online_offline(self, collector):
        collector.worker_online("w1", queues=["default"], concurrency=4)
        stats = collector.get_worker_stats()
        assert stats["total"] == 1
        assert stats["online"] == 1

        collector.worker_offline("w1")
        stats = collector.get_worker_stats()
        assert stats["offline"] == 1

    def test_collector_worker_heartbeat(self, collector):
        collector.worker_online("w1")
        collector.worker_heartbeat("w1", cpu_usage=50.0, memory_usage=30.0)
        stats = collector.get_worker_stats()
        assert stats["workers"]["w1"]["cpu_usage"] == 50.0

    def test_collector_queue_stats(self, collector):
        collector.task_started("t1", "tasks.add", "high")
        collector.task_completed("t1", "tasks.add", "high", runtime=0.1)
        collector.task_started("t2", "tasks.add", "low")
        collector.task_failed("t2", "tasks.add", "low", error="err")

        queue_stats = collector.get_queue_stats()
        assert queue_stats["high"]["completed"] == 1
        assert queue_stats["low"]["failed"] == 1

    def test_collector_reset(self, collector):
        collector.task_started("t1", "tasks.add", "default")
        collector.task_completed("t1", "tasks.add", "default", runtime=0.1)
        collector.reset()
        stats = collector.get_task_stats()
        assert stats["total_started"] == 0
        assert stats["total_completed"] == 0


class TestMonitoringAPI:

    @pytest.mark.asyncio
    async def test_get_stats_endpoint(self):
        from taskorbit.monitoring.api import create_monitoring_app
        from httpx import AsyncClient, ASGITransport

        app = create_monitoring_app(None)
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            resp = await client.get("/api/stats")
            assert resp.status_code == 200
            data = resp.json()
            assert "total_tasks" in data

    @pytest.mark.asyncio
    async def test_get_workers_endpoint(self):
        from taskorbit.monitoring.api import create_monitoring_app
        from httpx import AsyncClient, ASGITransport

        app = create_monitoring_app(None)
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            resp = await client.get("/api/workers")
            assert resp.status_code == 200
            data = resp.json()
            assert "workers" in data

    @pytest.mark.asyncio
    async def test_get_tasks_endpoint(self):
        from taskorbit.monitoring.api import create_monitoring_app
        from httpx import AsyncClient, ASGITransport

        app = create_monitoring_app(None)
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            resp = await client.get("/api/tasks")
            assert resp.status_code == 200

    @pytest.mark.asyncio
    async def test_get_queues_endpoint(self):
        from taskorbit.monitoring.api import create_monitoring_app
        from httpx import AsyncClient, ASGITransport

        app = create_monitoring_app(None)
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            resp = await client.get("/api/queues")
            assert resp.status_code == 200

    @pytest.mark.asyncio
    async def test_get_analytics_endpoint(self):
        from taskorbit.monitoring.api import create_monitoring_app
        from httpx import AsyncClient, ASGITransport

        app = create_monitoring_app(None)
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            resp = await client.get("/api/analytics/throughput")
            assert resp.status_code == 200
