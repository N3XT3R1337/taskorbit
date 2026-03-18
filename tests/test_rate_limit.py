import asyncio
import time

import pytest

from taskorbit.rate_limit import (
    TokenBucket,
    RateLimiter,
    AsyncTokenBucket,
    SlidingWindowCounter,
    LeakyBucket,
)


class TestTokenBucket:

    def test_token_bucket_acquire(self):
        bucket = TokenBucket(rate=10.0, capacity=10)
        assert bucket.try_acquire() is True
        assert bucket.try_acquire(5) is True

    def test_token_bucket_exhaustion(self):
        bucket = TokenBucket(rate=1.0, capacity=3)
        assert bucket.try_acquire() is True
        assert bucket.try_acquire() is True
        assert bucket.try_acquire() is True
        assert bucket.try_acquire() is False

    def test_token_bucket_refill(self):
        bucket = TokenBucket(rate=1000.0, capacity=5)
        for _ in range(5):
            bucket.try_acquire()

        time.sleep(0.05)
        assert bucket.try_acquire() is True

    def test_token_bucket_capacity(self):
        bucket = TokenBucket(rate=100.0, capacity=5)
        assert bucket.try_acquire(5) is True
        assert bucket.try_acquire() is False

    def test_token_bucket_partial_acquire(self):
        bucket = TokenBucket(rate=10.0, capacity=3)
        assert bucket.try_acquire(2) is True
        assert bucket.try_acquire(2) is False
        assert bucket.try_acquire(1) is True

    def test_token_bucket_zero_tokens(self):
        bucket = TokenBucket(rate=10.0, capacity=10)
        assert bucket.try_acquire(0) is True


class TestAsyncTokenBucket:

    @pytest.mark.asyncio
    async def test_async_token_bucket_acquire(self):
        bucket = AsyncTokenBucket(rate=10.0, capacity=10)
        result = await bucket.try_acquire()
        assert result is True

    @pytest.mark.asyncio
    async def test_async_token_bucket_exhaustion(self):
        bucket = AsyncTokenBucket(rate=1.0, capacity=2)
        assert await bucket.try_acquire() is True
        assert await bucket.try_acquire() is True
        assert await bucket.try_acquire() is False


class TestRateLimiter:

    def test_rate_limiter_per_task(self):
        limiter = RateLimiter()
        limiter.configure("task.add", rate=5.0, capacity=5)
        limiter.configure("task.multiply", rate=10.0, capacity=10)

        for _ in range(5):
            assert limiter.try_acquire("task.add") is True
        assert limiter.try_acquire("task.add") is False
        assert limiter.try_acquire("task.multiply") is True

    def test_rate_limiter_unknown_task(self):
        limiter = RateLimiter()
        result = limiter.try_acquire("unknown.task")
        assert result is True

    def test_rate_limiter_configure_update(self):
        limiter = RateLimiter()
        limiter.configure("task.x", rate=1.0, capacity=1)
        assert limiter.try_acquire("task.x") is True
        assert limiter.try_acquire("task.x") is False


class TestSlidingWindowCounter:

    def test_sliding_window_counter(self):
        counter = SlidingWindowCounter(rate=5.0, window_size=1.0)
        for _ in range(5):
            assert counter.try_acquire() is True
        assert counter.try_acquire() is False

    def test_sliding_window_counter_resets(self):
        counter = SlidingWindowCounter(rate=2.0, window_size=0.01)
        assert counter.try_acquire() is True
        assert counter.try_acquire() is True
        assert counter.try_acquire() is False

        time.sleep(0.02)
        assert counter.try_acquire() is True

    def test_sliding_window_counter_count(self):
        counter = SlidingWindowCounter(rate=10.0, window_size=1.0)
        for _ in range(3):
            counter.try_acquire()
        assert counter.current_count == 3


class TestLeakyBucket:

    def test_leaky_bucket_basic(self):
        bucket = LeakyBucket(rate=10.0, capacity=5)
        assert bucket.try_acquire() is True

    def test_leaky_bucket_overflow(self):
        bucket = LeakyBucket(rate=1.0, capacity=3)
        assert bucket.try_acquire() is True
        assert bucket.try_acquire() is True
        assert bucket.try_acquire() is True
        assert bucket.try_acquire() is False

    def test_leaky_bucket_drains(self):
        bucket = LeakyBucket(rate=1000.0, capacity=3)
        for _ in range(3):
            bucket.try_acquire()
        time.sleep(0.01)
        assert bucket.try_acquire() is True
