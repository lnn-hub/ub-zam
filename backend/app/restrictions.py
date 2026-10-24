"""Дугаарын хязгаарлалтын дүрэм.

Дүрэм нь data/restrictions.json-д байдаг тул журам өөрчлөгдөхөд кодыг өөрчлөх шаардлагагүй.
"""
from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import date, datetime, time
from pathlib import Path
from typing import Optional

from zoneinfo import ZoneInfo

WEEKDAYS = ["monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday"]


@dataclass(frozen=True)
class OddEvenPeriod:
    start: date
    end: date  # энэ өдрийг оруулна
    hours: tuple[time, time]
    weekdays_only: bool


@dataclass(frozen=True)
class Rules:
    tz: ZoneInfo
    weekday_hours: tuple[time, time]
    digits_by_weekday: dict[int, frozenset[int]]
    odd_even_periods: tuple[OddEvenPeriod, ...]
    free_dates: frozenset[date]


def _hours(pair: list[str]) -> tuple[time, time]:
    return time.fromisoformat(pair[0]), time.fromisoformat(pair[1])


def load_rules(path: Path) -> Rules:
    raw = json.loads(Path(path).read_text(encoding="utf-8"))
    weekday = raw["weekday_rule"]
    return Rules(
        tz=ZoneInfo(raw.get("timezone", "Asia/Ulaanbaatar")),
        weekday_hours=_hours(weekday["hours"]),
        digits_by_weekday={
            WEEKDAYS.index(name): frozenset(digits)
            for name, digits in weekday["digits_by_weekday"].items()
        },
        odd_even_periods=tuple(
            OddEvenPeriod(
                start=date.fromisoformat(p["start"]),
                end=date.fromisoformat(p["end"]),
                hours=_hours(p["hours"]),
                weekdays_only=p.get("weekdays_only", True),
            )
            for p in raw.get("odd_even_periods", [])
        ),
        free_dates=frozenset(date.fromisoformat(d) for d in raw.get("free_dates", [])),
    )


def to_local(rules: Rules, when: Optional[datetime] = None) -> datetime:
    """Цагийн бүсгүй огноог Улаанбаатарын цаг гэж үзнэ."""
    if when is None:
        return datetime.now(rules.tz)
    if when.tzinfo is None:
        return when.replace(tzinfo=rules.tz)
    return when.astimezone(rules.tz)


def _fmt(t: time) -> str:
    return t.strftime("%H:%M")


def check(rules: Rules, plate_digit: int, when: Optional[datetime] = None) -> dict:
    local = to_local(rules, when)
    today = local.date()
    result = {
        "plate_digit": plate_digit,
        "date": today.isoformat(),
        "rule": "none",
        "restricted_today": False,
        "active_now": False,
        "hours": None,
    }

    if today in rules.free_dates:
        result.update(rule="free_day", message="Өнөөдөр бүх машин явах өдөр.")
        return result

    is_weekday = local.weekday() < 5
    period = next((p for p in rules.odd_even_periods if p.start <= today <= p.end), None)
    if period and (is_weekday or not period.weekdays_only):
        hours = period.hours
        odd_day = today.day % 2 == 1
        restricted = (plate_digit % 2 == 1) != odd_day
        rule = "odd_even"
        day_kind = "сондгой" if odd_day else "тэгш"
        intro = f"Өнөөдөр {day_kind} өдөр тул зөвхөн {day_kind} дугаартай машин явна."
    elif local.weekday() in rules.digits_by_weekday:
        hours = rules.weekday_hours
        restricted = plate_digit in rules.digits_by_weekday[local.weekday()]
        rule = "weekday"
        intro = ""
    else:
        result.update(rule="weekend", message="Өнөөдөр амралтын өдөр, хязгаарлалтгүй.")
        return result

    start, end = hours
    active = restricted and start <= local.time() < end
    window = f"{_fmt(start)}–{_fmt(end)}"
    result.update(rule=rule, restricted_today=restricted, active_now=active, hours=window)

    if not restricted:
        msg = f"Таны машин (сүүлийн цифр {plate_digit}) өнөөдөр хязгаарлалтад орохгүй."
    elif active:
        msg = (
            f"Таны машин (сүүлийн цифр {plate_digit}) өнөөдөр {window} цагийн хооронд "
            "хязгаарлалтад орно. Одоо хязгаарлалтын цаг байна."
        )
    elif local.time() < start:
        msg = (
            f"Таны машин (сүүлийн цифр {plate_digit}) өнөөдөр хязгаарлалтад орно. "
            f"Хязгаарлалт {_fmt(start)} цагаас эхэлнэ."
        )
    else:
        msg = f"Өнөөдрийн хязгаарлалт {_fmt(end)} цагт дууссан."

    result["message"] = f"{intro} {msg}".strip()
    return result
