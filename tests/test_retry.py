import pytest

from taskorbit.retry import (
    RetryPolicy,
    ExponentialBackoff,
    BackoffStrategy,
    compute_backoff,
    should_retry,
)


class TestExponentialBackoff:

    def test_exponential_backoff_values(self):
        backoff = ExponentialBackoff(base=1.0, factor=2.0, max_delay=60.0, jitter=False)
        delays = [backoff.compute(attempt) for attempt in range(6)]
        assert delays[0] == pytest.approx(1.0)
        assert delays[1] == pytest.approx(2.0)
        assert delays[2] == pytest.approx(4.0)
        assert delays[3] == pytest.approx(8.0)
        assert delays[4] == pytest.approx(16.0)
        assert delays[5] == pytest.approx(32.0)

    def test_exponential_backoff_max_cap(self):
        backoff = ExponentialBackoff(base=1.0, factor=2.0, max_delay=10.0, jitter=False)
        delay = backoff.compute(10)
        assert delay <= 10.0

    def test_backoff_with_jitter_bounded(self):
        backoff = ExponentialBackoff(base=1.0, factor=2.0, max_delay=60.0, jitter=True)
        for attempt in range(10):
            delay = backoff.compute(attempt)
            expected_max = min(1.0 * (2.0 ** attempt), 60.0)
            assert 0 <= delay <= expected_max * 2

    def test_backoff_no_jitter_deterministic(self):
        backoff = ExponentialBackoff(base=2.0, factor=2.0, max_delay=1000.0, jitter=False)
        delay_a = backoff.compute(3)
        delay_b = backoff.compute(3)
        assert delay_a == delay_b


class TestComputeBackoff:

    def test_compute_backoff_exponential(self):
        delay = compute_backoff(attempt=3, strategy=BackoffStrategy.EXPONENTIAL, base=1.0, factor=2.0)
        assert delay > 0

    def test_compute_backoff_linear(self):
        delay = compute_backoff(attempt=3, strategy=BackoffStrategy.LINEAR, base=1.0, factor=2.0)
        assert delay > 0

    def test_compute_backoff_fibonacci(self):
        delay = compute_backoff(attempt=5, strategy=BackoffStrategy.FIBONACCI, base=1.0)
        assert delay > 0

    def test_compute_backoff_fixed(self):
        delay = compute_backoff(attempt=5, strategy=BackoffStrategy.FIXED, base=5.0)
        assert delay == pytest.approx(5.0)


class TestRetryPolicy:

    def test_should_retry_true(self):
        policy = RetryPolicy(max_retries=3)
        assert policy.should_retry(ValueError("test"), attempt=0) is True
        assert policy.should_retry(ValueError("test"), attempt=1) is True
        assert policy.should_retry(ValueError("test"), attempt=2) is True

    def test_should_retry_false_max_reached(self):
        policy = RetryPolicy(max_retries=3)
        assert policy.should_retry(ValueError("test"), attempt=3) is False
        assert policy.should_retry(ValueError("test"), attempt=4) is False

    def test_should_retry_zero_retries(self):
        policy = RetryPolicy(max_retries=0)
        assert policy.should_retry(ValueError("test"), attempt=0) is False

    def test_retry_policy_with_exceptions(self):
        policy = RetryPolicy(
            max_retries=3,
            retry_on=(ValueError, TypeError),
        )
        assert policy.should_retry(ValueError("test"), attempt=0) is True
        assert policy.should_retry(TypeError("test"), attempt=0) is True
        assert policy.should_retry(RuntimeError("test"), attempt=0) is False

    def test_retry_policy_get_delay(self):
        policy = RetryPolicy(
            max_retries=5,
            backoff=BackoffStrategy.EXPONENTIAL,
            backoff_base=1.0,
            backoff_factor=2.0,
            jitter=False,
        )
        delay = policy.get_delay(attempt=3)
        assert delay > 0


class TestShouldRetryFunction:

    def test_should_retry_basic(self):
        assert should_retry(ValueError("test"), attempt=0, max_retries=3) is True

    def test_should_retry_max_reached(self):
        assert should_retry(ValueError("test"), attempt=3, max_retries=3) is False

    def test_should_retry_with_retry_on(self):
        assert should_retry(
            ValueError("test"), attempt=0, max_retries=3, retry_on=(ValueError,)
        ) is True
        assert should_retry(
            RuntimeError("test"), attempt=0, max_retries=3, retry_on=(ValueError,)
        ) is False

    def test_should_retry_with_ignore_on(self):
        assert should_retry(
            KeyboardInterrupt(), attempt=0, max_retries=3, ignore_on=(KeyboardInterrupt,)
        ) is False


class TestBackoffStrategy:

    def test_fibonacci_backoff_increasing(self):
        fib_values = []
        for i in range(7):
            delay = compute_backoff(attempt=i, strategy=BackoffStrategy.FIBONACCI, base=1.0)
            fib_values.append(delay)
        for i in range(2, len(fib_values)):
            assert fib_values[i] >= fib_values[i - 1]

    def test_linear_backoff_increasing(self):
        delays = []
        for i in range(5):
            delay = compute_backoff(attempt=i, strategy=BackoffStrategy.LINEAR, base=2.0, factor=3.0)
            delays.append(delay)
        for i in range(1, len(delays)):
            assert delays[i] >= delays[i - 1]

    def test_backoff_strategy_enum(self):
        assert BackoffStrategy.EXPONENTIAL is not None
        assert BackoffStrategy.LINEAR is not None
        assert BackoffStrategy.FIBONACCI is not None
        assert BackoffStrategy.FIXED is not None
