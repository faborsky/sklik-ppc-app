"""Offline tests for shop-items-cpc (PATCH /nakupy/shop-items/)."""
from __future__ import annotations

import json
import os
import sys
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from sklik.commands import nakupy  # noqa: E402
from test_fixes import ns, run  # noqa: E402

BASE = dict(premise_id=9, item_id=None, search_cpc=None, product_cpc=None,
            items_json=None, dry_run=False, confirm=False)


class TestShopItemsCpc(unittest.TestCase):
    def _run(self, known=("A", "B"), **kw):
        calls = []

        def fake(method, path, params=None, body=None):
            calls.append((method, params, body))
            if method == "GET":
                return {"items": [{"itemId": i, "maxCpcSearch": 2.0, "minCpc": 1.5, "name": i}
                                  for i in params["itemId"] if i in known]}
            return None
        with mock.patch.object(nakupy.fenix, "resolve_premise", return_value=9), \
                mock.patch.object(nakupy.fenix, "call", side_effect=fake):
            out, code = run(nakupy.cmd_shop_items_cpc, ns(**{**BASE, **kw}))
        return calls, out, code

    def test_without_confirm_sends_nothing(self):
        calls, _, code = self._run(item_id="A,B", search_cpc=3)
        self.assertEqual(code, 1)
        self.assertEqual({c[0] for c in calls}, {"GET"})

    def test_dry_run_preview(self):
        calls, out, code = self._run(item_id="A", search_cpc=3, dry_run=True)
        self.assertIsNone(code)
        self.assertEqual({c[0] for c in calls}, {"GET"})
        self.assertEqual(json.loads(out)["items"][0]["searchMaxCpcBefore"], 2.0)

    def test_confirm_patches_in_batches_of_50(self):
        ids = [f"i{n}" for n in range(60)]
        calls, out, code = self._run(known=ids, item_id=",".join(ids), product_cpc=4.567,
                                     confirm=True)
        self.assertIsNone(code)
        patches = [c for c in calls if c[0] == "PATCH"]
        self.assertEqual([len(c[2]["items"]) for c in patches], [50, 10])
        self.assertEqual(patches[0][2]["items"][0], {"id": "i0", "productMaxCpc": 4.57})

    def test_unknown_item_stops_before_write(self):
        calls, _, code = self._run(item_id="A,X", search_cpc=3, confirm=True)
        self.assertEqual(code, 1)
        self.assertNotIn("PATCH", [c[0] for c in calls])

    def test_items_json(self):
        calls, _, _ = self._run(items_json='[{"id": "A", "searchMaxCpc": 5}, {"id": "B", "productMaxCpc": 6}]',
                                confirm=True)
        body = [c for c in calls if c[0] == "PATCH"][0][2]
        self.assertEqual(body["items"], [{"id": "A", "searchMaxCpc": 5.0}, {"id": "B", "productMaxCpc": 6.0}])


if __name__ == "__main__":
    unittest.main()
