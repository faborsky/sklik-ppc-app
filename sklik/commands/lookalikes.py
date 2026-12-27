"""Lookalike audiences (`retargeting.lookalikes.*`) — a namespace of their own:
`retargeting.lists.*` neither lists nor removes them."""
from __future__ import annotations

import argparse

from sklik.api import _api_call, _fail_msg
from sklik.args import _parse_ids
from sklik.formatting import _output_json


def cmd_lookalikes(args: argparse.Namespace) -> None:
    """List lookalike audiences with their size, accuracy and source list.

    Lookalikes are not returned by `retargeting.lists.list` / `.get` (both come
    back empty for a lookalike ID), only by `retargeting.lookalikes.list` /
    `.get`. `users` = 0 usually means the model has not run: it needs the
    lookalike and its source list attached to an active ad group.
    """
    uid = getattr(args, "user_id", None)
    data = _api_call("retargeting.lookalikes.list", [], uid)
    rows = data.get("lookalikes", []) or []
    if not getattr(args, "include_deleted", False):
        rows = [r for r in rows if not r.get("deleted")]
    details: dict = {}
    ids = [r.get("lookalikeId") for r in rows if r.get("lookalikeId") is not None]
    for i in range(0, len(ids), 100):
        got = _api_call("retargeting.lookalikes.get", [ids[i:i + 100]], uid)
        for d in got.get("lookalikes", []) or []:
            details[d.get("lookalikeId")] = d.get("attributes") or {}
    out = []
    for r in rows:
        a = details.get(r.get("lookalikeId"), {})
        out.append({
            "lookalikeId": r.get("lookalikeId"),
            "name": r.get("name"),
            "status": r.get("status"),
            "deleted": r.get("deleted"),
            "users": a.get("users"),
            "accuracy": a.get("accuracy"),
            "sourceListIds": [s.get("id") for s in a.get("sourceRetargetingList") or []],
            "createDate": a.get("createDate"),
        })
    if args.json:
        _output_json(out)
        return
    if not out:
        print("No lookalike audiences found.")
        return
    print(f"{'ID':<12} {'Name':<40} {'Status':<8} {'Accuracy':<9} {'Users':>9}  Source list(s)")
    print("-" * 100)
    for r in out:
        users = r["users"] if r["users"] is not None else "?"
        src = ", ".join(str(x) for x in r["sourceListIds"]) or "?"
        print(f"{r['lookalikeId'] or '':<12} {(r['name'] or '')[:39]:<40} {r['status'] or '':<8} "
              f"{r['accuracy'] or '':<9} {users:>9}  {src}")
    if any(r["users"] == 0 for r in out):
        print("\nUsers 0 = model has not run yet: attach the lookalike AND its source list "
              "to an active ad group.")


def cmd_lookalike_create(args: argparse.Namespace) -> None:
    """Create a lookalike retargeting list (retargeting.lookalikes.create).

    The source list must be of a supported type; Sklik models the audience only while
    both the lookalike and the source list are attached to an active ad group."""
    item: dict = {
        "name": args.name,
        "accuracy": args.accuracy,
        "sourceRetargetingList": {"id": args.source_list_id},
    }
    if args.description:
        item["description"] = args.description

    data = _api_call("retargeting.lookalikes.create", [[item]], getattr(args, "user_id", None))
    ids = data.get("listIds", [])

    if args.json:
        _output_json({"listIds": ids})
    else:
        print(f"Lookalike list created: ID {ids[0] if ids else '?'} (source {args.source_list_id}, "
              f"accuracy {args.accuracy})")


def cmd_lookalike_update(args: argparse.Namespace) -> None:
    """Rename, re-describe, pause/resume or re-tune a lookalike audience
    (retargeting.lookalikes.update): name, description, status, accuracy, source list."""
    item: dict = {"retargetingListId": args.list_id}
    if args.name:
        item["name"] = args.name
    if args.description is not None:
        item["description"] = args.description
    if args.status:
        item["status"] = args.status
    if args.accuracy:
        item["accuracy"] = args.accuracy
    if args.source_list_id:
        item["sourceRetargetingList"] = {"id": args.source_list_id}
    if len(item) == 1:
        _fail_msg("Nothing to change — give --name, --description, --status, --accuracy or --source-list-id.")
    _api_call("retargeting.lookalikes.update", [[item]], getattr(args, "user_id", None))
    if args.json:
        _output_json({"updated": True, "sent": item})
    else:
        print(f"Lookalike {args.list_id} updated: "
              + ", ".join(f"{k}={v}" for k, v in item.items() if k != "retargetingListId"))


def cmd_lookalike_remove(args: argparse.Namespace) -> None:
    """Remove lookalike audiences (retargeting.lookalikes.remove; restorable)."""
    if not args.confirm:
        _fail_msg("Requires --confirm flag.")
    ids = _parse_ids(args.list_id, "--list-id")
    data = _api_call("retargeting.lookalikes.remove", [ids], getattr(args, "user_id", None))
    if args.json:
        _output_json({"removed": ids, "count": data.get("numberOfRemoved")})
    else:
        print(f"Removed {data.get('numberOfRemoved', len(ids))} lookalike(s): {', '.join(map(str, ids))} "
              f"(lookalike-restore brings them back).")


def cmd_lookalike_restore(args: argparse.Namespace) -> None:
    """Restore removed lookalike audiences (retargeting.lookalikes.restore)."""
    ids = _parse_ids(args.list_id, "--list-id")
    data = _api_call("retargeting.lookalikes.restore", [ids], getattr(args, "user_id", None))
    if args.json:
        _output_json({"restored": ids, "count": data.get("numberOfRestored")})
    else:
        print(f"Restored {data.get('numberOfRestored', len(ids))} lookalike(s): {', '.join(map(str, ids))}.")
