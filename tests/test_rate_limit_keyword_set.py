"""Offline tests: request-budget file under concurrency, keyword-set guard,
pulse window and movers.

No network: every API entry point is patched. Run from the project root:

    source venv/bin/activate && python -m unittest discover -s tests -v
"""
from __future__ import annotations

import argparse
import contextlib
import io
import json
import multiprocessing
import os
import sys
import tempfile
import time
import unittest
from datetime import datetime, timedelta
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import sklik.api as api  # noqa: E402
from sklik.commands import account, keywords  # noqa: E402


def ns(**kw: object) -> argparse.Namespace:
    kw.setdefault("json", True)
    kw.setdefault("user_id", None)
    return argparse.Namespace(**kw)


def run(fn, args: argparse.Namespace) -> tuple[str, int | None]:
    api.set_json_output(bool(getattr(args, "json", False)))
    out = io.StringIO()
    code = None
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(io.StringIO()):
        try:
            fn(args)
        except SystemExit as e:
            code = e.code
    return out.getvalue(), code


def _record_many(base_dir: str, account_name: str, n: int) -> None:
    api.BASE_DIR = base_dir
    api.ACTIVE_ACCOUNT = account_name
    for _ in range(n):
        api._record_request()


class RateBudgetFile(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.patches = [mock.patch.object(api, "BASE_DIR", self.tmp.name),
                        mock.patch.object(api, "ACTIVE_ACCOUNT", "t")]
        for p in self.patches:
            p.start()

    def tearDown(self) -> None:
        for p in self.patches:
            p.stop()
        self.tmp.cleanup()

    def test_parallel_processes_lose_no_request(self) -> None:
        procs = [multiprocessing.Process(target=_record_many, args=(self.tmp.name, "t", 40))
                 for _ in range(4)]
        for p in procs:
            p.start()
        for p in procs:
            p.join(60)
        self.assertEqual(len(api._load_rate_state()["requests"]), 160)

    def test_save_is_atomic_and_leaves_no_temp_file(self) -> None:
        api._save_rate_state({"requests": [1.0], "limits": None, "limits_fetched": 0})
        self.assertEqual(sorted(os.listdir(self.tmp.name)), [".rate_limit_t.json"])

    def test_throttle_rereads_after_sleep(self) -> None:
        """A process that slept must keep what others recorded meanwhile."""
        limits = {"minute": 2, "day": 1000, "page": 100}
        now = time.time()
        api._save_rate_state({"requests": [now - 59.0, now - 58.0],
                              "limits": limits, "limits_fetched": now})

        def fake_sleep(_s: float) -> None:
            # another process records 5 requests while we sleep; the window frees up
            st = api._load_rate_state()
            st["requests"] = [time.time() - 61] * 5
            api._save_rate_state(st)

        with mock.patch.object(api, "RATE_LIMIT_SAFETY", 1.0), \
             mock.patch.object(api.time, "sleep", side_effect=fake_sleep), \
             contextlib.redirect_stderr(io.StringIO()):
            api._throttle_request(None)
        self.assertEqual(len(api._load_rate_state()["requests"]), 5)

    def test_future_timestamps_are_dropped(self) -> None:
        now = time.time()
        self.assertEqual(api._prune([now + 3600, now - 10, now - 90000], now), [now - 10])


class KeywordSetGuard(unittest.TestCase):
    def test_remove_others_needs_confirm(self) -> None:
        with mock.patch.object(keywords, "_api_call") as call:
            out, code = run(keywords.cmd_keyword_set, ns(
                group_id=1, keywords_json='["a"]', remove_others=True, confirm=False))
        self.assertEqual(code, 1)
        self.assertIn("--confirm", json.loads(out)["error"]["message"])
        call.assert_not_called()

    def test_empty_payload_refused(self) -> None:
        with mock.patch.object(keywords, "_api_call") as call:
            _, code = run(keywords.cmd_keyword_set, ns(
                group_id=1, keywords_json="[]", remove_others=False, confirm=False))
        self.assertEqual(code, 1)
        call.assert_not_called()

    def test_remove_others_with_confirm_sends(self) -> None:
        with mock.patch.object(keywords, "_api_call", return_value={"keywordIds": [5]}) as call:
            _, code = run(keywords.cmd_keyword_set, ns(
                group_id=1, keywords_json='["a"]', remove_others=True, confirm=True))
        self.assertIsNone(code)
        self.assertIs(call.call_args[0][1][2], True)


def _camp(cid: int, name: str, impr: int, cost: int) -> dict:
    return {"id": cid, "name": name, "stats": [{"impressions": impr, "clicks": 0,
            "totalMoney": cost, "conversions": 0, "conversionValue": 0}]}


class Pulse(unittest.TestCase):
    def _run(self, **kw: object) -> tuple[dict, list]:
        calls: list = []
        cur = [_camp(1, "Live", 100, 1000), _camp(2, "Stopped", 0, 0)]
        prev = [_camp(1, "Live", 100, 1000), _camp(2, "Stopped", 500, 90000)]

        def fake_report(entity, restr, dfrom, dto, cols, user_id=None, warn_today=True):  # type: ignore[no-untyped-def]
            calls.append((dfrom, dto))
            return cur if len(calls) == 1 else prev

        args = ns(account="t", days=7, date_from=None, date_to=None, no_compare=False,
                  include_today=False)
        for k, v in kw.items():
            setattr(args, k, v)
        with mock.patch.object(account, "_fetch_report", side_effect=fake_report), \
             mock.patch.object(account, "_api_call", return_value={}):
            out, code = run(account.cmd_pulse, args)
        self.assertIsNone(code)
        return json.loads(out), calls

    def test_window_ends_yesterday_by_default(self) -> None:
        data, _ = self._run()
        yesterday = (datetime.now() - timedelta(days=1)).strftime("%Y-%m-%d")
        self.assertEqual(data["period"]["to"], yesterday)

    def test_include_today(self) -> None:
        data, _ = self._run(include_today=True)
        self.assertEqual(data["period"]["to"], datetime.now().strftime("%Y-%m-%d"))

    def test_campaign_that_stopped_is_a_mover(self) -> None:
        data, _ = self._run()
        self.assertTrue(any(m.startswith("Stopped:") for m in data["movers"]), data["movers"])


if __name__ == "__main__":
    unittest.main()
