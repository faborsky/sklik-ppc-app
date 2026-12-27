"""Offline tests for fenix-group-update."""
from __future__ import annotations

import os
import sys
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from sklik.commands import fenix_sklik  # noqa: E402
from test_fixes import ns, run  # noqa: E402

BASE = dict(campaign_id=1, group_id=2, name=None, status=None, cpc=None, cpm=None,
            capping_max=None, capping_period=None, capping_min_delay=None,
            capping_min_delay_period=None, dry_run=False)


class TestFenixGroupUpdate(unittest.TestCase):
    def _run(self, **kw):
        with mock.patch.object(fenix_sklik.fenix, "call", return_value=None) as call:
            out, code = run(fenix_sklik.cmd_fenix_group_update, ns(**{**BASE, **kw}))
        return call, code

    def test_cpc_in_halere_and_path(self):
        call, code = self._run(cpc=4.5, status="suspend")
        self.assertIsNone(code)
        args = call.call_args
        self.assertEqual(args.args[1], "/sklik/campaigns/1/groups/2/")
        self.assertEqual(args.kwargs["body"], {"status": "suspend", "cpc": 450})

    def test_capping_pairs(self):
        _, code = self._run(capping_max=5)
        self.assertEqual(code, 1)
        call, _ = self._run(capping_max=5, capping_period="daily")
        self.assertEqual(call.call_args.kwargs["body"]["capping"],
                         {"maxImpressions": 5, "maxImpressionsPeriod": "daily"})

    def test_dry_run_with_capping_validates_the_rest_only(self):
        call, _ = self._run(cpc=4, capping_max=5, capping_period="daily", dry_run=True)
        self.assertEqual(call.call_count, 1)
        self.assertEqual(call.call_args.args[2], {"dryRun": "true"})
        self.assertNotIn("capping", call.call_args.kwargs["body"])

    def test_nothing_to_update(self):
        call, code = self._run()
        self.assertEqual(code, 1)
        call.assert_not_called()


if __name__ == "__main__":
    unittest.main()
