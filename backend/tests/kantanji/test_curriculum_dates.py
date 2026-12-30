"""How a curriculum's dates move when a class is copied."""

from __future__ import annotations

from datetime import date, datetime, timedelta, timezone

import pytest

from app.services.curriculum_dates import CopyMode, DoesNotFit, move_days, on_weekdays, shifts, time_zone

PRAGUE = time_zone("Europe/Prague")
#: Mondays and Wednesdays from 2 February 2026, a Monday.
FIRST = date(2026, 2, 2)
TERM = [FIRST + timedelta(days=days) for days in (0, 2, 7, 9, 14, 16, 21, 23)]


def _moved(mode: CopyMode, start: date, end: date | None = None, dates: list[date] = TERM) -> list[date]:
    return [day + timedelta(days=by) for day, by in zip(dates, shifts(mode, dates, start, end))]


@pytest.mark.parametrize("weekday", range(7))
def test_weekdays_match_from_any_start(weekday):
    start = date(2026, 9, 14) + timedelta(days=weekday)
    new = _moved(CopyMode.weekdays, start)
    assert [day.weekday() for day in new] == [day.weekday() for day in TERM]
    assert start <= new[0] < start + timedelta(days=7)
    assert [day - new[0] for day in new] == [day - FIRST for day in TERM]


def test_it_can_also_move_back():
    assert _moved(CopyMode.weekdays, date(2026, 1, 1))[0] == date(2026, 1, 5)
    assert _moved(CopyMode.weekdays, FIRST) == TERM


def test_exact_spacing_starts_on_the_day_chosen():
    new = _moved(CopyMode.exact, date(2027, 2, 27))
    assert new[0] == date(2027, 2, 27)
    assert [day - new[0] for day in new] == [day - FIRST for day in TERM]


def test_over_a_leap_day_and_the_new_year():
    dates = [date(2027, 12, 27), date(2028, 1, 3), date(2028, 2, 28), date(2028, 3, 6)]
    new = _moved(CopyMode.weekdays, date(2028, 12, 25), dates=dates)
    assert new == [date(2028, 12, 25), date(2029, 1, 1), date(2029, 2, 26), date(2029, 3, 5)]


@pytest.mark.parametrize("weeks", range(1, 12))
def test_fitting_keeps_order_and_both_ends_and_weekdays_while_there_is_room(weeks):
    start = date(2026, 9, 14)
    end = start + timedelta(days=weeks * 7 + 2)
    new = _moved(CopyMode.fit, start, end)
    assert new[0] == start and new[-1] == end
    assert new == sorted(new)
    if weeks >= 3:  # as many as before; four Mondays cannot fit into fewer
        assert [day.weekday() for day in new] == [day.weekday() for day in TERM]


def test_squeezed_hard_the_order_still_holds():
    # Friday, then Monday: in the same week they would swap.
    dates = [FIRST, FIRST + timedelta(days=4), FIRST + timedelta(days=7), FIRST + timedelta(days=30)]
    for days in range(2, 40):
        end = FIRST + timedelta(days=days)
        new = _moved(CopyMode.fit, FIRST, end, dates)
        assert new == sorted(new) and new[-1] <= end


def test_what_cannot_fit_is_said():
    with pytest.raises(DoesNotFit):
        _moved(CopyMode.fit, date(2026, 9, 14), date(2026, 9, 15))


def test_units_on_one_day_stay_on_one_day():
    assert _moved(CopyMode.fit, FIRST, FIRST + timedelta(days=3), [FIRST, FIRST]) == [FIRST, FIRST]
    assert shifts(CopyMode.weekdays, [], FIRST, None) == []


def test_the_time_of_day_stays_over_summer_time():
    nine = datetime(2026, 3, 23, 8, 0, tzinfo=timezone.utc)  # 9:00 in Prague, before the change
    assert move_days(nine, 7, PRAGUE) == datetime(2026, 3, 30, 7, 0, tzinfo=timezone.utc)
    assert move_days(move_days(nine, 7, PRAGUE), -7, PRAGUE) == nine
    # Just after midnight there it is still the day before in UTC.
    late = datetime(2026, 3, 28, 23, 30, tzinfo=timezone.utc)
    assert on_weekdays(late, [], 2, PRAGUE) == [late, datetime(2026, 4, 4, 22, 30, tzinfo=timezone.utc)]


@pytest.mark.parametrize("name", ["", "Mars/Base", "../etc/passwd", "/etc/localtime"])
def test_not_a_time_zone(name):
    with pytest.raises(ValueError):
        time_zone(name)
