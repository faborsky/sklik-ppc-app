"""Offline tests for change-check (before/after a change + PNO safeguard)."""
from __future__ import annotations

import json
import os
import sys
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from sklik.commands import campaigns  # noqa: E402
from test_fixes import ns, run  # noqa: E402


def _row(day: str, cost_czk: float, conv: int = 0, value: float = 0) -> dict:
    # totalMoney comes in haléře, conversionValue in CZK (see docs/api-notes.md)
    return {"date": int(day), "totalMoney": int(cost_czk * 100),
            "conversions": conv, "conversionValue": value}


class TestChangeCheck(unittest.TestCase):
    def _run(self, report, **kw):
        args = ns(change_date="2026-12-09", before_days=3, date_to="2026-12-11",
                  campaign_id=None, pno_limit=25, streak_days=3)
        for k, v in kw.items():
            setattr(args, k, v)
        with mock.patch.object(campaigns, "_fetch_report", return_value=report):
            out, code = run(campaigns.cmd_change_check, args)
        self.assertIsNone(code)
        return json.loads(out)

    def test_windows_per_day_and_pno_fraction(self):
        report = [{"id": 1, "name": "A", "stats": [
            _row("20261206", 100, 1, 1000), _row("20261207", 100, 1, 1000), _row("20261208", 100, 1, 1000),
            _row("20261209", 200, 1, 400), _row("20261210", 200, 1, 400), _row("20261211", 200, 1, 400),
        ]}]
        res = self._run(report)
        self.assertEqual(res["before"], {"from": "2026-12-06", "to": "2026-12-08"})
        c = res["campaigns"][0]
        self.assertEqual(c["before"]["costPerDay_czk"], 100)
        self.assertAlmostEqual(c["before"]["pno"], 0.1)
        self.assertAlmostEqual(c["after"]["pno"], 0.5)
        self.assertEqual(c["costPerDayChangePct"], 100)
        self.assertEqual(c["overLimitStreak"], 3)
        self.assertTrue(c["safeguardTriggered"])
        self.assertTrue(res["account"]["safeguardTriggered"])

    def test_streak_counts_only_trailing_days_and_no_value_is_over(self):
        report = [{"id": 1, "name": "A", "stats": [
            _row("20261209", 100, 1, 1000),   # 10 % -> breaks the streak
            _row("20261210", 100, 0, 0),      # spend without value -> over
            _row("20261211", 100, 1, 200),    # 50 % -> over
        ]}]
        c = self._run(report)["campaigns"][0]
        self.assertEqual(c["overLimitStreak"], 2)
        self.assertFalse(c["safeguardTriggered"])
        self.assertIsNone(c["costPerDayChangePct"])  # nothing spent before

    def test_campaign_filter_and_idle_campaigns_skipped(self):
        report = [{"id": 1, "name": "A", "stats": [_row("20261210", 50)]},
                  {"id": 2, "name": "B", "stats": [_row("20261210", 50)]},
                  {"id": 3, "name": "C", "stats": []}]
        self.assertEqual([c["id"] for c in self._run(report)["campaigns"]], [1, 2])
        self.assertEqual([c["id"] for c in self._run(report, campaign_id=[2])["campaigns"]], [2])

    def test_date_to_before_change_fails(self):
        args = ns(change_date="2026-12-09", before_days=3, date_to="2026-12-01",
                  campaign_id=None, pno_limit=25, streak_days=3)
        with mock.patch.object(campaigns, "_fetch_report", return_value=[]):
            _out, code = run(campaigns.cmd_change_check, args)
        self.assertEqual(code, 1)


if __name__ == "__main__":
    unittest.main()
