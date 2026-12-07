"""Single source for UTC instants and campus-local calendar time."""

from datetime import datetime, time as day_time, timedelta, timezone
from functools import lru_cache
from zoneinfo import ZoneInfo

import config


@lru_cache(maxsize=4)
def _campus_zone(name):
    return ZoneInfo(name)


def utc_now():
    return datetime.now(timezone.utc)


def epoch():
    return int(utc_now().timestamp())


def campus_now():
    return utc_now().astimezone(_campus_zone(config.CAMPUS_TIMEZONE))


def campus_today():
    return campus_now().date()


def window_at(day, minute):
    """Return campus-local time; minute 1440 means midnight next day."""
    base = datetime.combine(day, day_time.min, tzinfo=_campus_zone(config.CAMPUS_TIMEZONE))
    return base + timedelta(minutes=minute)
