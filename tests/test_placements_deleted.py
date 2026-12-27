"""Offline tests: `placements` hides removed patterns unless --include-deleted."""
from __future__ import annotations

import json
import os
import sys
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from sklik.commands import placements  # noqa: E402
from test_fixes import ns, run  # noqa: E402

LIVE = [{"id": 1, "pattern": "a.cz", "status": "active", "group": {"id": 5, "name": "G"}}]
GONE = [{"id": 2, "pattern": "b.cz", "status": "active", "group": {"id": 5, "name": "G"}}]


def fake_report(entity, restriction, dfrom, dto, cols, user_id=None, warn_today=True):  # type: ignore[no-untyped-def]
    return GONE if restriction.get("isDeleted") else LIVE


class TestPlacementsDeleted(unittest.TestCase):
    def _run(self, **kw):
        args = ns(**{"group_id": None, "include_deleted": False, **kw})
        with mock.patch.object(placements, "_fetch_report", side_effect=fake_report) as rep:
            out, code = run(placements.cmd_placements, args)
        self.assertIsNone(code)
        return json.loads(out), rep

    def test_default_asks_for_live_only(self):
        out, rep = self._run()
        self.assertEqual([r["id"] for r in out], [1])
        self.assertEqual(rep.call_args_list[0].args[1], {"isDeleted": False})
        self.assertEqual(rep.call_count, 1)
        self.assertIs(out[0]["deleted"], False)

    def test_include_deleted_marks_removed(self):
        out, _ = self._run(include_deleted=True)
        self.assertEqual({r["id"]: r["deleted"] for r in out}, {1: False, 2: True})


if __name__ == "__main__":
    unittest.main()
