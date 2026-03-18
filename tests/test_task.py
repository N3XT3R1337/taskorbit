import pytest

from taskorbit.task import Task, task


class TestTaskDecorator:

    def test_task_decorator_creates_task(self):
        @task(name="myapp.add")
        def add(x, y):
            return x + y

        assert isinstance(add, Task)
        assert add.name == "myapp.add"

    def test_task_name_auto_generated(self):
        @task()
        def multiply(x, y):
            return x * y

        assert multiply.name is not None
        assert len(multiply.name) > 0
        assert "multiply" in multiply.name

    def test_task_callable(self):
        @task(name="tests.subtract")
        def subtract(x, y):
            return x - y

        result = subtract(10, 3)
        assert result == 7


class TestTaskSignature:

    def test_task_signature(self):
        @task(name="tests.add")
        def add(x, y):
            return x + y

        sig = add.signature(args=(1, 2))
        assert sig is not None
        assert sig.args == (1, 2)
        assert sig.task_name == "tests.add"

    def test_task_immutable_signature(self):
        @task(name="tests.add")
        def add(x, y):
            return x + y

        sig = add.si(1, 2)
        assert sig.immutable is True

    def test_task_signature_with_kwargs(self):
        @task(name="tests.greet")
        def greet(name, greeting="Hello"):
            return f"{greeting}, {name}!"

        sig = greet.signature(args=("World",), kwargs={"greeting": "Hi"})
        assert sig.args == ("World",)
        assert sig.kwargs == {"greeting": "Hi"}


class TestTaskOptions:

    def test_task_bind(self):
        @task(name="tests.bound", bind=True)
        def bound_task(self):
            return self

        assert bound_task.bind is True

    def test_task_options_retry(self):
        @task(name="tests.retry_task", max_retries=5, default_retry_delay=10)
        def retry_task():
            pass

        assert retry_task.max_retries == 5
        assert retry_task.default_retry_delay == 10

    def test_task_options_rate_limit(self):
        @task(name="tests.limited", rate_limit="100/m")
        def limited_task():
            pass

        assert limited_task.rate_limit == "100/m"

    def test_task_options_queue(self):
        @task(name="tests.queued", queue="high-priority")
        def queued_task():
            pass

        assert queued_task.queue == "high-priority"

    def test_task_options_timeout(self):
        @task(name="tests.timed", soft_time_limit=30, time_limit=60)
        def timed_task():
            pass

        assert timed_task.soft_time_limit == 30
        assert timed_task.time_limit == 60

    def test_task_s_shortcut(self):
        @task(name="tests.shortcut")
        def shortcut_task(x):
            return x

        sig = shortcut_task.s(42)
        assert sig is not None
        assert 42 in sig.args
