from datetime import date, datetime, time

import pytest

from app import schedule


def test_parse_times_sorts_and_dedupes():
    assert schedule.parse_times("19:00, 07:00,07:00") == [time(7), time(19)]


def test_parse_times_rejects_empty():
    with pytest.raises(ValueError):
        schedule.parse_times(" , ")


def test_doses_left_with_fractions():
    assert schedule.doses_left(6.25, 1.25) == 5
    assert schedule.doses_left(9, 0.5) == 18
    assert schedule.doses_left(1, 1.25) == 0


def test_run_out_twice_a_day():
    times = [time(7), time(19)]
    # 5 doses from Dec 18 07:00: 18 07, 18 19, 19 07, 19 19, 20 07 -> missing 20 19:00
    f = schedule.run_out(times, 5, 1, datetime(2026, 12, 18, 7), date(2026, 12, 1), None)
    assert f["doses_left"] == 5
    assert f["last_covered_dose"] == "2026-12-20T07:00:00"
    assert f["first_uncovered_dose"] == "2026-12-20T19:00:00"
    assert f["days_left"] == 2.5


def test_run_out_respects_treatment_end():
    times = [time(8)]
    f = schedule.run_out(times, 30, 1, datetime(2026, 12, 18, 8), date(2026, 12, 18),
                         date(2026, 12, 20))
    assert f["first_uncovered_dose"] is None
    assert f["last_covered_dose"] == "2026-12-20T08:00:00"
