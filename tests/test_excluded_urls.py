"""Offline tests: fenix-campaign-update reads the excluded URLs first and can
add to / remove from the current list."""
from __future__ import annotations

import json
import os
import sys
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from sklik.commands import fenix_sklik  # noqa: E402
from test_fixes import ns, run  # noqa: E402

BASE = dict(campaign_id=7, name=None, status=None, day_budget=None, total_budget=None,
            start_date=None, end_date=None, no_capping=False, capping_max=None,
            capping_period=None, capping_min_delay=None, capping_min_delay_period=None,
            excluded_urls=None, no_excluded_urls=False, add_excluded_urls=None,
            remove_excluded_urls=None, type=None, dry_run=False)


class TestExcludedUrls(unittest.TestCase):
    def _run(self, current, **kw):
        calls = []

        def fake(method, path, params=None, body=None):
            calls.append((method, params, body))
            if method == "GET":
                return {"items": [{"id": 7, "type": "context", "excludedUrls": current}]}
            return None
        with mock.patch.object(fenix_sklik.fenix, "call", side_effect=fake):
            out, code = run(fenix_sklik.cmd_fenix_campaign_update, ns(**{**BASE, **kw}))
        return calls, out, code

    def test_add_keeps_current_and_skips_duplicates(self):
        calls, out, code = self._run(["https://a.cz/"],
                                     add_excluded_urls=["https://A.cz/", "https://b.cz/"])
        self.assertIsNone(code)
        self.assertIn("excludedUrls", calls[0][1]["a"])
        self.assertEqual(calls[-1][2]["excludedUrls"], ["https://a.cz/", "https://b.cz/"])
        self.assertEqual(json.loads(out)["excludedUrlsBefore"], ["https://a.cz/"])

    def test_remove(self):
        calls, _, _ = self._run(["https://a.cz/", "https://b.cz/"],
                                remove_excluded_urls=["https://b.cz/"])
        self.assertEqual(calls[-1][2]["excludedUrls"], ["https://a.cz/"])

    def test_replace_still_reports_before(self):
        calls, out, _ = self._run(["https://a.cz/"], excluded_urls=["https://c.cz/"])
        self.assertEqual(calls[-1][2]["excludedUrls"], ["https://c.cz/"])
        self.assertEqual(json.loads(out)["excludedUrlsBefore"], ["https://a.cz/"])

    def test_no_change_sends_nothing(self):
        calls, _, code = self._run(["https://a.cz/"], add_excluded_urls=["https://a.cz/"])
        self.assertEqual(code, 1)
        self.assertEqual([c[0] for c in calls], ["GET"])

    def test_modes_are_exclusive(self):
        calls, _, code = self._run([], excluded_urls=["x"], add_excluded_urls=["y"])
        self.assertEqual(code, 1)
        self.assertEqual(calls, [])


if __name__ == "__main__":
    unittest.main()
