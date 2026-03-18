import asyncio
import heapq
import itertools
import threading
import time
from dataclasses import dataclass, field
from typing import Any, Iterator, Optional


@dataclass(order=True)
class PriorityItem:
    priority: int
    timestamp: float = field(compare=True)
    sequence: int = field(default=0, compare=True)
    task_id: str = field(default="", compare=False)
    data: Any = field(default=None, compare=False)
    removed: bool = field(default=False, compare=False, repr=False)

    def __post_init__(self):
        if self.timestamp == 0:
            self.timestamp = time.monotonic()


class PriorityQueue:

    def __init__(self, maxsize: int = 0):
        self._heap: list[PriorityItem] = []
        self._lock = threading.Lock()
        self._not_empty = threading.Condition(self._lock)
        self._counter = itertools.count()
        self._task_map: dict[str, PriorityItem] = {}
        self._maxsize = maxsize
        self._size = 0

    def push(self, priority: int, task_id: str, data: Any = None, timestamp: Optional[float] = None) -> PriorityItem:
        with self._lock:
            if self._maxsize > 0 and self._size >= self._maxsize:
                raise Full(f"Queue is full (maxsize={self._maxsize})")
            ts = timestamp if timestamp is not None else time.monotonic()
            item = PriorityItem(
                priority=priority,
                timestamp=ts,
                sequence=next(self._counter),
                task_id=task_id,
                data=data,
            )
            heapq.heappush(self._heap, item)
            self._task_map[task_id] = item
            self._size += 1
            self._not_empty.notify()
            return item

    def pop(self, timeout: Optional[float] = None) -> PriorityItem:
        with self._not_empty:
            while True:
                while self._heap:
                    item = heapq.heappop(self._heap)
                    if not item.removed:
                        self._task_map.pop(item.task_id, None)
                        self._size -= 1
                        return item
                if timeout is not None:
                    if not self._not_empty.wait(timeout=timeout):
                        raise Empty("Queue is empty")
                else:
                    raise Empty("Queue is empty")

    def pop_blocking(self, timeout: Optional[float] = None) -> PriorityItem:
        with self._not_empty:
            deadline = None
            if timeout is not None:
                deadline = time.monotonic() + timeout
            while True:
                while self._heap:
                    item = heapq.heappop(self._heap)
                    if not item.removed:
                        self._task_map.pop(item.task_id, None)
                        self._size -= 1
                        return item
                remaining = None
                if deadline is not None:
                    remaining = deadline - time.monotonic()
                    if remaining <= 0:
                        raise Empty("Queue is empty (timeout)")
                if not self._not_empty.wait(timeout=remaining):
                    raise Empty("Queue is empty (timeout)")

    def peek(self) -> PriorityItem:
        with self._lock:
            while self._heap:
                if not self._heap[0].removed:
                    return self._heap[0]
                heapq.heappop(self._heap)
            raise Empty("Queue is empty")

    def remove(self, task_id: str) -> bool:
        with self._lock:
            item = self._task_map.pop(task_id, None)
            if item is None:
                return False
            item.removed = True
            self._size -= 1
            return True

    @property
    def size(self) -> int:
        with self._lock:
            return self._size

    def clear(self) -> int:
        with self._lock:
            count = self._size
            self._heap.clear()
            self._task_map.clear()
            self._size = 0
            return count

    def is_empty(self) -> bool:
        with self._lock:
            return self._size == 0

    def contains(self, task_id: str) -> bool:
        with self._lock:
            item = self._task_map.get(task_id)
            return item is not None and not item.removed

    def reprioritize(self, task_id: str, new_priority: int) -> bool:
        with self._lock:
            old_item = self._task_map.get(task_id)
            if old_item is None or old_item.removed:
                return False
            old_item.removed = True
            new_item = PriorityItem(
                priority=new_priority,
                timestamp=old_item.timestamp,
                sequence=next(self._counter),
                task_id=task_id,
                data=old_item.data,
            )
            heapq.heappush(self._heap, new_item)
            self._task_map[task_id] = new_item
            return True

    def __len__(self) -> int:
        return self.size

    def __bool__(self) -> bool:
        return not self.is_empty()

    def __contains__(self, task_id: str) -> bool:
        return self.contains(task_id)

    def __iter__(self) -> Iterator[PriorityItem]:
        with self._lock:
            items = sorted(
                [item for item in self._heap if not item.removed]
            )
        yield from items

    def to_list(self) -> list[PriorityItem]:
        with self._lock:
            return sorted(
                [item for item in self._heap if not item.removed]
            )


class AsyncPriorityQueue:

    def __init__(self, maxsize: int = 0):
        self._heap: list[PriorityItem] = []
        self._lock = asyncio.Lock()
        self._not_empty = asyncio.Event()
        self._counter = itertools.count()
        self._task_map: dict[str, PriorityItem] = {}
        self._maxsize = maxsize
        self._size = 0

    async def push(self, priority: int, task_id: str, data: Any = None, timestamp: Optional[float] = None) -> PriorityItem:
        async with self._lock:
            if self._maxsize > 0 and self._size >= self._maxsize:
                raise Full(f"Queue is full (maxsize={self._maxsize})")
            ts = timestamp if timestamp is not None else time.monotonic()
            item = PriorityItem(
                priority=priority,
                timestamp=ts,
                sequence=next(self._counter),
                task_id=task_id,
                data=data,
            )
            heapq.heappush(self._heap, item)
            self._task_map[task_id] = item
            self._size += 1
            self._not_empty.set()
            return item

    async def pop(self) -> PriorityItem:
        while True:
            async with self._lock:
                while self._heap:
                    item = heapq.heappop(self._heap)
                    if not item.removed:
                        self._task_map.pop(item.task_id, None)
                        self._size -= 1
                        if self._size == 0:
                            self._not_empty.clear()
                        return item
                self._not_empty.clear()
            await self._not_empty.wait()

    async def pop_nowait(self) -> PriorityItem:
        async with self._lock:
            while self._heap:
                item = heapq.heappop(self._heap)
                if not item.removed:
                    self._task_map.pop(item.task_id, None)
                    self._size -= 1
                    if self._size == 0:
                        self._not_empty.clear()
                    return item
            raise Empty("Queue is empty")

    async def peek(self) -> PriorityItem:
        async with self._lock:
            while self._heap:
                if not self._heap[0].removed:
                    return self._heap[0]
                heapq.heappop(self._heap)
            raise Empty("Queue is empty")

    async def remove(self, task_id: str) -> bool:
        async with self._lock:
            item = self._task_map.pop(task_id, None)
            if item is None:
                return False
            item.removed = True
            self._size -= 1
            if self._size == 0:
                self._not_empty.clear()
            return True

    @property
    def size(self) -> int:
        return self._size

    async def clear(self) -> int:
        async with self._lock:
            count = self._size
            self._heap.clear()
            self._task_map.clear()
            self._size = 0
            self._not_empty.clear()
            return count

    def is_empty(self) -> bool:
        return self._size == 0

    async def contains(self, task_id: str) -> bool:
        async with self._lock:
            item = self._task_map.get(task_id)
            return item is not None and not item.removed

    def __len__(self) -> int:
        return self._size

    def __bool__(self) -> bool:
        return self._size > 0


class Empty(Exception):
    pass


class Full(Exception):
    pass
