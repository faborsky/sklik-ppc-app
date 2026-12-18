"""Offline tests for `lookalikes` and the ad-stats row label.

No network: `_api_call` is patched. Run from the project root:

    python -m unittest discover -s tests -v
"""
from __future__ import annotations

import argparse
import contextlib
import io
import json
import os
import sys
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import sklik.api as api  # noqa: E402
from sklik.commands import ads  # noqa: E402
from sklik.commands import retargeting as rt  # noqa: E402

LIST = {"lookalikes": [
    {"lookalikeId": 11, "name": "LAL buyers", "status": "active", "deleted": False},
    {"lookalikeId": 12, "name": "LAL old", "status": "active", "deleted": True},
]}
GET = {"lookalikes": [{"lookalikeId": 11, "attributes": {
    "users": 0, "accuracy": "medium", "createDate": "20260101T00:00:00+0100",
    "sourceRetargetingList": [{"id": 500, "type": "normal"}]}}]}


def fake_call(method, params, user_id=None, **kw):
    if method == "retargeting.lookalikes.list":
        return LIST
    if method == "retargeting.lookalikes.get":
        return {"lookalikes": [d for d in GET["lookalikes"] if d["lookalikeId"] in params[0]]}
    raise AssertionError(f"unexpected call {method}")


def run(args: argparse.Namespace) -> str:
    api.set_json_output(bool(args.json))
    out = io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(io.StringIO()), \
            mock.patch.object(rt, "_api_call", side_effect=fake_call):
        rt.cmd_lookalikes(args)
    api.set_json_output(False)
    return out.getvalue()


class TestLookalikes(unittest.TestCase):
    def test_json_joins_list_and_detail_and_skips_deleted(self):
        rows = json.loads(run(argparse.Namespace(json=True, user_id=None, include_deleted=False)))
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["lookalikeId"], 11)
        self.assertEqual(rows[0]["users"], 0)
        self.assertEqual(rows[0]["accuracy"], "medium")
        self.assertEqual(rows[0]["sourceListIds"], [500])

    def test_include_deleted_keeps_row_without_detail(self):
        rows = json.loads(run(argparse.Namespace(json=True, user_id=None, include_deleted=True)))
        self.assertEqual([r["lookalikeId"] for r in rows], [11, 12])
        self.assertIsNone(rows[1]["users"])

    def test_human_output_warns_on_zero_users(self):
        out = run(argparse.Namespace(json=False, user_id=None, include_deleted=False))
        self.assertIn("LAL buyers", out)
        self.assertIn("model has not run", out)


class TestAdStatsLabel(unittest.TestCase):
    def test_text_ad_keeps_headlines(self):
        self.assertEqual(ads._ad_stats_label({"headline1": "A", "headline2": "B"}), "A | B")

    def test_banner_without_headlines_shows_type(self):
        self.assertEqual(ads._ad_stats_label({"headline1": None, "headline2": None,
                                              "adType": "image"}), "[image]")

    def test_missing_everything(self):
        self.assertEqual(ads._ad_stats_label({}), "[ad]")


if __name__ == "__main__":
    unittest.main()
