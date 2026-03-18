from __future__ import annotations

import calendar
import re
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Dict, List, Optional, Set, Tuple, Union


MONTH_NAMES: Dict[str, int] = {
    "jan": 1, "feb": 2, "mar": 3, "apr": 4, "may": 5, "jun": 6,
    "jul": 7, "aug": 8, "sep": 9, "oct": 10, "nov": 11, "dec": 12,
}

DAY_NAMES: Dict[str, int] = {
    "sun": 0, "mon": 1, "tue": 2, "wed": 3, "thu": 4, "fri": 5, "sat": 6,
}

SHORTCUTS: Dict[str, str] = {
    "@yearly": "0 0 1 1 *",
    "@annually": "0 0 1 1 *",
    "@monthly": "0 0 1 * *",
    "@weekly": "0 0 * * 0",
    "@daily": "0 0 * * *",
    "@midnight": "0 0 * * *",
    "@hourly": "0 * * * *",
}


class CronField:

    def __init__(
        self,
        expression: str,
        min_val: int,
        max_val: int,
        names: Optional[Dict[str, int]] = None,
    ) -> None:
        self._expression = expression
        self._min_val = min_val
        self._max_val = max_val
        self._names = names or {}
        self._values: Set[int] = set()
        self._has_last = False
        self._has_weekday = False
        self._nth_weekday: Optional[Tuple[int, int]] = None
        self._parse()

    @property
    def values(self) -> Set[int]:
        return self._values

    @property
    def has_last(self) -> bool:
        return self._has_last

    @property
    def has_weekday(self) -> bool:
        return self._has_weekday

    @property
    def nth_weekday(self) -> Optional[Tuple[int, int]]:
        return self._nth_weekday

    def _replace_names(self, expr: str) -> str:
        result = expr.lower()
        for name, val in self._names.items():
            result = result.replace(name, str(val))
        return result

    def _parse(self) -> None:
        expr = self._expression.strip()
        if not expr:
            raise ValueError("Empty cron field")

        expr = self._replace_names(expr)

        if expr == "l":
            self._has_last = True
            return

        if "l" in expr and not self._has_last:
            self._has_last = True
            base = expr.replace("l", "").strip()
            if base:
                try:
                    self._values.add(int(base))
                except ValueError:
                    pass
            return

        if "w" in expr:
            self._has_weekday = True
            base = expr.replace("w", "").strip()
            if base:
                try:
                    self._values.add(int(base))
                except ValueError:
                    pass
            return

        if "#" in expr:
            parts = expr.split("#")
            if len(parts) == 2:
                try:
                    dow = int(parts[0])
                    nth = int(parts[1])
                    self._nth_weekday = (dow, nth)
                    self._values.add(dow)
                    return
                except ValueError:
                    raise ValueError(f"Invalid nth weekday expression: {expr}")

        parts = expr.split(",")
        for part in parts:
            part = part.strip()
            if not part:
                continue
            self._parse_part(part)

    def _parse_part(self, part: str) -> None:
        if "/" in part:
            range_part, step_str = part.split("/", 1)
            try:
                step = int(step_str)
            except ValueError:
                raise ValueError(f"Invalid step value: {step_str}")
            if step <= 0:
                raise ValueError(f"Step must be positive: {step}")
            if range_part == "*":
                start = self._min_val
                end = self._max_val
            elif "-" in range_part:
                s, e = range_part.split("-", 1)
                start = int(s)
                end = int(e)
            else:
                start = int(range_part)
                end = self._max_val
            for val in range(start, end + 1, step):
                if self._min_val <= val <= self._max_val:
                    self._values.add(val)
        elif "-" in part:
            s, e = part.split("-", 1)
            start = int(s)
            end = int(e)
            if start > end:
                for val in range(start, self._max_val + 1):
                    self._values.add(val)
                for val in range(self._min_val, end + 1):
                    self._values.add(val)
            else:
                for val in range(start, end + 1):
                    if self._min_val <= val <= self._max_val:
                        self._values.add(val)
        elif part == "*":
            self._values = set(range(self._min_val, self._max_val + 1))
        else:
            try:
                val = int(part)
                if self._min_val <= val <= self._max_val:
                    self._values.add(val)
                else:
                    raise ValueError(
                        f"Value {val} out of range [{self._min_val}-{self._max_val}]"
                    )
            except ValueError:
                raise ValueError(f"Invalid cron field value: {part}")

    def matches(self, value: int) -> bool:
        if self._has_last or self._has_weekday or self._nth_weekday:
            return True
        return value in self._values

    def describe(self) -> str:
        if self._expression == "*":
            return "every"
        return self._expression


class CronExpression:

    def __init__(
        self,
        minute: CronField,
        hour: CronField,
        day_of_month: CronField,
        month: CronField,
        day_of_week: CronField,
        second: Optional[CronField] = None,
    ) -> None:
        self.minute = minute
        self.hour = hour
        self.day_of_month = day_of_month
        self.month = month
        self.day_of_week = day_of_week
        self.second = second
        self._expression = ""

    @property
    def expression(self) -> str:
        return self._expression

    def matches(self, dt: datetime) -> bool:
        if self.second and dt.second not in self.second.values:
            return False
        if not self.second and dt.second != 0:
            return False
        if dt.minute not in self.minute.values and not self.minute.has_last:
            return False
        if dt.hour not in self.hour.values and not self.hour.has_last:
            return False
        if dt.month not in self.month.values:
            return False
        dom_match = self._matches_dom(dt)
        dow_match = self._matches_dow(dt)
        dom_restricted = self.day_of_month._expression != "*"
        dow_restricted = self.day_of_week._expression != "*"
        if dom_restricted and dow_restricted:
            return dom_match or dow_match
        elif dom_restricted:
            return dom_match
        elif dow_restricted:
            return dow_match
        return True

    def _matches_dom(self, dt: datetime) -> bool:
        if self.day_of_month.has_last:
            last_day = calendar.monthrange(dt.year, dt.month)[1]
            if self.day_of_month.values:
                offset = max(self.day_of_month.values)
                return dt.day == last_day - offset
            return dt.day == last_day
        if self.day_of_month.has_weekday:
            if self.day_of_month.values:
                target_day = max(self.day_of_month.values)
                last_day = calendar.monthrange(dt.year, dt.month)[1]
                target_day = min(target_day, last_day)
                candidate = datetime(dt.year, dt.month, target_day)
                if candidate.weekday() == 5:
                    if target_day > 1:
                        target_day -= 1
                    else:
                        target_day += 2
                elif candidate.weekday() == 6:
                    if target_day < last_day:
                        target_day += 1
                    else:
                        target_day -= 2
                return dt.day == target_day
        return dt.day in self.day_of_month.values

    def _matches_dow(self, dt: datetime) -> bool:
        dow = dt.isoweekday() % 7
        if self.day_of_week.nth_weekday:
            target_dow, nth = self.day_of_week.nth_weekday
            if dow != target_dow:
                return False
            day_count = 0
            for d in range(1, dt.day + 1):
                check_dt = datetime(dt.year, dt.month, d)
                if check_dt.isoweekday() % 7 == target_dow:
                    day_count += 1
            return day_count == nth
        if self.day_of_week.has_last:
            if self.day_of_week.values:
                target_dow = max(self.day_of_week.values)
                if dow != target_dow:
                    return False
                last_day = calendar.monthrange(dt.year, dt.month)[1]
                return dt.day + 7 > last_day
        return dow in self.day_of_week.values

    def next_run(self, from_dt: Optional[datetime] = None) -> datetime:
        if from_dt is None:
            from_dt = datetime.now()
        if self.second:
            dt = from_dt + timedelta(seconds=1)
        else:
            dt = from_dt.replace(second=0, microsecond=0) + timedelta(minutes=1)
        max_iterations = 527040
        for _ in range(max_iterations):
            if dt.month not in self.month.values:
                if dt.month == 12:
                    dt = dt.replace(year=dt.year + 1, month=1, day=1, hour=0, minute=0, second=0, microsecond=0)
                else:
                    dt = dt.replace(month=dt.month + 1, day=1, hour=0, minute=0, second=0, microsecond=0)
                continue
            if not self._day_matches(dt):
                dt = dt + timedelta(days=1)
                dt = dt.replace(hour=0, minute=0, second=0, microsecond=0)
                continue
            if dt.hour not in self.hour.values:
                dt = dt + timedelta(hours=1)
                dt = dt.replace(minute=0, second=0, microsecond=0)
                continue
            if dt.minute not in self.minute.values:
                dt = dt + timedelta(minutes=1)
                dt = dt.replace(second=0, microsecond=0)
                continue
            if self.second:
                if dt.second not in self.second.values:
                    dt = dt + timedelta(seconds=1)
                    dt = dt.replace(microsecond=0)
                    continue
            else:
                dt = dt.replace(second=0, microsecond=0)
            return dt
        raise ValueError("Could not find next run time within search window")

    def prev_run(self, from_dt: Optional[datetime] = None) -> datetime:
        if from_dt is None:
            from_dt = datetime.now()
        if self.second:
            dt = from_dt - timedelta(seconds=1)
        else:
            dt = from_dt.replace(second=0, microsecond=0) - timedelta(minutes=1)
        max_iterations = 527040
        for _ in range(max_iterations):
            if dt.month not in self.month.values:
                dt = dt.replace(day=1, hour=0, minute=0, second=0, microsecond=0) - timedelta(seconds=1)
                continue
            if not self._day_matches(dt):
                dt = dt.replace(hour=0, minute=0, second=0, microsecond=0) - timedelta(seconds=1)
                continue
            if dt.hour not in self.hour.values:
                dt = dt.replace(minute=0, second=0, microsecond=0) - timedelta(seconds=1)
                continue
            if dt.minute not in self.minute.values:
                dt = dt.replace(second=0, microsecond=0) - timedelta(seconds=1)
                continue
            if self.second:
                if dt.second not in self.second.values:
                    dt = dt - timedelta(seconds=1)
                    continue
            else:
                dt = dt.replace(second=0, microsecond=0)
            return dt
        raise ValueError("Could not find previous run time within search window")

    def _day_matches(self, dt: datetime) -> bool:
        dom_match = self._matches_dom(dt)
        dow_match = self._matches_dow(dt)
        dom_restricted = self.day_of_month._expression != "*"
        dow_restricted = self.day_of_week._expression != "*"
        if dom_restricted and dow_restricted:
            return dom_match or dow_match
        elif dom_restricted:
            return dom_match
        elif dow_restricted:
            return dow_match
        return True

    def get_next_n(self, n: int, from_dt: Optional[datetime] = None) -> List[datetime]:
        results = []
        current = from_dt or datetime.now()
        for _ in range(n):
            next_dt = self.next_run(current)
            results.append(next_dt)
            current = next_dt
        return results

    def is_valid(self) -> bool:
        try:
            if not self.minute.values and not self.minute.has_last:
                return False
            if not self.hour.values and not self.hour.has_last:
                return False
            if not self.month.values:
                return False
            return True
        except Exception:
            return False

    def describe(self) -> str:
        parts = []
        if self.second:
            parts.append(f"second {self.second.describe()}")
        parts.append(f"minute {self.minute.describe()}")
        parts.append(f"hour {self.hour.describe()}")
        parts.append(f"day(month) {self.day_of_month.describe()}")
        parts.append(f"month {self.month.describe()}")
        parts.append(f"day(week) {self.day_of_week.describe()}")
        return "At " + ", ".join(parts)


class CronParser:

    @staticmethod
    def parse(expression: str) -> CronExpression:
        expr = expression.strip()
        if expr.startswith("@"):
            shortcut = SHORTCUTS.get(expr.lower())
            if shortcut is None:
                raise ValueError(f"Unknown shortcut: {expr}")
            expr = shortcut

        parts = expr.split()
        if len(parts) == 5:
            second = None
            minute_str, hour_str, dom_str, month_str, dow_str = parts
        elif len(parts) == 6:
            second_str, minute_str, hour_str, dom_str, month_str, dow_str = parts
            second = CronField(second_str, 0, 59)
        else:
            raise ValueError(
                f"Invalid cron expression: expected 5 or 6 fields, got {len(parts)}"
            )

        minute = CronField(minute_str, 0, 59)
        hour = CronField(hour_str, 0, 23)
        day_of_month = CronField(dom_str, 1, 31)
        month = CronField(month_str, 1, 12, MONTH_NAMES)
        day_of_week = CronField(dow_str, 0, 6, DAY_NAMES)

        cron = CronExpression(
            minute=minute,
            hour=hour,
            day_of_month=day_of_month,
            month=month,
            day_of_week=day_of_week,
            second=second if len(parts) == 6 else None,
        )
        cron._expression = expression.strip()
        return cron

    @staticmethod
    def is_valid(expression: str) -> bool:
        try:
            cron = CronParser.parse(expression)
            return cron.is_valid()
        except (ValueError, TypeError):
            return False

    @staticmethod
    def next_run(expression: str, from_dt: Optional[datetime] = None) -> datetime:
        cron = CronParser.parse(expression)
        return cron.next_run(from_dt)

    @staticmethod
    def describe(expression: str) -> str:
        cron = CronParser.parse(expression)
        return cron.describe()
