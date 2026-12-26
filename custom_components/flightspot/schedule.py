"""When to follow: always, at set times or while the map is open."""

from __future__ import annotations

from collections.abc import Mapping
from datetime import datetime, time, timedelta
from typing import Any

from .const import CONF_DAYS, CONF_END, CONF_FOLLOW, CONF_START, DAYS, FOLLOW_ALWAYS, FOLLOW_DEFAULT


def effective(item: Mapping[str, Any], settings: Mapping[str, Any]) -> Mapping[str, Any]:
    """The area's or flight's own choice, or the one from the settings page."""
    return settings if item.get(CONF_FOLLOW, FOLLOW_DEFAULT) == FOLLOW_DEFAULT else item


def mode(rule: Mapping[str, Any]) -> str:
    """The follow mode of a rule."""
    return rule.get(CONF_FOLLOW, FOLLOW_ALWAYS)


def within_times(rule: Mapping[str, Any], now: datetime) -> bool:
    """True if local time `now` is inside the days and times.

    22:00-06:00 runs past midnight and belongs to the day it starts. Same start and end = all day.
    """
    days = rule.get(CONF_DAYS) or DAYS
    start = time.fromisoformat(rule.get(CONF_START, "00:00:00"))
    end = time.fromisoformat(rule.get(CONF_END, "00:00:00"))
    clock = now.time().replace(tzinfo=None)
    today = DAYS[now.weekday()] in days
    if start == end:
        return today
    if start < end:
        return today and start <= clock < end
    yesterday = DAYS[(now - timedelta(days=1)).weekday()] in days
    return (today and clock >= start) or (yesterday and clock < end)
