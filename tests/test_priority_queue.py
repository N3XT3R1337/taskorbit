import asyncio
import time

import pytest

from taskorbit.priority_queue import (
    PriorityQueue,
    AsyncPriorityQueue,
    PriorityItem,
    Empty,
    Full,
)


class TestPriorityQueueOrdering:

    def test_push_pop_order(self, priority_queue):
        priority_queue.push(priority=5, task_id="medium", data="m")
        priority_queue.push(priority=1, task_id="low", data="l")
        priority_queue.push(priority=9, task_id="high", data="h")

        first = priority_queue.pop()
        second = priority_queue.pop()
        third = priority_queue.pop()

        assert first.task_id == "low"
        assert second.task_id == "medium"
        assert third.task_id == "high"

    def test_push_pop_same_priority(self, priority_queue):
        base_time = time.monotonic()
        priority_queue.push(priority=5, task_id="first", data="1", timestamp=base_time)
        priority_queue.push(priority=5, task_id="second", data="2", timestamp=base_time + 0.001)
        priority_queue.push(priority=5, task_id="third", data="3", timestamp=base_time + 0.002)

        first = priority_queue.pop()
        second = priority_queue.pop()
        third = priority_queue.pop()

        assert first.task_id == "first"
        assert second.task_id == "second"
        assert third.task_id == "third"

    def test_mixed_priorities(self, priority_queue):
        priority_queue.push(priority=10, task_id="t1")
        priority_queue.push(priority=1, task_id="t2")
        priority_queue.push(priority=5, task_id="t3")
        priority_queue.push(priority=1, task_id="t4")

        items = []
        while not priority_queue.is_empty():
            items.append(priority_queue.pop())

        priorities = [item.priority for item in items]
        assert priorities == sorted(priorities)


class TestPriorityQueueOperations:

    def test_peek(self, priority_queue):
        priority_queue.push(priority=3, task_id="a")
        priority_queue.push(priority=1, task_id="b")

        peeked = priority_queue.peek()
        assert peeked.task_id == "b"
        assert peeked.priority == 1
        assert len(priority_queue) == 2

    def test_remove(self, priority_queue):
        priority_queue.push(priority=1, task_id="keep")
        priority_queue.push(priority=2, task_id="remove_me")
        priority_queue.push(priority=3, task_id="also_keep")

        result = priority_queue.remove("remove_me")
        assert result is True
        assert len(priority_queue) == 2

        item = priority_queue.pop()
        assert item.task_id == "keep"
        item = priority_queue.pop()
        assert item.task_id == "also_keep"

    def test_remove_nonexistent(self, priority_queue):
        result = priority_queue.remove("nonexistent")
        assert result is False

    def test_empty_pop_raises(self, priority_queue):
        with pytest.raises(Empty):
            priority_queue.pop()

    def test_empty_peek_raises(self, priority_queue):
        with pytest.raises(Empty):
            priority_queue.peek()

    def test_len_and_is_empty(self, priority_queue):
        assert len(priority_queue) == 0
        assert priority_queue.is_empty() is True
        assert bool(priority_queue) is False

        priority_queue.push(priority=1, task_id="item1")
        assert len(priority_queue) == 1
        assert priority_queue.is_empty() is False
        assert bool(priority_queue) is True

        priority_queue.push(priority=2, task_id="item2")
        assert len(priority_queue) == 2

        priority_queue.pop()
        assert len(priority_queue) == 1

    def test_clear(self, priority_queue):
        for i in range(10):
            priority_queue.push(priority=i, task_id=f"task-{i}")
        assert len(priority_queue) == 10

        cleared = priority_queue.clear()
        assert cleared == 10
        assert len(priority_queue) == 0
        assert priority_queue.is_empty() is True

    def test_contains(self, priority_queue):
        priority_queue.push(priority=1, task_id="present")
        assert priority_queue.contains("present") is True
        assert "present" in priority_queue
        assert "absent" not in priority_queue

    def test_reprioritize(self, priority_queue):
        priority_queue.push(priority=5, task_id="task1")
        priority_queue.push(priority=3, task_id="task2")

        result = priority_queue.reprioritize("task1", 1)
        assert result is True

        item = priority_queue.pop()
        assert item.task_id == "task1"
        assert item.priority == 1

    def test_maxsize(self):
        q = PriorityQueue(maxsize=2)
        q.push(priority=1, task_id="t1")
        q.push(priority=2, task_id="t2")
        with pytest.raises(Full):
            q.push(priority=3, task_id="t3")

    def test_to_list(self, priority_queue):
        priority_queue.push(priority=3, task_id="c")
        priority_queue.push(priority=1, task_id="a")
        priority_queue.push(priority=2, task_id="b")

        items = priority_queue.to_list()
        assert len(items) == 3
        assert items[0].task_id == "a"
        assert items[1].task_id == "b"
        assert items[2].task_id == "c"

    def test_iterator(self, priority_queue):
        priority_queue.push(priority=2, task_id="b")
        priority_queue.push(priority=1, task_id="a")

        items = list(priority_queue)
        assert len(items) == 2
        assert items[0].priority <= items[1].priority


class TestAsyncPriorityQueue:

    @pytest.mark.asyncio
    async def test_async_push_pop(self, async_priority_queue):
        await async_priority_queue.push(priority=5, task_id="mid")
        await async_priority_queue.push(priority=1, task_id="low")
        await async_priority_queue.push(priority=9, task_id="high")

        first = await async_priority_queue.pop()
        assert first.task_id == "low"

        second = await async_priority_queue.pop()
        assert second.task_id == "mid"

        third = await async_priority_queue.pop()
        assert third.task_id == "high"

    @pytest.mark.asyncio
    async def test_async_pop_nowait_empty(self, async_priority_queue):
        with pytest.raises(Empty):
            await async_priority_queue.pop_nowait()

    @pytest.mark.asyncio
    async def test_async_peek(self, async_priority_queue):
        await async_priority_queue.push(priority=3, task_id="x")
        item = await async_priority_queue.peek()
        assert item.task_id == "x"
        assert async_priority_queue.size == 1

    @pytest.mark.asyncio
    async def test_async_remove(self, async_priority_queue):
        await async_priority_queue.push(priority=1, task_id="keep")
        await async_priority_queue.push(priority=2, task_id="drop")

        removed = await async_priority_queue.remove("drop")
        assert removed is True
        assert async_priority_queue.size == 1

    @pytest.mark.asyncio
    async def test_async_clear(self, async_priority_queue):
        for i in range(5):
            await async_priority_queue.push(priority=i, task_id=f"t{i}")
        cleared = await async_priority_queue.clear()
        assert cleared == 5
        assert async_priority_queue.is_empty() is True

    @pytest.mark.asyncio
    async def test_async_len_and_empty(self, async_priority_queue):
        assert len(async_priority_queue) == 0
        assert async_priority_queue.is_empty() is True

        await async_priority_queue.push(priority=1, task_id="a")
        assert len(async_priority_queue) == 1
        assert async_priority_queue.is_empty() is False
