"""Offline tests: fixes made while merging the December 2026 community PRs."""
from __future__ import annotations

import json
import os
import re
import sys
import unittest
from datetime import datetime, timedelta
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from sklik import reports  # noqa: E402
from sklik.commands import ads, budgets, fenix_sklik, nakupy  # noqa: E402
from test_fixes import ns, run  # noqa: E402


class ItemStatsWindow(unittest.TestCase):
    def test_offset_is_prague_wherever_the_computer_is(self):
        self.assertEqual(nakupy._prague_iso("2026-12-01", "00:00:00"), "2026-12-01T00:00:00+01:00")
        self.assertEqual(nakupy._prague_iso("2026-07-01", "00:00:00"), "2026-07-01T00:00:00+02:00")

    def test_long_window_is_split_and_summed_per_item(self):
        parts = [{"stats": [{"itemId": "A", "feedItem": "Old", "clicks": 10, "totalMoney": 100.0,
                             "conversionValue": 400.0, "pno": 0.25}]},
                 {"stats": [{"itemId": "A", "feedItem": "New", "clicks": 5, "totalMoney": 50.0,
                             "conversionValue": 100.0, "pno": 0.5}]}]
        args = ns(premise_id=1, date_from="2026-10-01", date_to="2026-11-15", sort="cost", limit=0,
                  only_converting=False, no_conversion_cost=None)
        with mock.patch.object(nakupy.fenix, "resolve_premise", return_value=1), \
                mock.patch.object(nakupy.fenix, "call", return_value={"id": 5}) as call, \
                mock.patch.object(nakupy.fenix, "poll_report", side_effect=parts):
            out, code = run(nakupy.cmd_nakupy_item_stats, args)
        self.assertIsNone(code)
        self.assertEqual(call.call_count, 2)
        rows = json.loads(out)["rows"]
        self.assertEqual(len(rows), 1)
        self.assertEqual((rows[0]["clicks"], rows[0]["totalMoney"], rows[0]["pno"]), (15, 150.0, 0.3))


class GroupCapDryRun(unittest.TestCase):
    def test_cap_only_dry_run_admits_nothing_was_checked(self):
        args = ns(campaign_id=1, group_id=2, name=None, status=None, cpc=None, cpm=None,
                  capping_max=3, capping_period="daily", capping_min_delay=None,
                  capping_min_delay_period=None, dry_run=True)
        with mock.patch.object(fenix_sklik.fenix, "call") as call:
            out, code = run(fenix_sklik.cmd_fenix_group_update, args)
        self.assertIsNone(code)
        call.assert_not_called()
        data = json.loads(out)
        self.assertEqual(data["sent"], {})
        self.assertEqual(data["notChecked"]["capping"]["maxImpressions"], 3)


class AdUpdatePayload(unittest.TestCase):
    def test_text_ad_payload_is_unchanged(self):
        replies = [{"ads": [{"id": 5, "adType": "eta"}]}, {"newAdIds": []}]
        with mock.patch.object(ads, "_api_call", side_effect=replies) as call:
            _, code = run(ads.cmd_ad_update, ns(ad_id=5, status="suspend"))
        self.assertIsNone(code)
        self.assertEqual(call.call_args.args[1], [[{"id": 5, "status": "suspend"}]])


class StatsWindow(unittest.TestCase):
    """One default window for every statistics command."""

    def test_defaults(self):
        def day(back: int) -> str:
            return (datetime.now() - timedelta(days=back)).strftime("%Y-%m-%d")
        self.assertEqual(reports._stats_window(ns()), (day(30), day(1)))
        self.assertEqual(reports._stats_window(ns(date_from=day(0))), (day(0), day(0)))
        self.assertEqual(reports._stats_window(ns(date_to="2026-01-31")), ("2026-01-02", "2026-01-31"))


class ErrorsAreJson(unittest.TestCase):
    def test_missing_confirm_is_parseable(self):
        out, code = run(budgets.cmd_budget_remove, ns(budget_id=1, confirm=False))
        self.assertEqual(code, 1)
        self.assertIn("--confirm", json.loads(out)["error"]["message"])


class FenixStatsFilter(unittest.TestCase):
    def _params(self, **kw):
        args = ns(**{"status": None, "date_from": None, "date_to": None, "where": None, **kw})
        with mock.patch.object(fenix_sklik.fenix, "fetch_all_offset", return_value=[]) as fetch:
            out, code = run(fenix_sklik.cmd_fenix_campaigns, args)
        return (fetch.call_args.args[1] if fetch.called else None), out, code

    def test_plain_listing_asks_for_no_statistics(self):
        params, _, _ = self._params()
        self.assertNotIn("statisticsDateFrom", params)
        self.assertNotIn("totalMoney", params["a"])

    def test_money_goes_in_halere_and_ratios_as_fractions(self):
        params, _, _ = self._params(where=["totalMoney:gt:1000", "pno:gt:0,25"])
        self.assertEqual(params["statisticConditions"], ["totalMoney:gt:100000", "pno:gt:0.25"])
        self.assertIn("pno", params["a"])

    def test_bad_conditions_never_reach_the_api(self):
        for bad in ("pno:gt:25", "pno>0.25", "nope:gt:1", "clicks:eq:1", "clicks:gt:x"):
            with self.subTest(bad=bad):
                params, out, code = self._params(where=[bad])
                self.assertIsNone(params)
                self.assertEqual(code, 1)
                self.assertIn("--where", json.loads(out)["error"]["message"])


class AccountSitelinks(unittest.TestCase):
    def _run(self, **kw):
        args = ns(**{"ids": None, "add": None, "remove": None, "clear": False,
                     "confirm": True, "dry_run": False, **kw})
        with mock.patch.object(fenix_sklik.fenix, "fetch_all_offset", return_value=[{"id": 1}, {"id": 2}]), \
                mock.patch.object(fenix_sklik.fenix, "call") as call:
            out, code = run(fenix_sklik.cmd_fenix_sitelinks_account_set, args)
        return json.loads(out), code, call

    def test_edit_keeps_the_rest_of_the_set(self):
        _, code, call = self._run(add="3", remove="1")
        self.assertIsNone(code)
        self.assertEqual(call.call_args, mock.call("PUT", "/sklik/account/sitelinks/", body={"sitelinkIds": [2, 3]}))

    def test_clear_sends_an_empty_set(self):
        _, _, call = self._run(clear=True)
        self.assertEqual(call.call_args.kwargs["body"], {"sitelinkIds": []})

    def test_nothing_is_sent_without_confirm_or_in_a_preview(self):
        out, code, call = self._run(ids="7", confirm=False)
        self.assertEqual((code, out["error"]["before"], out["error"]["after"]), (1, [1, 2], [7]))
        call.assert_not_called()
        out, code, call = self._run(ids="7", dry_run=True)
        self.assertIsNone(code)
        self.assertEqual(out["after"], [7])
        call.assert_not_called()

    def test_ambiguous_or_pointless_edits_fail(self):
        for kw in ({}, {"ids": "1", "clear": True}, {"ids": "1", "add": "2"}, {"remove": "9"}, {"ids": "2,1"}):
            with self.subTest(kw=kw):
                _, code, call = self._run(**kw)
                self.assertEqual(code, 1)
                call.assert_not_called()


class CliWiring(unittest.TestCase):
    def test_every_subcommand_defines_json_once(self):
        path = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "sklik", "cli.py")
        with open(path, encoding="utf-8") as f:
            src = f.read()
        for block in re.split(r"(?=^    p = subparsers\.add_parser\()", src, flags=re.M)[1:]:
            name = re.search(r'"([\w-]+)"', block)[1]
            self.assertEqual(block.count('"--json", **json_kwargs'), 1, name)


if __name__ == "__main__":
    unittest.main()
