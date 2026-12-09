"""Offline tests: account --user-id, global --json, retargeting-remove --rename-first,
auction-type labels in nakupy-campaigns."""
from __future__ import annotations

import os
import sys
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from sklik.commands import account, nakupy, retargeting  # noqa: E402
from test_fixes import ns, run  # noqa: E402

CLIENT = {"user": {"userId": 1, "username": "agentura"},
          "foreignAccounts": [{"userId": 42, "username": "klient", "access": "rw",
                               "walletCredit": 10000}]}


class TestAccountUserId(unittest.TestCase):
    def test_client_get_without_user_id(self):
        with mock.patch.object(account, "_api_call", return_value=CLIENT) as call:
            run(account.cmd_account, ns(user_id=42, json=True))
        self.assertEqual(call.call_args.args, ("client.get", []))
        self.assertNotIn("user_id", call.call_args.kwargs)

    def test_picks_managed_account(self):
        with mock.patch.object(account, "_api_call", return_value=CLIENT):
            out, code = run(account.cmd_account, ns(user_id=42, json=True))
        self.assertIsNone(code)
        self.assertIn('"klient"', out)
        self.assertNotIn('"agentura"', out)

    def test_unknown_user_id_fails(self):
        with mock.patch.object(account, "_api_call", return_value=CLIENT):
            _, code = run(account.cmd_account, ns(user_id=999, json=True))
        self.assertEqual(code, 1)


class TestGlobalJson(unittest.TestCase):
    def _parse(self, argv):
        from sklik import cli
        captured = {}

        def stop(args):
            captured["args"] = args
            raise SystemExit(0)

        with mock.patch.object(sys, "argv", ["sklik_cli.py"] + argv), \
                mock.patch.object(cli.api, "set_json_output",
                                  side_effect=lambda v: captured.setdefault("json", v)), \
                mock.patch.object(cli.api, "set_account", side_effect=stop), \
                mock.patch.object(cli, "_print_banner", lambda: None):
            with self.assertRaises(SystemExit):
                cli.main()
        return captured

    def test_json_before_subcommand(self):
        self.assertTrue(self._parse(["--json", "account"])["json"])

    def test_json_after_subcommand(self):
        self.assertTrue(self._parse(["account", "--json"])["json"])

    def test_no_json(self):
        self.assertFalse(self._parse(["account"])["json"])


class TestRetargetingRenameFirst(unittest.TestCase):
    def test_rename_then_remove(self):
        calls = []

        def fake(method, params, uid=None):
            calls.append((method, params))
            if method == "retargeting.lists.get":
                return {"lists": [{"listId": 7, "attributes": {"name": "Košík 30d"}}]}
            return {}

        with mock.patch.object(retargeting, "_api_call", side_effect=fake):
            run(retargeting.cmd_retargeting_remove,
                ns(list_id=7, confirm=True, rename_first=True, json=True, user_id=None))
        methods = [c[0] for c in calls]
        self.assertEqual(methods, ["retargeting.lists.get", "retargeting.lists.update",
                                   "retargeting.lists.remove"])
        self.assertEqual(calls[1][1][0][0]["attributes"]["name"], "ZRUŠENO Košík 30d")

    def test_without_flag_only_removes(self):
        with mock.patch.object(retargeting, "_api_call", return_value={}) as call:
            run(retargeting.cmd_retargeting_remove,
                ns(list_id=7, confirm=True, rename_first=False, json=True, user_id=None))
        self.assertEqual(call.call_args.args[0], "retargeting.lists.remove")
        self.assertEqual(call.call_count, 1)


class TestAuctionTypeLabels(unittest.TestCase):
    def test_labels(self):
        self.assertEqual(nakupy._PRODUCT_TYPE_UI["offer"], "Vyhledávání")
        self.assertEqual(nakupy._PRODUCT_TYPE_UI["detail"], "Produkt - doporučené")


if __name__ == "__main__":
    unittest.main()
