"""
texasday — what day it is in Texas.

The host's clock is UTC, six hours ahead of Central time in winter and five in summer. Until 2026-12-27 a deadline of
today was told as overdue from six in the evening, and a letter drafted that evening bore tomorrow's date. The days that
a person reads (a letter's date, a memo's, a digest's, a deadline's) are Central time's now, for El Paso and Hudspeth
too, whose clocks are an hour behind it. What a program reads (the activity log, a webhook, the workspace's export)
stays in UTC and says so.
"""
from __future__ import annotations

import datetime
import time
import zoneinfo

try:
    CENTRAL: datetime.tzinfo = zoneinfo.ZoneInfo("America/Chicago")
except zoneinfo.ZoneInfoNotFoundError:               # a host without the zones (a Windows checkout) keeps standard time
    CENTRAL = datetime.timezone(datetime.timedelta(hours=-6))


def _at(ts: float | None) -> datetime.datetime:
    return datetime.datetime.fromtimestamp(time.time() if ts is None else ts, CENTRAL)


def day(ts: float | None = None) -> str:
    """The day of an epoch time, YYYY-MM-DD; today, where none is given."""
    try:
        return _at(ts).strftime("%Y-%m-%d")
    except (ValueError, OverflowError):                  # past the year 9999: milliseconds taken for seconds
        return time.strftime("%Y-%m-%d", time.gmtime(ts))


def minute() -> str:
    """The day and the time of day now, as a memo's foot gives them."""
    return _at(None).strftime("%Y-%m-%d %H:%M")


def midnight(now: float | None = None) -> float:
    """When today began. A deadline is overdue once its whole day has passed: where it lies before this."""
    return _at(now).replace(hour=0, minute=0, second=0, microsecond=0).timestamp()
