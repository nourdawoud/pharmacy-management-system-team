"""Timezone helpers for pharmacy-local reporting."""
from datetime import date, datetime, time, timedelta, timezone
from zoneinfo import ZoneInfo

PHARMACY_TIMEZONE = ZoneInfo("Africa/Cairo")


def pharmacy_today():
    """Return the current calendar date in the pharmacy's timezone."""
    return datetime.now(PHARMACY_TIMEZONE).date()


def utc_timestamp_bounds(start_date: date, end_date_exclusive: date):
    """Return UTC-naive timestamp strings for a half-open Cairo-local date range.

    Sale timestamps are stored by SQLite CURRENT_TIMESTAMP in UTC. Converting
    local midnight boundaries to UTC keeps comparisons correct across DST shifts.
    """
    start_local = datetime.combine(start_date, time.min, tzinfo=PHARMACY_TIMEZONE)
    end_local = datetime.combine(end_date_exclusive, time.min, tzinfo=PHARMACY_TIMEZONE)
    start_utc = start_local.astimezone(timezone.utc).replace(tzinfo=None)
    end_utc = end_local.astimezone(timezone.utc).replace(tzinfo=None)
    return start_utc.strftime("%Y-%m-%d %H:%M:%S"), end_utc.strftime("%Y-%m-%d %H:%M:%S")


def local_day_utc_bounds(day: date):
    """Return UTC-naive timestamp bounds for one Cairo-local calendar day."""
    return utc_timestamp_bounds(day, day + timedelta(days=1))
