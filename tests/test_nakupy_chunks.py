"""Offline tests: Nákupy statistics over more than 31 days are split and summed."""
from __future__ import annotations

import json
import os
import sys
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from sklik.commands import nakupy  # noqa: E402
from test_fixes import ns, run  # noqa: E402


class TestChunks(unittest.TestCase):
    def test_date_chunks(self):
        self.assertEqual(nakupy._date_chunks("2026-10-01", "2026-10-31"),
                         [("2026-10-01", "2026-10-31")])
        self.assertEqual(nakupy._date_chunks("2026-10-01", "2026-11-30"),
                         [("2026-10-01", "2026-10-31"), ("2026-11-01", "2026-11-30")])

    def test_merge_rows_sums_counters_and_recomputes_ratios(self):
        rows = [{"deviceType": "phone", "impressions": 100, "clicks": 10, "totalMoney": 50.0,
                 "conversionValue": 500.0, "conversions": 1, "ctr": 0.1, "pno": 0.1, "avgCpc": 5.0},
                {"deviceType": "phone", "impressions": 300, "clicks": 10, "totalMoney": 150.0,
                 "conversionValue": 500.0, "conversions": 1, "ctr": 0.0333, "pno": 0.3, "avgCpc": 15.0},
                {"deviceType": "tablet", "impressions": 1, "clicks": 0, "totalMoney": 0.0,
                 "conversionValue": 0.0, "conversions": 0, "ctr": 0, "pno": 0, "avgCpc": 0}]
        merged = {r["deviceType"]: r for r in nakupy._merge_rows(rows)}
        phone = merged["phone"]
        self.assertEqual(phone["impressions"], 400)
        self.assertEqual(phone["ctr"], 0.05)
        self.assertEqual(phone["pno"], 0.2)
        self.assertEqual(phone["avgCpc"], 10.0)
        self.assertEqual(len(merged), 2)

    def test_command_makes_one_request_per_chunk(self):
        bodies = []

        def fake_call(method, path, params=None, body=None):
            bodies.append(body)
            return {"id": len(bodies)}

        def fake_poll(rid):
            return {"stats": [], "sums": {"impressions": 10, "clicks": 1, "totalMoney": 2.0,
                                          "conversionValue": 20.0, "pno": 0.1, "ctr": 0.1}}
        args = ns(premise_id=1, date_from="2026-10-01", date_to="2026-11-30",
                  granularity="none", by_category=False, split=None)
        with mock.patch.object(nakupy.fenix, "resolve_premise", return_value=1), \
                mock.patch.object(nakupy.fenix, "call", side_effect=fake_call), \
                mock.patch.object(nakupy.fenix, "poll_report", side_effect=fake_poll):
            out, code = run(nakupy.cmd_nakupy_stats, args)
        self.assertIsNone(code)
        self.assertEqual([b["from"][:10] for b in bodies], ["2026-10-01", "2026-11-01"])
        sums = json.loads(out)["sums"]
        self.assertEqual(sums["impressions"], 20)
        self.assertEqual(sums["pno"], 0.1)


if __name__ == "__main__":
    unittest.main()
