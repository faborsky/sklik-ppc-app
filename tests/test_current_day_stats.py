"""Offline tests: reports reaching today send includeCurrentDayStats."""
from __future__ import annotations

import os
import sys
import unittest
from datetime import datetime, timedelta
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import sklik.reports as reports  # noqa: E402


def _d(days: int) -> str:
    return (datetime.now() + timedelta(days=days)).strftime("%Y-%m-%d")


class TestCurrentDayStats(unittest.TestCase):
    def _opts(self, date_from, date_to, granularity="total"):
        with mock.patch.object(reports, "_api_call",
                               return_value={"reportId": "r", "totalCount": 0}) as call:
            reports._fetch_report("campaigns", {}, date_from, date_to, ["id"],
                                  granularity=granularity)
        return call.call_args.args[1][1]

    def test_today_only_window_asks_for_current_day(self):
        self.assertTrue(self._opts(_d(0), _d(0))["includeCurrentDayStats"])

    def test_window_ending_today_daily(self):
        self.assertTrue(self._opts(_d(-6), _d(0), "daily")["includeCurrentDayStats"])

    def test_past_window_unchanged(self):
        self.assertNotIn("includeCurrentDayStats", self._opts(_d(-7), _d(-1)))

    def test_bad_date_is_not_today(self):
        self.assertFalse(reports._reaches_today("nope"))


if __name__ == "__main__":
    unittest.main()
