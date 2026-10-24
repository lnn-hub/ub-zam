import json
from datetime import datetime, timezone

import pytest

from app import config, restrictions

RULES = restrictions.load_rules(config.RESTRICTIONS_FILE)

# 2026-10-26 бол Даваа гараг
MONDAY_9AM = datetime(2026, 10, 26, 9, 0)


def test_monday_digit_1_restricted_and_active():
    r = restrictions.check(RULES, 1, MONDAY_9AM)
    assert r["rule"] == "weekday"
    assert r["restricted_today"] is True
    assert r["active_now"] is True
    assert r["hours"] == "08:00–20:00"
    assert "Одоо хязгаарлалтын цаг байна" in r["message"]


def test_monday_digit_6_also_restricted():
    assert restrictions.check(RULES, 6, MONDAY_9AM)["restricted_today"] is True


def test_monday_digit_2_free():
    r = restrictions.check(RULES, 2, MONDAY_9AM)
    assert r["restricted_today"] is False
    assert r["active_now"] is False


def test_before_and_after_hours():
    early = restrictions.check(RULES, 1, datetime(2026, 10, 26, 7, 30))
    assert early["restricted_today"] and not early["active_now"]
    assert "08:00 цагаас эхэлнэ" in early["message"]

    late = restrictions.check(RULES, 1, datetime(2026, 10, 26, 20, 0))
    assert late["restricted_today"] and not late["active_now"]
    assert "дууссан" in late["message"]


def test_friday_digit_0():
    assert restrictions.check(RULES, 0, datetime(2026, 10, 30, 12, 0))["active_now"] is True


def test_weekend():
    r = restrictions.check(RULES, 1, datetime(2026, 10, 24, 12, 0))  # Бямба
    assert r["rule"] == "weekend"
    assert r["restricted_today"] is False


def test_free_day():
    r = restrictions.check(RULES, 4, datetime(2026, 11, 26, 12, 0))  # Пүрэв, баярын өдөр
    assert r["rule"] == "free_day"
    assert r["active_now"] is False


def test_aware_datetime_is_converted_to_ulaanbaatar():
    # UTC 01:00 = Улаанбаатарын 09:00 (UTC+8)
    r = restrictions.check(RULES, 1, datetime(2026, 10, 26, 1, 0, tzinfo=timezone.utc))
    assert r["active_now"] is True


@pytest.fixture
def odd_even_rules(tmp_path):
    raw = json.loads(config.RESTRICTIONS_FILE.read_text(encoding="utf-8"))
    raw["odd_even_periods"] = [
        {"start": "2026-12-01", "end": "2027-02-28", "hours": ["07:00", "20:00"], "weekdays_only": True}
    ]
    path = tmp_path / "restrictions.json"
    path.write_text(json.dumps(raw), encoding="utf-8")
    return restrictions.load_rules(path)


def test_odd_even_period(odd_even_rules):
    odd_day = datetime(2026, 12, 1, 8, 0)  # Мягмар, 1 = сондгой
    assert restrictions.check(odd_even_rules, 3, odd_day)["restricted_today"] is False
    even_plate = restrictions.check(odd_even_rules, 4, odd_day)
    assert even_plate["rule"] == "odd_even"
    assert even_plate["active_now"] is True
    assert "сондгой өдөр" in even_plate["message"]
