import math
import random
import time
from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Callable, Optional, Tuple, Type


class BackoffStrategy(Enum):
    FIXED = "fixed"
    LINEAR = "linear"
    EXPONENTIAL = "exponential"
    FIBONACCI = "fibonacci"


class JitterMode(Enum):
    FULL = "full"
    EQUAL = "equal"
    DECORRELATED = "decorrelated"


@dataclass
class RetryPolicy:
    max_retries: int = 3
    backoff: BackoffStrategy = BackoffStrategy.EXPONENTIAL
    backoff_base: float = 1.0
    backoff_factor: float = 2.0
    backoff_max: float = 600.0
    jitter: bool = True
    jitter_mode: JitterMode = JitterMode.FULL
    retry_on: Tuple[Type[Exception], ...] = (Exception,)
    ignore_on: Tuple[Type[Exception], ...] = ()
    retry_predicate: Optional[Callable[[Exception], bool]] = None

    def should_retry(self, exception: Exception, attempt: int) -> bool:
        if attempt >= self.max_retries:
            return False
        if isinstance(exception, self.ignore_on):
            return False
        if not isinstance(exception, self.retry_on):
            return False
        if self.retry_predicate is not None:
            return self.retry_predicate(exception)
        return True

    def get_delay(self, attempt: int, last_delay: Optional[float] = None) -> float:
        raw = compute_backoff(
            attempt=attempt,
            strategy=self.backoff,
            base=self.backoff_base,
            factor=self.backoff_factor,
            last_delay=last_delay,
        )
        delay = min(raw, self.backoff_max)
        if self.jitter:
            delay = apply_jitter(delay, self.jitter_mode, self.backoff_base)
        return max(0.0, delay)


@dataclass
class RetryState:
    policy: RetryPolicy
    attempt: int = 0
    total_delay: float = 0.0
    last_delay: float = 0.0
    last_exception: Optional[Exception] = None
    started_at: float = field(default_factory=time.monotonic)
    attempt_timestamps: list[float] = field(default_factory=list)

    @property
    def is_exhausted(self) -> bool:
        return self.attempt >= self.policy.max_retries

    @property
    def remaining_retries(self) -> int:
        return max(0, self.policy.max_retries - self.attempt)

    @property
    def elapsed(self) -> float:
        return time.monotonic() - self.started_at

    def record_attempt(self, exception: Exception) -> None:
        self.attempt += 1
        self.last_exception = exception
        self.attempt_timestamps.append(time.monotonic())

    def next_delay(self) -> float:
        delay = self.policy.get_delay(self.attempt, self.last_delay)
        self.last_delay = delay
        self.total_delay += delay
        return delay

    def should_retry(self, exception: Exception) -> bool:
        return self.policy.should_retry(exception, self.attempt)

    def reset(self) -> None:
        self.attempt = 0
        self.total_delay = 0.0
        self.last_delay = 0.0
        self.last_exception = None
        self.started_at = time.monotonic()
        self.attempt_timestamps.clear()


class ExponentialBackoff:

    def __init__(
        self,
        base: float = 1.0,
        factor: float = 2.0,
        max_delay: float = 600.0,
        jitter: bool = True,
        jitter_mode: JitterMode = JitterMode.FULL,
    ):
        self.base = base
        self.factor = factor
        self.max_delay = max_delay
        self.jitter = jitter
        self.jitter_mode = jitter_mode
        self._attempt = 0
        self._last_delay = base

    def __iter__(self):
        return self

    def __next__(self) -> float:
        delay = self.compute(self._attempt)
        self._attempt += 1
        return delay

    def compute(self, attempt: int) -> float:
        raw = self.base * (self.factor ** attempt)
        delay = min(raw, self.max_delay)
        if self.jitter:
            delay = apply_jitter(delay, self.jitter_mode, self.base)
        return max(0.0, delay)

    def reset(self) -> None:
        self._attempt = 0
        self._last_delay = self.base


def compute_backoff(
    attempt: int,
    strategy: BackoffStrategy = BackoffStrategy.EXPONENTIAL,
    base: float = 1.0,
    factor: float = 2.0,
    last_delay: Optional[float] = None,
) -> float:
    if strategy == BackoffStrategy.FIXED:
        return base

    if strategy == BackoffStrategy.LINEAR:
        return base + (base * attempt)

    if strategy == BackoffStrategy.EXPONENTIAL:
        return base * (factor ** attempt)

    if strategy == BackoffStrategy.FIBONACCI:
        return base * _fibonacci(attempt + 2)

    return base


def _fibonacci(n: int) -> int:
    if n <= 0:
        return 0
    if n == 1:
        return 1
    a, b = 0, 1
    for _ in range(2, n + 1):
        a, b = b, a + b
    return b


def apply_jitter(delay: float, mode: JitterMode, base: float = 1.0) -> float:
    if mode == JitterMode.FULL:
        return random.uniform(0, delay)

    if mode == JitterMode.EQUAL:
        half = delay / 2
        return half + random.uniform(0, half)

    if mode == JitterMode.DECORRELATED:
        return random.uniform(base, delay * 3)

    return delay


def should_retry(
    exception: Exception,
    attempt: int,
    max_retries: int = 3,
    retry_on: Tuple[Type[Exception], ...] = (Exception,),
    ignore_on: Tuple[Type[Exception], ...] = (),
) -> bool:
    if attempt >= max_retries:
        return False
    if isinstance(exception, ignore_on):
        return False
    return isinstance(exception, retry_on)


def get_retry_delay(
    attempt: int,
    strategy: BackoffStrategy = BackoffStrategy.EXPONENTIAL,
    base: float = 1.0,
    factor: float = 2.0,
    max_delay: float = 600.0,
    jitter: bool = True,
    jitter_mode: JitterMode = JitterMode.FULL,
) -> float:
    raw = compute_backoff(attempt, strategy, base, factor)
    delay = min(raw, max_delay)
    if jitter:
        delay = apply_jitter(delay, jitter_mode, base)
    return max(0.0, delay)


@dataclass
class RetryContext:
    task_id: str
    task_name: str
    state: RetryState
    original_args: tuple = ()
    original_kwargs: dict = field(default_factory=dict)

    @property
    def should_retry(self) -> bool:
        if self.state.last_exception is None:
            return False
        return self.state.should_retry(self.state.last_exception)

    @property
    def next_delay(self) -> float:
        return self.state.next_delay()

    def as_dict(self) -> dict:
        return {
            "task_id": self.task_id,
            "task_name": self.task_name,
            "attempt": self.state.attempt,
            "max_retries": self.state.policy.max_retries,
            "total_delay": self.state.total_delay,
            "last_delay": self.state.last_delay,
        }
