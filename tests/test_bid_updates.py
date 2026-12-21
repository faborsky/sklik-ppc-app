"""Offline tests: targeting-update, placement-update, retargeting-attached-update."""
from __future__ import annotations

import os
import sys
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from sklik.commands import display_targeting, placements, retargeting  # noqa: E402
from test_fixes import ns, run  # noqa: E402

BID = dict(cpc=None, default_cpc=False, cpm=None, default_cpm=False, status=None)


class TestBidUpdates(unittest.TestCase):
    def test_targeting_update_per_type(self):
        for t, ns_name, field in (("interest", "interests", "interestId"),
                                  ("theme", "themes", "themeId"),
                                  ("intend", "intends", "intendId")):
            with mock.patch.object(display_targeting, "_api_call", return_value={"count": 1}) as call:
                run(display_targeting.cmd_targeting_update, ns(type=t, id=7, **{**BID, "cpc": 4.5}))
            self.assertEqual(call.call_args.args[0], f"{ns_name}.update")
            self.assertEqual(call.call_args.args[1], [[{field: 7, "cpc": 450}]])

    def test_placement_default_cpc_is_null(self):
        with mock.patch.object(placements, "_api_call", return_value={"count": 1}) as call:
            run(placements.cmd_placement_update, ns(pattern_id=3, **{**BID, "default_cpc": True,
                                                                     "status": "suspend"}))
        self.assertEqual(call.call_args.args[0], "patterns.update")
        self.assertEqual(call.call_args.args[1], [[{"id": 3, "cpc": None, "status": "suspend"}]])

    def test_retargeting_attached_update(self):
        with mock.patch.object(retargeting, "_api_call", return_value={"count": 1}) as call:
            run(retargeting.cmd_retargeting_attached_update,
                ns(list_id=1, group_id=2, **{**BID, "cpm": 30.0}))
        self.assertEqual(call.call_args.args[0], "retargeting.group.lists.update")
        self.assertEqual(call.call_args.args[1], [[{"listId": 1, "groupId": 2, "cpt": 3000}]])

    def test_nothing_or_conflicting_flags_fail(self):
        with mock.patch.object(placements, "_api_call") as call:
            _, code = run(placements.cmd_placement_update, ns(pattern_id=3, **BID))
            self.assertEqual(code, 1)
            _, code = run(placements.cmd_placement_update,
                          ns(pattern_id=3, **{**BID, "cpc": 2.0, "default_cpc": True}))
            self.assertEqual(code, 1)
        call.assert_not_called()


if __name__ == "__main__":
    unittest.main()
