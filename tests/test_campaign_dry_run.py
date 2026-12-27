"""Offline tests: campaign-create / campaign-update --dry-run go to campaigns.check."""
from __future__ import annotations

import json
import os
import sys
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from sklik.commands import campaigns  # noqa: E402
from test_fixes import ns, run  # noqa: E402

CREATE = dict(name="N", day_budget=100.0, type="fulltext", status=None, regions=None,
              device_bids=None, ad_selection=None, start_date=None, end_date=None)
UPDATE = dict(campaign_id=5, name=None, day_budget=50.0, status=None, regions=None,
              device_bids=None, schedule_json=None, ad_selection=None,
              start_date=None, end_date=None)


class TestCampaignDryRun(unittest.TestCase):
    def test_create_dry_run_checks_and_does_not_create(self):
        with mock.patch.object(campaigns, "_api_call", return_value={"status": 200}) as call:
            out, code = run(campaigns.cmd_campaign_create, ns(dry_run=True, **CREATE))
        self.assertIsNone(code)
        self.assertEqual([c.args[0] for c in call.call_args_list], ["campaigns.check"])
        self.assertEqual(call.call_args.args[1][0][0]["dayBudget"], 10000)
        self.assertTrue(json.loads(out)["valid"])

    def test_update_dry_run_sends_id_and_type(self):
        with mock.patch.object(campaigns, "_lookup_campaign_type", return_value="context"), \
                mock.patch.object(campaigns, "_api_call", return_value={"status": 200}) as call:
            run(campaigns.cmd_campaign_update, ns(dry_run=True, **UPDATE))
        self.assertEqual([c.args[0] for c in call.call_args_list], ["campaigns.check"])
        self.assertEqual(call.call_args.args[1][0][0],
                         {"id": 5, "type": "context", "dayBudget": 5000})

    def test_invalid_fails(self):
        bad = {"status": 406, "statusMessage": "Bad values",
               "diagnostics": [{"field": "dayBudget", "id": "campaign_dayBudget_is_too_low"}]}
        with mock.patch.object(campaigns, "_api_call", return_value=bad):
            _, code = run(campaigns.cmd_campaign_create, ns(dry_run=True, **CREATE))
        self.assertEqual(code, 1)

    def test_without_dry_run_creates(self):
        with mock.patch.object(campaigns, "_api_call", return_value={"campaignIds": [9]}) as call:
            run(campaigns.cmd_campaign_create, ns(dry_run=False, **CREATE))
        self.assertEqual(call.call_args.args[0], "campaigns.create")

    def test_status_only_update_sends_nothing_and_says_so(self):
        upd = dict(UPDATE, day_budget=None, status="suspend")
        with mock.patch.object(campaigns, "_lookup_campaign_type", return_value="context"), \
                mock.patch.object(campaigns, "_api_call") as call:
            out, code = run(campaigns.cmd_campaign_update, ns(dry_run=True, **upd))
        self.assertIsNone(code)
        call.assert_not_called()
        self.assertEqual(json.loads(out)["notChecked"], {"status": "suspend"})

    def test_status_is_left_out_of_the_check(self):
        upd = dict(UPDATE, status="suspend")
        with mock.patch.object(campaigns, "_lookup_campaign_type", return_value="context"), \
                mock.patch.object(campaigns, "_api_call", return_value={"status": 200}) as call:
            out, _ = run(campaigns.cmd_campaign_update, ns(dry_run=True, **upd))
        self.assertEqual(call.call_args.args[1][0][0],
                         {"id": 5, "type": "context", "dayBudget": 5000})
        self.assertEqual(json.loads(out)["notChecked"], {"status": "suspend"})

    def test_create_with_status_checks_without_it(self):
        with mock.patch.object(campaigns, "_api_call", return_value={"status": 200}) as call:
            run(campaigns.cmd_campaign_create, ns(dry_run=True, **dict(CREATE, status="suspend")))
        self.assertNotIn("status", call.call_args.args[1][0][0])


if __name__ == "__main__":
    unittest.main()
