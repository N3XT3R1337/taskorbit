import asyncio

import pytest

from taskorbit.broker.base import MessageEnvelope, MessagePriority
from taskorbit.broker.memory_broker import MemoryBroker


@pytest.fixture
def broker():
    return MemoryBroker(url="memory://localhost")


def make_envelope(task_id, task_name="test.task", priority=MessagePriority.NORMAL, **kwargs):
    return MessageEnvelope(
        task_id=task_id,
        task_name=task_name,
        priority=priority,
        **kwargs,
    )


class TestMemoryBrokerPublishConsume:

    @pytest.mark.asyncio
    async def test_publish_consume(self, broker):
        await broker.connect()
        envelope = make_envelope("task-1", args=(1, 2))
        await broker.publish("default", envelope)

        received = []

        async def callback(msg):
            received.append(msg)

        await broker.consume("default", callback, prefetch_count=1)
        await asyncio.sleep(0.3)
        await broker.disconnect()

        assert len(received) == 1
        assert received[0].task_id == "task-1"

    @pytest.mark.asyncio
    async def test_publish_multiple(self, broker):
        await broker.connect()
        for i in range(5):
            envelope = make_envelope(f"task-{i}")
            await broker.publish("default", envelope)

        length = await broker.get_queue_length("default")
        assert length == 5
        await broker.disconnect()


class TestMemoryBrokerAcknowledge:

    @pytest.mark.asyncio
    async def test_acknowledge(self, broker):
        await broker.connect()
        envelope = make_envelope("ack-task")
        await broker.publish("default", envelope)

        received = []

        async def callback(msg):
            received.append(msg)

        await broker.consume("default", callback, prefetch_count=1)
        await asyncio.sleep(0.3)

        assert len(received) == 1
        await broker.acknowledge(received[0].delivery_tag)
        await broker.disconnect()

    @pytest.mark.asyncio
    async def test_reject_requeue(self, broker):
        await broker.connect()
        envelope = make_envelope("reject-task")
        await broker.publish("default", envelope)

        received = []
        call_count = 0

        async def callback(msg):
            nonlocal call_count
            call_count += 1
            if call_count == 1:
                received.append(msg)
                raise Exception("reject")

        await broker.consume("default", callback, prefetch_count=1)
        await asyncio.sleep(0.5)

        assert len(received) == 1
        await broker.disconnect()


class TestMemoryBrokerQueueOps:

    @pytest.mark.asyncio
    async def test_queue_length(self, broker):
        await broker.connect()
        assert await broker.get_queue_length("empty-queue") == 0

        for i in range(3):
            await broker.publish("test-q", make_envelope(f"t-{i}"))

        assert await broker.get_queue_length("test-q") == 3
        await broker.disconnect()

    @pytest.mark.asyncio
    async def test_purge(self, broker):
        await broker.connect()
        for i in range(5):
            await broker.publish("purge-q", make_envelope(f"p-{i}"))

        purged = await broker.purge("purge-q")
        assert purged == 5
        assert await broker.get_queue_length("purge-q") == 0
        await broker.disconnect()

    @pytest.mark.asyncio
    async def test_declare_queue(self, broker):
        await broker.connect()
        await broker.declare_queue("new-queue")
        length = await broker.get_queue_length("new-queue")
        assert length == 0
        await broker.disconnect()


class TestMemoryBrokerPriority:

    @pytest.mark.asyncio
    async def test_priority_ordering(self, broker):
        await broker.connect()
        await broker.publish(
            "prio-q",
            make_envelope("low", priority=MessagePriority.LOW),
            priority=MessagePriority.LOW,
        )
        await broker.publish(
            "prio-q",
            make_envelope("critical", priority=MessagePriority.CRITICAL),
            priority=MessagePriority.CRITICAL,
        )
        await broker.publish(
            "prio-q",
            make_envelope("normal", priority=MessagePriority.NORMAL),
            priority=MessagePriority.NORMAL,
        )

        received = []

        async def callback(msg):
            received.append(msg)

        await broker.consume("prio-q", callback, prefetch_count=3)
        await asyncio.sleep(0.5)

        assert len(received) == 3
        assert received[0].task_id == "critical"
        await broker.disconnect()


class TestMemoryBrokerResults:

    @pytest.mark.asyncio
    async def test_store_and_get_result(self, broker):
        await broker.connect()
        result_data = {"status": "SUCCESS", "result": 42}
        await broker.store_result("result-task-1", result_data)

        fetched = await broker.get_result("result-task-1")
        assert fetched is not None
        assert fetched["status"] == "SUCCESS"
        assert fetched["result"] == 42
        await broker.disconnect()

    @pytest.mark.asyncio
    async def test_delete_result(self, broker):
        await broker.connect()
        await broker.store_result("del-task", {"status": "SUCCESS"})
        deleted = await broker.delete_result("del-task")
        assert deleted is True

        fetched = await broker.get_result("del-task")
        assert fetched is None
        await broker.disconnect()

    @pytest.mark.asyncio
    async def test_get_nonexistent_result(self, broker):
        await broker.connect()
        fetched = await broker.get_result("nonexistent")
        assert fetched is None
        await broker.disconnect()
