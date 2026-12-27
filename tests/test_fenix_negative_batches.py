"""Offline tests: --keywords-json batches in fenix-negative-add / -remove."""
from __future__ import annotations

import json
import os
import sys
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from sklik.commands import fenix_sklik  # noqa: E402
from test_fixes import ns, run  # noqa: E402

BASE = dict(campaign_id=7, group_id=None, name=None, keywords_json=None,
            match_type="negativePhrase", network=None, dry_run=False, confirm=True)
EXISTING = [{"name": "zdarma", "matchType": "negativePhrase", "network": "context"}]


class TestFenixNegativeBatches(unittest.TestCase):
    def _run(self, fn, existing=EXISTING, **kw):
        with mock.patch.object(fenix_sklik.fenix, "fetch_all_offset", return_value=existing), \
                mock.patch.object(fenix_sklik.fenix, "call", return_value=None) as call:
            out, code = run(fn, ns(**{**BASE, **kw}))
        return call, out, code

    def test_add_batch_skips_duplicates(self):
        call, out, code = self._run(fenix_sklik.cmd_fenix_negative_add,
                                    keywords_json='["zdarma", "pdf", {"name": "PDF", "matchType": "negativePhrase"}]')
        self.assertIsNone(code)
        self.assertEqual(call.call_args.kwargs["body"]["negativeKeywords"],
                         [{"name": "pdf", "matchType": "negativePhrase"}])
        res = json.loads(out)
        self.assertEqual(res["added"], 1)
        self.assertEqual([i["name"] for i in res["alreadyPresent"]], ["zdarma"])

    def test_add_in_other_network_is_not_a_duplicate(self):
        call, _, _ = self._run(fenix_sklik.cmd_fenix_negative_add, name="zdarma", network="fulltext")
        self.assertEqual(call.call_args.kwargs["body"]["network"], "fulltext")

    def test_add_nothing_new_sends_nothing(self):
        call, out, code = self._run(fenix_sklik.cmd_fenix_negative_add, name="zdarma")
        self.assertIsNone(code)
        call.assert_not_called()
        self.assertEqual(json.loads(out)["added"], 0)

    def test_remove_batch_reports_not_found(self):
        call, out, _ = self._run(fenix_sklik.cmd_fenix_negative_remove,
                                 keywords_json='[{"name": "zdarma", "matchType": "negativePhrase"}, {"name": "neni", "matchType": "negativeExact"}]')
        self.assertEqual(call.call_args.args[1], "/sklik/campaigns/7/negative-keywords/delete")
        self.assertEqual(call.call_args.kwargs["body"]["negativeKeywords"],
                         [{"name": "zdarma", "matchType": "negativePhrase"}])
        self.assertEqual([i["name"] for i in json.loads(out)["notFound"]], ["neni"])

    def test_remove_name_needs_match_type_and_nothing_found_fails(self):
        call, _, code = self._run(fenix_sklik.cmd_fenix_negative_remove, name="x", match_type=None)
        self.assertEqual(code, 1)
        call, _, code = self._run(fenix_sklik.cmd_fenix_negative_remove, name="x", match_type="negativeExact")
        self.assertEqual(code, 1)
        call.assert_not_called()

    def test_broad_alias(self):
        call, _, _ = self._run(fenix_sklik.cmd_fenix_negative_add, existing=[],
                               keywords_json='[{"name": "a", "matchType": "negativeBroad"}]')
        self.assertEqual(call.call_args.kwargs["body"]["negativeKeywords"][0]["matchType"], "negative")


if __name__ == "__main__":
    unittest.main()
