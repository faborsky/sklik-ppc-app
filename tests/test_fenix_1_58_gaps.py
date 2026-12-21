"""Offline tests: listing statistics/filters, account-level sitelinks,
Nákupy categories/products and SEM IDs (Fénix 1.51-1.58)."""
from __future__ import annotations

import json
import os
import sys
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from sklik.commands import fenix_sklik, nakupy, sem  # noqa: E402
from test_fixes import ns, run  # noqa: E402


class TestStatsParams(unittest.TestCase):
    def test_money_condition_in_czk_becomes_halere(self):
        p = fenix_sklik._stats_params(ns(stats_from="2026-11-01", stats_to="2026-11-30",
                                         where=["totalMoney:gt:1000", "pno:lt:0.15", "clicks:gt:100"]))
        self.assertEqual(p["statisticConditions"],
                         ["totalMoney:gt:100000", "pno:lt:0.15", "clicks:gt:100"])
        self.assertEqual(p["statisticsDateFrom"], "2026-11-01")

    def test_unused_is_empty_and_bad_operator_fails(self):
        self.assertEqual(fenix_sklik._stats_params(ns(stats_from=None, stats_to=None, where=None)), {})
        with self.assertRaises(SystemExit):
            fenix_sklik._stats_params(ns(stats_from=None, stats_to=None, where=["pno:eq:1"]))

    def test_campaigns_listing_asks_for_stat_attrs(self):
        with mock.patch.object(fenix_sklik.fenix, "fetch_all_offset", return_value=[]) as f:
            run(fenix_sklik.cmd_fenix_campaigns,
                ns(status=None, stats_from="2026-11-01", stats_to="2026-11-30", where=None))
        params = f.call_args.args[1]
        self.assertIn("totalMoney", params["a"])
        self.assertEqual(params["statisticsDateTo"], "2026-11-30")


class TestAccountSitelinks(unittest.TestCase):
    def _run(self, current, **kw):
        calls = []

        def fetch(path, params):
            return [{"id": i} for i in current]

        def call(method, path, params=None, body=None):
            calls.append((method, body))
        base = dict(ids=None, add=None, remove=None, clear=False, dry_run=False, confirm=False)
        with mock.patch.object(fenix_sklik.fenix, "fetch_all_offset", side_effect=fetch), \
                mock.patch.object(fenix_sklik.fenix, "call", side_effect=call):
            out, code = run(fenix_sklik.cmd_fenix_sitelinks_account_set, ns(**{**base, **kw}))
        return calls, out, code

    def test_preview_without_confirm(self):
        calls, out, code = self._run([1], add="2")
        self.assertEqual(code, 1)
        self.assertEqual(calls, [])
        self.assertEqual(json.loads(out)["after"], [1, 2])

    def test_add_keeps_current(self):
        calls, _, _ = self._run([1], add="2", confirm=True)
        self.assertEqual(calls, [("PUT", {"sitelinkIds": [1, 2]})])

    def test_clear_and_no_change(self):
        calls, _, _ = self._run([1, 2], clear=True, confirm=True)
        self.assertEqual(calls, [("PUT", {"sitelinkIds": []})])
        calls, _, code = self._run([1], add="1", confirm=True)
        self.assertEqual(code, 1)
        self.assertEqual(calls, [])


class TestSemIds(unittest.TestCase):
    def test_private_id_never_printed(self):
        resp = {"items": [{"publicSemId": "pub", "privateSemId": "SECRET", "premiseId": None}]}
        with mock.patch.object(sem.fenix, "call", return_value=resp):
            out, _ = run(sem.cmd_sem_ids, ns())
        self.assertNotIn("SECRET", out)
        self.assertTrue(json.loads(out)[0]["hasPrivateSemId"])


class TestNakupyRefData(unittest.TestCase):
    def test_products_limit(self):
        with mock.patch.object(nakupy.fenix, "resolve_premise", return_value=1), \
                mock.patch.object(nakupy.fenix, "call") as call:
            _, code = run(nakupy.cmd_nakupy_products,
                          ns(premise_id=1, product_id=",".join(str(i) for i in range(11))))
        self.assertEqual(code, 1)
        call.assert_not_called()

    def test_category_tree_search(self):
        tree = {"items": [{"categoryId": 1, "name": "Dětské zboží", "children": [
            {"categoryId": 2, "name": "Hračky", "children": []}]}]}
        with mock.patch.object(nakupy.fenix, "resolve_premise", return_value=1), \
                mock.patch.object(nakupy.fenix, "call", return_value=tree):
            out, _ = run(nakupy.cmd_nakupy_categories,
                         ns(premise_id=1, category_id=None, parameters=False, search="hračky",
                            depth=99, json=False))
        self.assertIn("Hračky", out)


if __name__ == "__main__":
    unittest.main()
