import asyncio
from unittest.mock import MagicMock, AsyncMock

import pytest

from taskorbit.config import Config
from taskorbit.serialization import JsonSerializer, MsgpackSerializer, SerializerRegistry
from taskorbit.priority_queue import PriorityQueue, AsyncPriorityQueue
from taskorbit.exceptions import (
    TaskOrbitError,
    TaskTimeout,
    MaxRetriesExceeded,
    SerializationError,
    BrokerConnectionError,
    ConfigError,
)


@pytest.fixture
def config():
    return Config()


@pytest.fixture
def custom_config():
    return Config(
        broker_url="memory://localhost",
        result_backend_url="memory://localhost",
        default_queue="test-queue",
        task_serializer="json",
        result_serializer="json",
        worker_concurrency=2,
        worker_prefetch_multiplier=2,
        task_default_retry_limit=5,
        worker_heartbeat_interval=10,
        worker_heartbeat_timeout=30,
    )


@pytest.fixture
def json_serializer():
    return JsonSerializer()


@pytest.fixture
def msgpack_serializer():
    return MsgpackSerializer()


@pytest.fixture
def serializer_registry():
    return SerializerRegistry()


@pytest.fixture
def priority_queue():
    return PriorityQueue()


@pytest.fixture
def async_priority_queue():
    return AsyncPriorityQueue()


@pytest.fixture
def memory_broker():
    from taskorbit.broker.memory_broker import MemoryBroker
    return MemoryBroker(url="memory://localhost")


@pytest.fixture
def result_backend():
    from taskorbit.result import InMemoryResultBackend
    return InMemoryResultBackend()


@pytest.fixture
def collector():
    from taskorbit.monitoring.collector import MetricsCollector
    return MetricsCollector()


@pytest.fixture
def sample_task():
    from taskorbit.task import task

    @task(name="tests.add")
    def add(x, y):
        return x + y

    return add


@pytest.fixture
def app():
    from taskorbit.app import TaskOrbit
    return TaskOrbit(
        config=Config(
            broker_url="memory://localhost",
            result_backend_url="memory://localhost",
            task_serializer="json",
            result_serializer="json",
        )
    )
