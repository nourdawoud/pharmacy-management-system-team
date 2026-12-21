"""Unit tests for pharmacy-local reporting time boundaries."""
from datetime import date, datetime, timedelta, timezone
import unittest

from app.time_utils import PHARMACY_TIMEZONE, local_day_utc_bounds, utc_timestamp_bounds


class PharmacyTimeUtilsTests(unittest.TestCase):
    def test_cairo_local_day_converts_to_utc_half_open_bounds(self):
        day = date(2026, 12, 21)
        start, end = local_day_utc_bounds(day)
        self.assertEqual(start, "2026-12-20 22:00:00")
        self.assertEqual(end, "2026-12-21 22:00:00")

    def test_day_bounds_follow_cairo_daylight_saving_time(self):
        winter_start, winter_end = local_day_utc_bounds(date(2026, 12, 21))
        summer_start, summer_end = local_day_utc_bounds(date(2026, 7, 21))
        self.assertEqual(winter_start, "2026-12-20 22:00:00")
        self.assertEqual(winter_end, "2026-12-21 22:00:00")
        self.assertEqual(summer_start, "2026-07-20 21:00:00")
        self.assertEqual(summer_end, "2026-07-21 21:00:00")

    def test_local_day_bounds_are_half_open_and_consecutive(self):
        day = date(2026, 5, 1)
        start, end = local_day_utc_bounds(day)
        next_start, _ = local_day_utc_bounds(day + timedelta(days=1))
        self.assertEqual(end, next_start)
        self.assertLess(start, end)
