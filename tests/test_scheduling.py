import time
from datetime import datetime

import pytest

from taskorbit.scheduling.cron import CronField, CronExpression, CronParser
from taskorbit.scheduling.periodic import PeriodicTask
from taskorbit.scheduling.delayed import DelayedTaskScheduler


class TestCronParser:

    def test_cron_parse_every_minute(self):
        expr = CronParser.parse("* * * * *")
        assert isinstance(expr, CronExpression)
        now = datetime.now()
        assert expr.matches(now.replace(second=0, microsecond=0))

    def test_cron_parse_specific_time(self):
        expr = CronParser.parse("30 8 * * *")
        assert isinstance(expr, CronExpression)
        dt = datetime(2024, 6, 15, 8, 30, 0)
        assert expr.matches(dt)

    def test_cron_parse_range(self):
        expr = CronParser.parse("0 9-17 * * *")
        assert isinstance(expr, CronExpression)
        dt_in = datetime(2024, 6, 15, 12, 0, 0)
        dt_out = datetime(2024, 6, 15, 20, 0, 0)
        assert expr.matches(dt_in)
        assert not expr.matches(dt_out)

    def test_cron_parse_step(self):
        expr = CronParser.parse("*/15 * * * *")
        assert isinstance(expr, CronExpression)
        assert expr.matches(datetime(2024, 1, 1, 0, 0))
        assert expr.matches(datetime(2024, 1, 1, 0, 15))
        assert expr.matches(datetime(2024, 1, 1, 0, 30))
        assert not expr.matches(datetime(2024, 1, 1, 0, 7))

    def test_cron_parse_list(self):
        expr = CronParser.parse("0,15,30,45 * * * *")
        assert isinstance(expr, CronExpression)
        assert expr.matches(datetime(2024, 1, 1, 0, 0))
        assert expr.matches(datetime(2024, 1, 1, 0, 15))
        assert not expr.matches(datetime(2024, 1, 1, 0, 10))


class TestCronNextRun:

    def test_cron_next_run(self):
        expr = CronParser.parse("0 12 * * *")
        now = datetime(2024, 6, 15, 10, 0, 0)
        next_run = expr.next_run(now)
        assert next_run is not None
        assert next_run.hour == 12
        assert next_run.minute == 0

    def test_cron_next_run_past_time(self):
        expr = CronParser.parse("0 8 * * *")
        now = datetime(2024, 6, 15, 10, 0, 0)
        next_run = expr.next_run(now)
        assert next_run is not None
        assert next_run.day == 16

    def test_cron_next_run_minute_step(self):
        expr = CronParser.parse("*/5 * * * *")
        now = datetime(2024, 6, 15, 10, 3, 0)
        next_run = expr.next_run(now)
        assert next_run is not None
        assert next_run.minute == 5


class TestCronShortcuts:

    def test_cron_shortcuts_daily(self):
        expr = CronParser.parse("@daily")
        assert isinstance(expr, CronExpression)

    def test_cron_shortcuts_hourly(self):
        expr = CronParser.parse("@hourly")
        assert isinstance(expr, CronExpression)

    def test_cron_shortcuts_weekly(self):
        expr = CronParser.parse("@weekly")
        assert isinstance(expr, CronExpression)


class TestCronField:

    def test_cron_field_wildcard(self):
        field = CronField("*", 0, 59)
        assert field.matches(0)
        assert field.matches(30)
        assert field.matches(59)

    def test_cron_field_specific(self):
        field = CronField("5", 0, 59)
        assert field.matches(5)
        assert not field.matches(6)

    def test_cron_field_range(self):
        field = CronField("1-5", 0, 59)
        for i in range(1, 6):
            assert field.matches(i)
        assert not field.matches(0)
        assert not field.matches(6)

    def test_cron_field_step(self):
        field = CronField("*/10", 0, 59)
        assert field.matches(0)
        assert field.matches(10)
        assert field.matches(20)
        assert not field.matches(5)


class TestPeriodicTask:

    def test_periodic_task_creation(self):
        pt = PeriodicTask(
            name="cleanup",
            task_name="tasks.cleanup",
            schedule=60.0,
        )
        assert pt.name == "cleanup"
        assert pt.task_name == "tasks.cleanup"
        assert pt.schedule == 60.0

    def test_periodic_task_is_due(self):
        pt = PeriodicTask(
            name="poll",
            task_name="tasks.poll",
            schedule=0.01,
        )
        time.sleep(0.02)
        assert pt.is_due() is True

    def test_periodic_task_not_due(self):
        pt = PeriodicTask(
            name="slow",
            task_name="tasks.slow",
            schedule=3600.0,
        )
        pt.record_run()
        assert pt.is_due() is False


class TestDelayedTaskScheduler:

    @pytest.mark.asyncio
    async def test_delayed_task_scheduling(self):
        scheduler = DelayedTaskScheduler()
        now = time.time()
        await scheduler.schedule(
            task_id="delayed-1",
            eta=now - 1,
            queue="default",
        )
        ready = await scheduler.tick()
        assert len(ready) >= 1

    @pytest.mark.asyncio
    async def test_delayed_task_not_ready(self):
        scheduler = DelayedTaskScheduler()
        await scheduler.schedule(
            task_id="delayed-2",
            eta=time.time() + 3600,
            queue="default",
        )
        ready = await scheduler.tick()
        assert len(ready) == 0

    @pytest.mark.asyncio
    async def test_delayed_task_cancel(self):
        scheduler = DelayedTaskScheduler()
        await scheduler.schedule(
            task_id="cancel-1",
            eta=time.time() - 1,
            queue="default",
        )
        cancelled = await scheduler.cancel("cancel-1")
        assert cancelled is True
        ready = await scheduler.tick()
        assert len(ready) == 0
