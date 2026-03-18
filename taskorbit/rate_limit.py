import asyncio
import collections
import threading
import time
from dataclasses import dataclass, field
from typing import Optional


class TokenBucket:

    def __init__(self, rate: float, capacity: float):
        self._rate = rate
        self._capacity = capacity
        self._tokens = capacity
        self._last_refill = time.monotonic()
        self._lock = threading.Lock()

    def _refill(self) -> None:
        now = time.monotonic()
        elapsed = now - self._last_refill
        self._tokens = min(self._capacity, self._tokens + elapsed * self._rate)
        self._last_refill = now

    def acquire(self, tokens: float = 1.0) -> float:
        with self._lock:
            self._refill()
            if self._tokens >= tokens:
                self._tokens -= tokens
                return 0.0
            deficit = tokens - self._tokens
            wait_time = deficit / self._rate
            return wait_time

    def try_acquire(self, tokens: float = 1.0) -> bool:
        with self._lock:
            self._refill()
            if self._tokens >= tokens:
                self._tokens -= tokens
                return True
            return False

    def wait_for_token(self, tokens: float = 1.0, timeout: Optional[float] = None) -> bool:
        deadline = None
        if timeout is not None:
            deadline = time.monotonic() + timeout
        while True:
            wait_time = self.acquire(tokens)
            if wait_time == 0.0:
                return True
            if deadline is not None:
                remaining = deadline - time.monotonic()
                if remaining <= 0 or wait_time > remaining:
                    return False
            time.sleep(min(wait_time, 0.1))

    @property
    def rate(self) -> float:
        return self._rate

    @property
    def capacity(self) -> float:
        return self._capacity

    @property
    def available_tokens(self) -> float:
        with self._lock:
            self._refill()
            return self._tokens

    def get_rate(self) -> float:
        return self._rate

    def set_rate(self, rate: float) -> None:
        with self._lock:
            self._refill()
            self._rate = rate

    def reset(self) -> None:
        with self._lock:
            self._tokens = self._capacity
            self._last_refill = time.monotonic()


class AsyncTokenBucket:

    def __init__(self, rate: float, capacity: float):
        self._rate = rate
        self._capacity = capacity
        self._tokens = capacity
        self._last_refill = time.monotonic()
        self._lock = asyncio.Lock()

    def _refill(self) -> None:
        now = time.monotonic()
        elapsed = now - self._last_refill
        self._tokens = min(self._capacity, self._tokens + elapsed * self._rate)
        self._last_refill = now

    async def acquire(self, tokens: float = 1.0) -> float:
        async with self._lock:
            self._refill()
            if self._tokens >= tokens:
                self._tokens -= tokens
                return 0.0
            deficit = tokens - self._tokens
            wait_time = deficit / self._rate
            return wait_time

    async def try_acquire(self, tokens: float = 1.0) -> bool:
        async with self._lock:
            self._refill()
            if self._tokens >= tokens:
                self._tokens -= tokens
                return True
            return False

    async def wait_for_token(self, tokens: float = 1.0, timeout: Optional[float] = None) -> bool:
        deadline = None
        if timeout is not None:
            deadline = time.monotonic() + timeout
        while True:
            wait_time = await self.acquire(tokens)
            if wait_time == 0.0:
                return True
            if deadline is not None:
                remaining = deadline - time.monotonic()
                if remaining <= 0 or wait_time > remaining:
                    return False
            await asyncio.sleep(min(wait_time, 0.1))

    @property
    def available_tokens(self) -> float:
        self._refill()
        return self._tokens

    def get_rate(self) -> float:
        return self._rate

    def set_rate(self, rate: float) -> None:
        self._refill()
        self._rate = rate

    def reset(self) -> None:
        self._tokens = self._capacity
        self._last_refill = time.monotonic()


class RateLimiter:

    def __init__(self, default_rate: float = 10.0, default_capacity: float = 10.0):
        self._default_rate = default_rate
        self._default_capacity = default_capacity
        self._buckets: dict[str, TokenBucket] = {}
        self._lock = threading.Lock()

    def get_bucket(self, key: str) -> TokenBucket:
        with self._lock:
            if key not in self._buckets:
                self._buckets[key] = TokenBucket(self._default_rate, self._default_capacity)
            return self._buckets[key]

    def configure(self, key: str, rate: float, capacity: Optional[float] = None) -> TokenBucket:
        with self._lock:
            cap = capacity if capacity is not None else rate
            bucket = TokenBucket(rate, cap)
            self._buckets[key] = bucket
            return bucket

    def acquire(self, key: str, tokens: float = 1.0) -> float:
        return self.get_bucket(key).acquire(tokens)

    def try_acquire(self, key: str, tokens: float = 1.0) -> bool:
        return self.get_bucket(key).try_acquire(tokens)

    def remove(self, key: str) -> None:
        with self._lock:
            self._buckets.pop(key, None)

    def reset(self, key: Optional[str] = None) -> None:
        with self._lock:
            if key is not None:
                bucket = self._buckets.get(key)
                if bucket:
                    bucket.reset()
            else:
                for bucket in self._buckets.values():
                    bucket.reset()

    def keys(self) -> list[str]:
        with self._lock:
            return list(self._buckets.keys())


class GlobalRateLimiter:

    def __init__(self, rate: float, capacity: float):
        self._bucket = TokenBucket(rate, capacity)

    def acquire(self, tokens: float = 1.0) -> float:
        return self._bucket.acquire(tokens)

    def try_acquire(self, tokens: float = 1.0) -> bool:
        return self._bucket.try_acquire(tokens)

    def wait_for_token(self, tokens: float = 1.0, timeout: Optional[float] = None) -> bool:
        return self._bucket.wait_for_token(tokens, timeout)

    def get_rate(self) -> float:
        return self._bucket.get_rate()

    def set_rate(self, rate: float) -> None:
        self._bucket.set_rate(rate)

    def reset(self) -> None:
        self._bucket.reset()


class PerWorkerRateLimiter:

    def __init__(self, rate_per_worker: float, capacity_per_worker: float):
        self._rate = rate_per_worker
        self._capacity = capacity_per_worker
        self._workers: dict[str, TokenBucket] = {}
        self._lock = threading.Lock()

    def get_bucket(self, worker_id: str) -> TokenBucket:
        with self._lock:
            if worker_id not in self._workers:
                self._workers[worker_id] = TokenBucket(self._rate, self._capacity)
            return self._workers[worker_id]

    def acquire(self, worker_id: str, tokens: float = 1.0) -> float:
        return self.get_bucket(worker_id).acquire(tokens)

    def try_acquire(self, worker_id: str, tokens: float = 1.0) -> bool:
        return self.get_bucket(worker_id).try_acquire(tokens)

    def remove_worker(self, worker_id: str) -> None:
        with self._lock:
            self._workers.pop(worker_id, None)

    def reset(self) -> None:
        with self._lock:
            for bucket in self._workers.values():
                bucket.reset()

    @property
    def worker_count(self) -> int:
        return len(self._workers)


class SlidingWindowCounter:

    def __init__(self, rate: float, window_size: float = 1.0):
        self._rate = rate
        self._window_size = window_size
        self._timestamps: collections.deque = collections.deque()
        self._lock = threading.Lock()

    def _cleanup(self, now: float) -> None:
        cutoff = now - self._window_size
        while self._timestamps and self._timestamps[0] < cutoff:
            self._timestamps.popleft()

    def try_acquire(self, tokens: float = 1.0) -> bool:
        with self._lock:
            now = time.monotonic()
            self._cleanup(now)
            if len(self._timestamps) + tokens <= self._rate:
                for _ in range(int(tokens)):
                    self._timestamps.append(now)
                return True
            return False

    def acquire(self, tokens: float = 1.0) -> float:
        with self._lock:
            now = time.monotonic()
            self._cleanup(now)
            if len(self._timestamps) + tokens <= self._rate:
                for _ in range(int(tokens)):
                    self._timestamps.append(now)
                return 0.0
            if self._timestamps:
                oldest = self._timestamps[0]
                wait = oldest + self._window_size - now
                return max(0.0, wait)
            return self._window_size

    @property
    def current_count(self) -> int:
        with self._lock:
            self._cleanup(time.monotonic())
            return len(self._timestamps)

    def get_rate(self) -> float:
        return self._rate

    def set_rate(self, rate: float) -> None:
        with self._lock:
            self._rate = rate

    def reset(self) -> None:
        with self._lock:
            self._timestamps.clear()


class LeakyBucket:

    def __init__(self, rate: float, capacity: float):
        self._rate = rate
        self._capacity = capacity
        self._water: float = 0.0
        self._last_leak = time.monotonic()
        self._lock = threading.Lock()

    def _leak(self) -> None:
        now = time.monotonic()
        elapsed = now - self._last_leak
        self._water = max(0.0, self._water - elapsed * self._rate)
        self._last_leak = now

    def try_acquire(self, tokens: float = 1.0) -> bool:
        with self._lock:
            self._leak()
            if self._water + tokens <= self._capacity:
                self._water += tokens
                return True
            return False

    def acquire(self, tokens: float = 1.0) -> float:
        with self._lock:
            self._leak()
            if self._water + tokens <= self._capacity:
                self._water += tokens
                return 0.0
            overflow = (self._water + tokens) - self._capacity
            wait_time = overflow / self._rate
            return wait_time

    def wait_for_token(self, tokens: float = 1.0, timeout: Optional[float] = None) -> bool:
        deadline = None
        if timeout is not None:
            deadline = time.monotonic() + timeout
        while True:
            wait_time = self.acquire(tokens)
            if wait_time == 0.0:
                return True
            if deadline is not None:
                remaining = deadline - time.monotonic()
                if remaining <= 0 or wait_time > remaining:
                    return False
            time.sleep(min(wait_time, 0.1))

    @property
    def current_level(self) -> float:
        with self._lock:
            self._leak()
            return self._water

    def get_rate(self) -> float:
        return self._rate

    def set_rate(self, rate: float) -> None:
        with self._lock:
            self._leak()
            self._rate = rate

    def reset(self) -> None:
        with self._lock:
            self._water = 0.0
            self._last_leak = time.monotonic()
