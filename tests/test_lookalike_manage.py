"""Offline tests: lookalike-update / -remove / -restore."""
from __future__ import annotations

import os
import sys
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from sklik.commands import retargeting  # noqa: E402
from test_fixes import ns, run  # noqa: E402


class TestLookalikeManage(unittest.TestCase):
    def test_update_payload(self):
        with mock.patch.object(retargeting, "_api_call", return_value={}) as call:
            run(retargeting.cmd_lookalike_update,
                ns(list_id=5, name="N", description=None, status="suspend", accuracy="high",
                   source_list_id=9))
        self.assertEqual(call.call_args.args[0], "retargeting.lookalikes.update")
        self.assertEqual(call.call_args.args[1], [[{"retargetingListId": 5, "name": "N",
                                                    "status": "suspend", "accuracy": "high",
                                                    "sourceRetargetingList": {"id": 9}}]])

    def test_update_needs_a_field(self):
        with mock.patch.object(retargeting, "_api_call") as call:
            _, code = run(retargeting.cmd_lookalike_update,
                          ns(list_id=5, name=None, description=None, status=None,
                             accuracy=None, source_list_id=None))
        self.assertEqual(code, 1)
        call.assert_not_called()

    def test_remove_needs_confirm_and_takes_ids(self):
        with mock.patch.object(retargeting, "_api_call", return_value={"numberOfRemoved": 2}) as call:
            _, code = run(retargeting.cmd_lookalike_remove, ns(list_id="1,2", confirm=False))
            self.assertEqual(code, 1)
            call.assert_not_called()
            run(retargeting.cmd_lookalike_remove, ns(list_id="1,2", confirm=True))
        self.assertEqual(call.call_args.args[1], [[1, 2]])

    def test_restore(self):
        with mock.patch.object(retargeting, "_api_call", return_value={"numberOfRestored": 1}) as call:
            run(retargeting.cmd_lookalike_restore, ns(list_id="3"))
        self.assertEqual(call.call_args.args[:2], ("retargeting.lookalikes.restore", [[3]]))


if __name__ == "__main__":
    unittest.main()
