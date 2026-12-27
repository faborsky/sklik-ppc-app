"""Offline tests: account-stats, retargeting-stats, sitelink-stats."""
from __future__ import annotations

import json
import os
import sys
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from sklik.commands import account, retargeting, sitelinks  # noqa: E402
from test_fixes import ns, run  # noqa: E402

WIN = dict(date_from="2026-11-01", date_to="2026-11-30", granularity="total")


class TestAccountStats(unittest.TestCase):
    def test_money_in_halere_and_zbozi_default(self):
        resp = {"report": [{"date": "20261101T00:00:00+0000", "price": 3288532, "cpc": 448,
                            "conversionValue": 17132200, "clicks": 7339, "ctr": 0.62}]}
        with mock.patch.object(account, "_api_call", return_value=resp) as call:
            out, _ = run(account.cmd_account_stats, ns(no_zbozi=False, no_fulltext=False,
                                                       no_context=False, by_conversion=False, **WIN))
        params = call.call_args.args[1][0]
        self.assertTrue(params["includeZbozi"])
        row = json.loads(out)["report"][0]
        self.assertEqual(row["price"], 32885.32)
        self.assertEqual(row["conversionValue"], 171322.0)
        self.assertEqual(row["pno"], 0.192)
        self.assertEqual(row["ctr"], 0.0062)


class TestReportStats(unittest.TestCase):
    def test_retargeting_stats_hides_zero_and_filters(self):
        rows = [{"id": 1, "name": "A", "group": {"id": 5}, "stats": [{"impressions": 10, "totalMoney": 500}]},
                {"id": 2, "name": "B", "group": {"id": 5}, "stats": [{"impressions": 0}]},
                {"id": 3, "name": "C", "group": {"id": 6}, "stats": [{"impressions": 3}]}]
        with mock.patch.object(retargeting, "_fetch_report", return_value=rows) as rep:
            out, _ = run(retargeting.cmd_retargeting_stats,
                         ns(campaign_id=None, group_id=5, with_zero=False, **WIN))
        self.assertEqual(rep.call_args.args[0], "retargeting")
        self.assertNotIn("quality", rep.call_args.args[4])
        res = json.loads(out)
        self.assertEqual([r["id"] for r in res], [1])
        self.assertEqual(res[0]["stats"][0]["totalMoney"], 5.0)

    def test_sitelink_stats_needs_type_and_marks_callouts(self):
        rows = [{"id": 1, "name": "S", "url": "https://x.cz", "stats": [{"impressions": 1}]},
                {"id": 2, "name": "P", "url": None, "stats": [{"impressions": 2}]}]
        with mock.patch.object(sitelinks, "_fetch_report", return_value=rows) as rep:
            out, _ = run(sitelinks.cmd_sitelink_stats,
                         ns(campaign_id=None, group_id=None, with_zero=False, **WIN))
        self.assertEqual(rep.call_args.args[1]["type"], ["campaign", "group"])
        self.assertNotIn("conversionValue", rep.call_args.args[4])
        self.assertEqual([r["kind"] for r in json.loads(out)], ["sitelink", "callout"])


if __name__ == "__main__":
    unittest.main()
