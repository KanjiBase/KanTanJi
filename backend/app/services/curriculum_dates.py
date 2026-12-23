"""Moving a curriculum's dates about.

Days are counted on the teacher's own calendar and the time of day stays what it
was there, also over a change to or from summer time.
"""

from __future__ import annotations

from collections.abc import Iterable
from datetime import datetime, timedelta, timezone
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
