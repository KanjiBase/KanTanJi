"""Moving a curriculum's dates about.

Days are counted on the teacher's own calendar and the time of day stays what it
was there, also over a change to or from summer time.
"""

from __future__ import annotations

import enum
from collections.abc import Iterable, Sequence
from datetime import date, datetime, timedelta, timezone
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError


def time_zone(name: str) -> ZoneInfo:
    """``ValueError`` for a name that is none."""
    try:
        return ZoneInfo(name)
    except (ZoneInfoNotFoundError, OSError) as exc:
        raise ValueError(f"Not a time zone: {name!r}") from exc


def move_days(moment: datetime, days: int, zone: ZoneInfo) -> datetime:
    local = moment.astimezone(zone).replace(tzinfo=None) + timedelta(days=days)
    return local.replace(tzinfo=zone).astimezone(timezone.utc)


def on_weekdays(first: datetime, weekdays: Iterable[int], count: int, zone: ZoneInfo) -> list[datetime]:
    """``count`` moments from ``first`` on, on these weekdays (0 is Monday);
    on none in particular, a week apart."""
    start = first.astimezone(zone)
    wanted = set(weekdays) or {start.weekday()}
    moments: list[datetime] = []
    days = 0
    while len(moments) < count:
        if (start.weekday() + days) % 7 in wanted:
            moments.append(move_days(first, days, zone))
        days += 1
    return moments


class CopyMode(str, enum.Enum):
    #: Whole weeks later, so every weekday stays what it was.
    weekdays = "weekdays"
    #: The same number of days for everything.
    exact = "exact"
    #: Weeks spread or squeezed to end by a given day, weekdays kept while there is room.
    fit = "fit"
    #: Without dates, to be scheduled by hand.
    undated = "undated"


class DoesNotFit(ValueError):
    pass


def shifts(mode: CopyMode, dates: Sequence[date], start: date, end: date | None) -> list[int]:
    """By how many days each of ``dates`` moves for the first of them to come on
    ``start`` (``exact``), or on its own weekday on or after it. With ``fit`` none
    goes past ``end``, and what followed something else still does; squeezed into
    fewer weeks than it had, some come on another weekday for that."""
    if not dates:
        return []
    first = min(dates)
    if mode is CopyMode.exact:
        return [(start - first).days] * len(dates)
    # Rounded up: floor division of the negative rounds the other way.
    moved = -((first - start).days // 7) * 7
    if mode is not CopyMode.fit or end is None:
        return [moved] * len(dates)

    room = (end - first).days - moved
    span = (max(dates) - first).days
    weeks, last_day = divmod(span, 7)
    fitting = (room - last_day) // 7
    if fitting < 0:
        raise DoesNotFit("There is not enough time between the start and the end.")
    result = [0] * len(dates)
    before = 0
    for index in sorted(range(len(dates)), key=lambda one: dates[one]):
        old = (dates[index] - first).days
        week, day = divmod(old, 7)
        # To the nearest week, a half up.
        week = (2 * week * fitting + weeks) // (2 * weeks) if weeks else 0
        new = week * 7 + day
        if new > room:
            new -= 7
        while new < before:
            new += 7
        if new > room:
            new = before
        before = new
        result[index] = moved + new - old
    return result
