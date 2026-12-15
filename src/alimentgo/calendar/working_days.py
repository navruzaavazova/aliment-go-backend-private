"""Рабочие дни по производственному календарю РФ — данные `spec/contract/calendar/ru/<год>.json` (D54, D88).

Копии календаря в коде нет: он читается из спеки, файлы проверяются схемой при загрузке. Правило векторов сроков:
дата отсчёта — день 0, путь через непокрытый календарём год — `None`.
"""

import json
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import date, timedelta
from pathlib import Path
from types import MappingProxyType

from jsonschema import Draft202012Validator

SATURDAY = 5


@dataclass(frozen=True, slots=True)
class CalendarYear:
    year: int
    working_days: int
    non_working_weekdays: frozenset[date]
    working_weekends: frozenset[date]

    def is_working(self, day: date) -> bool:
        if day.weekday() >= SATURDAY:
            return day in self.working_weekends
        return day not in self.non_working_weekdays

    def count_working_days(self) -> int:
        day, end, count = date(self.year, 1, 1), date(self.year, 12, 31), 0
        while day <= end:
            count += self.is_working(day)
            day += timedelta(days=1)
        return count


@dataclass(frozen=True, slots=True)
class WorkingDayCalendar:
    years: Mapping[int, CalendarYear]

    @classmethod
    def load(cls, calendar_dir: Path, schema_file: Path) -> WorkingDayCalendar:
        validator = Draft202012Validator(json.loads(schema_file.read_text(encoding="utf-8")))
        years: dict[int, CalendarYear] = {}
        for path in sorted((calendar_dir / "ru").glob("*.json")):
            data = json.loads(path.read_text(encoding="utf-8"))
            validator.validate(data)
            year = CalendarYear(
                year=int(data["year"]),
                working_days=int(data["working_days"]),
                non_working_weekdays=frozenset(date.fromisoformat(d) for d in data["non_working_weekdays"]),
                working_weekends=frozenset(date.fromisoformat(d) for d in data["working_weekends"]),
            )
            if year.year in years or path.stem != str(year.year):
                raise ValueError(f"{path.name}: год файла и поле year расходятся или повторяются")
            years[year.year] = year
        if not years:
            raise ValueError(f"в {calendar_dir / 'ru'} нет файлов календаря")
        return cls(MappingProxyType(years))

    def is_working(self, day: date) -> bool | None:
        """`None` — год не покрыт календарём."""
        year = self.years.get(day.year)
        return None if year is None else year.is_working(day)

    def add_working_days(self, start: date, days: int) -> date | None:
        """`days`-й рабочий день после `start` (сам `start` — день 0).

        Непокрытый год на пути или `days < 1` — `None`.
        """
        if days < 1:
            return None
        day, left = start, days
        while left:
            day += timedelta(days=1)
            working = self.is_working(day)
            if working is None:
                return None
            left -= working
        return day
