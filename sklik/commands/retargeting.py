"""Retargeting (audience list) commands."""
from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime, timedelta

from sklik.api import (_api_call, _fail, _fail_msg, _fetch_all,
                       _is_sem_blocked, _list_page_size)
from sklik.formatting import (
    _czk_to_halere, _halere_to_czk, _format_money,
    _output_json, _convert_stats_to_czk,
)
from sklik.reports import _fetch_report, STAT_COLUMNS



# ---------------------------------------------------------------------------
# Commands — Retargeting (audience lists for remarketing)
# ---------------------------------------------------------------------------
# A retargeting list defines an audience based on site-visit behaviour (URL
# conditions). Used to target/exclude past visitors in context campaigns.
# Note: list objects use `listId` (not `id`); the create payload nests the
# editable fields under `attributes`.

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


def cmd_retargeting(args: argparse.Namespace) -> None:
    """List retargeting (audience) lists; --detail adds size, membership and conditions."""
    uid = getattr(args, "user_id", None)
    # retargeting.lists.list takes only the user struct.
    data = _api_call("retargeting.lists.list", [], uid)
    lists = data.get("lists", [])
    out = [{
        "listId": lst.get("listId"),
        "name": lst.get("name"),
        "status": lst.get("status"),
        "deleted": lst.get("deleted"),
    } for lst in lists]

    # Audience size lives only in retargeting.lists.get (attributes.users). DRTG
    # product-visitor lists and SEM conversion lists are not returned by either method.
    if getattr(args, "detail", False) and out:
        details: dict = {}
        ids = [r["listId"] for r in out]
        for i in range(0, len(ids), 100):
            got = _api_call("retargeting.lists.get", [ids[i:i + 100]], uid)
            for lst in got.get("lists", []):
                details[lst.get("listId")] = lst
        for r in out:
            d = details.get(r["listId"], {})
            attrs = d.get("attributes") or {}
            r["users"] = attrs.get("users")
            r["membership"] = attrs.get("membership")
            r["takeAllUsers"] = attrs.get("takeAllUsers")
            r["conditionGroups"] = [[{"type": c.get("type"), "value": c.get("value")}
                                     for c in g.get("conditions", [])]
                                    for g in d.get("conditionGroups", [])]

    if args.json:
        _output_json(out)
        return
    if not out:
        print("No retargeting lists found.")
        return
    if getattr(args, "detail", False):
        print(f"{'List ID':<12} {'Name':<40} {'Status':<8} {'Days':>5} {'Users':>9}  Conditions")
        print("-" * 120)
        for r in out:
            cond = "all visitors" if r.get("takeAllUsers") else " AND ".join(
                "(" + " OR ".join(f"{c['type']} {c['value']}" for c in g) + ")"
                for g in r.get("conditionGroups", []))
            users = r.get("users") if r.get("users") is not None else "?"
            print(f"{r['listId'] or '':<12} {(r['name'] or '')[:39]:<40} {r['status'] or '':<8} "
                  f"{r.get('membership') or '':>5} {users:>9}  {cond[:60]}")
        return
    print(f"{'List ID':<12} {'Name':<40} {'Status'}")
    print("-" * 65)
    for r in out:
        print(f"{r['listId'] or '':<12} {r['name'] or '':<40} {r['status'] or ''}")


def cmd_retargeting_create(args: argparse.Namespace) -> None:
    """Create a retargeting list."""
    if args.conditions_json and args.take_all_users:
        print("ERROR: --take-all-users cannot be combined with --conditions-json "
              "(a take-all-users list has no URL conditions).", file=sys.stderr)
        sys.exit(1)

    attributes: dict = {
        "name": args.name,
        "membership": args.membership,
        "useHistoricData": args.use_historic,
        # If explicit URL conditions are given, the list is condition-based,
        # otherwise it captures all visitors of the retargeting code.
        "takeAllUsers": args.take_all_users if args.take_all_users is not None
        else (args.conditions_json is None),
    }
    if args.description:
        attributes["description"] = args.description

    lst: dict = {"attributes": attributes}
    if args.conditions_json:
        try:
            lst["conditionGroups"] = json.loads(args.conditions_json)
        except json.JSONDecodeError as e:
            print(f"ERROR: Invalid --conditions-json: {e}", file=sys.stderr)
            sys.exit(1)

    data = _api_call("retargeting.lists.create", [[lst]], getattr(args, "user_id", None))
    ids = data.get("listIds", [])

    if args.json:
        _output_json({"listIds": ids})
    else:
        print(f"Retargeting list created: ID {ids[0] if ids else '?'}")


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


def cmd_retargeting_update(args: argparse.Namespace) -> None:
    """Update a retargeting list (name / membership / description)."""
    attributes: dict = {}
    if args.name:
        attributes["name"] = args.name
    if args.membership is not None:
        attributes["membership"] = args.membership
    if args.description is not None:
        attributes["description"] = args.description

    if not attributes:
        print("ERROR: No fields to update. Use --name, --membership, or --description.", file=sys.stderr)
        sys.exit(1)

    _api_call("retargeting.lists.update", [[{
        "listId": args.list_id,
        "attributes": attributes,
    }]], getattr(args, "user_id", None))
    if args.json:
        _output_json({"updated": True, "listId": args.list_id})
    else:
        print(f"Retargeting list {args.list_id} updated.")


def cmd_retargeting_remove(args: argparse.Namespace) -> None:
    """Remove a retargeting list."""
    if not args.confirm:
        print("ERROR: Requires --confirm flag.", file=sys.stderr)
        sys.exit(1)

    uid = getattr(args, "user_id", None)
    renamed_to = None
    if getattr(args, "rename_first", False):
        # A removed list keeps its name reserved (406 retargeting_list_name_unique on a
        # later create with the same name), so free it before removing.
        got = _api_call("retargeting.lists.get", [[args.list_id]], uid)
        lst = (got.get("lists") or [{}])[0]
        name = (lst.get("attributes") or {}).get("name") or lst.get("name")
        if not name:
            print(f"ERROR: Cannot read the name of retargeting list {args.list_id}; "
                  "nothing was renamed or removed.", file=sys.stderr)
            sys.exit(1)
        if not name.startswith("ZRUŠENO "):
            renamed_to = f"ZRUŠENO {name}"
            _api_call("retargeting.lists.update", [[{
                "listId": args.list_id,
                "attributes": {"name": renamed_to},
            }]], uid)

    _api_call("retargeting.lists.remove", [[args.list_id]], uid)
    if args.json:
        out = {"removed": True, "listId": args.list_id}
        if renamed_to:
            out["renamedTo"] = renamed_to
        _output_json(out)
    else:
        if renamed_to:
            print(f"Retargeting list {args.list_id} renamed to '{renamed_to}'.")
        print(f"Retargeting list {args.list_id} removed.")


# ---------------------------------------------------------------------------
# Commands — Attaching audiences to ad groups (retargeting.group.lists.*)
# ---------------------------------------------------------------------------
# The attachment lives in its own namespace, not on the group object:
# add/remove take [{listId, groupId}, …]; list takes a plain array of group IDs.

def cmd_retargeting_attach(args: argparse.Namespace) -> None:
    """Attach a retargeting (audience) list to an ad group as targeting."""
    data = _api_call("retargeting.group.lists.add", [[{
        "listId": args.list_id,
        "groupId": args.group_id,
    }]], getattr(args, "user_id", None))

    if args.json:
        _output_json({"attached": True, "listId": args.list_id,
                      "groupId": args.group_id, "count": data.get("count")})
    else:
        print(f"Retargeting list {args.list_id} attached to group {args.group_id}.")


def cmd_retargeting_detach(args: argparse.Namespace) -> None:
    """Detach a retargeting list from an ad group."""
    if not args.confirm:
        print("ERROR: Requires --confirm flag.", file=sys.stderr)
        sys.exit(1)

    data = _api_call("retargeting.group.lists.remove", [[{
        "listId": args.list_id,
        "groupId": args.group_id,
    }]], getattr(args, "user_id", None))

    if args.json:
        _output_json({"detached": True, "listId": args.list_id,
                      "groupId": args.group_id, "count": data.get("count")})
    else:
        print(f"Retargeting list {args.list_id} detached from group {args.group_id}.")


def cmd_retargeting_exclude(args: argparse.Namespace) -> None:
    """Exclude an audience from a campaign or group (negative retargeting).

    Typical use: exclude existing customers from an acquisition display
    campaign. Works at campaign OR group level (retargeting.*.negative.add).
    """
    if bool(args.campaign_id) == bool(args.group_id):
        print("ERROR: Use exactly one of --campaign-id or --group-id.", file=sys.stderr)
        sys.exit(1)

    uid = getattr(args, "user_id", None)
    if args.campaign_id:
        _api_call("retargeting.campaign.negative.add", [[{
            "entityId": args.list_id, "campaignId": args.campaign_id,
        }]], uid)
        target = f"campaign {args.campaign_id}"
    else:
        _api_call("retargeting.group.negative.add", [[{
            "entityId": args.list_id, "groupId": args.group_id,
        }]], uid)
        target = f"group {args.group_id}"

    if args.json:
        _output_json({"excluded": True, "listId": args.list_id,
                      "campaignId": args.campaign_id, "groupId": args.group_id})
    else:
        print(f"Audience {args.list_id} excluded from {target}.")


def cmd_retargeting_exclude_remove(args: argparse.Namespace) -> None:
    """Stop excluding an audience from a campaign or group."""
    if bool(args.campaign_id) == bool(args.group_id):
        print("ERROR: Use exactly one of --campaign-id or --group-id.", file=sys.stderr)
        sys.exit(1)
    if not args.confirm:
        print("ERROR: Requires --confirm flag.", file=sys.stderr)
        sys.exit(1)

    uid = getattr(args, "user_id", None)
    if args.campaign_id:
        _api_call("retargeting.campaign.negative.remove", [[{
            "entityId": args.list_id, "campaignId": args.campaign_id,
        }]], uid)
        target = f"campaign {args.campaign_id}"
    else:
        _api_call("retargeting.group.negative.remove", [[{
            "entityId": args.list_id, "groupId": args.group_id,
        }]], uid)
        target = f"group {args.group_id}"

    if args.json:
        _output_json({"exclusionRemoved": True, "listId": args.list_id,
                      "campaignId": args.campaign_id, "groupId": args.group_id})
    else:
        print(f"Audience {args.list_id} no longer excluded from {target}.")


def cmd_retargeting_excluded(args: argparse.Namespace) -> None:
    """List excluded audiences (campaign- and group-level negative retargeting)."""
    from sklik.reports import _fetch_listing_report

    uid = getattr(args, "user_id", None)
    rows = []

    def _collect(entity: str, level: str, parent_key: str) -> None:
        report = _fetch_listing_report(
            entity, {"isDeleted": False},
            ["id", "name", f"{parent_key}.id", f"{parent_key}.name"], user_id=uid)
        for r in report:
            parent = r.get(parent_key, {}) if isinstance(r.get(parent_key), dict) else {}
            rows.append({
                "entityId": r.get("id"),
                "name": r.get("name"),
                "level": level,
                "campaignId": parent.get("id") if level == "campaign" else None,
                "groupId": parent.get("id") if level == "group" else None,
                "parentName": parent.get("name"),
            })

    if not args.group_id:
        _collect("retargeting.campaign.negative", "campaign", "campaign")
    if not args.campaign_id:
        _collect("retargeting.group.negative", "group", "group")

    if args.campaign_id:
        rows = [r for r in rows if r["campaignId"] == args.campaign_id]
    if args.group_id:
        rows = [r for r in rows if r["groupId"] == args.group_id]

    if args.json:
        _output_json(rows)
    else:
        if not rows:
            print("No excluded audiences.")
            return
        print(f"{'Entity ID':<12} {'Audience':<35} {'Level':<10} {'Campaign/Group'}")
        print("-" * 85)
        for r in rows:
            print(f"{r['entityId'] or '':<12} {(r['name'] or ''):<35} "
                  f"{r['level']:<10} {r['parentName'] or ''}")


def _group_ids(group_id: int | None, uid: int | None) -> list[int]:
    """[group_id] if given, otherwise every non-deleted group of the account."""
    if group_id:
        return [group_id]
    return [g["id"] for g in _fetch_all("groups.list", {"isDeleted": False},
                                        ["id"], "groups", uid)]


def _list_by_groups(method: str, key: str, gids: list[int], uid: int | None) -> list[dict]:
    """Call a `retargeting.group.*.list` method in chunks (one big array hits 413)."""
    chunk = _list_page_size(uid)
    rows: list[dict] = []
    for i in range(0, len(gids), chunk):
        data = _api_call(method, [gids[i:i + chunk]], uid)
        rows.extend(r for r in data.get(key, []) if not r.get("deleted"))
    return rows


def cmd_retargeting_attached(args: argparse.Namespace) -> None:
    """List audience lists attached to a group (or to all groups)."""
    uid = getattr(args, "user_id", None)
    rows = _list_by_groups("retargeting.group.lists.list", "lists",
                           _group_ids(args.group_id, uid), uid)

    if args.json:
        _output_json([{
            "listId": r.get("listId"),
            "groupId": r.get("groupId"),
            "name": r.get("name"),
            "status": r.get("status"),
        } for r in rows])
    else:
        if not rows:
            print("No audiences attached.")
            return
        print(f"{'List ID':<12} {'Group ID':<12} {'Name':<40} {'Status'}")
        print("-" * 78)
        for r in rows:
            print(f"{r.get('listId', ''):<12} {r.get('groupId', ''):<12} "
                  f"{r.get('name', ''):<40} {r.get('status', '')}")


# ---------------------------------------------------------------------------
# Commands — Combinations (retargeting.combinations.* / retargeting.group.combinations.*)
# ---------------------------------------------------------------------------
# A combination joins existing lists with set logic: each `listGroup` has an
# operator (and = in every list of the group, or = in at least one, not = in none)
# and the groups are ANDed together. A combination made only of `not` groups is
# rejected (retargeting_combination_list_groups_only_not). Combinations are NOT
# returned by retargeting.lists.list — they live in their own namespace — and
# they attach to groups via retargeting.group.combinations.*. Excluding one works
# through the existing negative retargeting (entityId = combination ID).

_COMBINATION_OPERATORS = ("and", "or", "not")


def _parse_id_csv(value: str, flag: str) -> list[int]:
    try:
        ids = [int(x.strip()) for x in value.split(",") if x.strip()]
    except ValueError:
        _fail_msg(f"{flag} must be comma-separated list IDs, got '{value}'.")
    if not ids:
        _fail_msg(f"{flag} is empty.")
    return ids


def _combination_groups(args: argparse.Namespace) -> list[dict]:
    """listGroups from --and/--or/--not (each occurrence = one group) or --groups-json."""
    groups: list[dict] = []
    for op in _COMBINATION_OPERATORS:
        for value in getattr(args, f"op_{op}") or []:
            groups.append({"operator": op, "listIds": _parse_id_csv(value, f"--{op}")})
    if args.groups_json:
        if groups:
            _fail_msg("Use either --and/--or/--not or --groups-json, not both.")
        try:
            groups = json.loads(args.groups_json)
        except json.JSONDecodeError as e:
            _fail_msg(f"Invalid --groups-json: {e}")
        for g in groups:
            if g.get("operator") not in _COMBINATION_OPERATORS:
                _fail_msg(f"Each group needs operator and/or/not, got {g.get('operator')!r}.")
    if not groups:
        _fail_msg("Give at least one list group: --or 1,2 / --and 3 / --not 4 (or --groups-json).")
    if all(g["operator"] == "not" for g in groups):
        _fail_msg("A combination of only --not groups is rejected by Sklik; add an --and/--or group.")
    return groups


def cmd_retargeting_combinations(args: argparse.Namespace) -> None:
    """List retargeting combinations; --detail adds list groups and user counts."""
    uid = getattr(args, "user_id", None)
    data = _api_call("retargeting.combinations.list", [], uid)
    combos = [c for c in data.get("combinations", []) if args.include_deleted or not c.get("deleted")]

    rows = [{
        "combinationId": c.get("combinationId"),
        "name": c.get("name"),
        "status": c.get("status"),
        "deleted": c.get("deleted"),
    } for c in combos]

    if args.detail and rows:
        details: dict = {}
        ids = [r["combinationId"] for r in rows]
        for i in range(0, len(ids), 100):
            got = _api_call("retargeting.combinations.get", [ids[i:i + 100]], uid)
            for c in got.get("combinations", []):
                details[c.get("combinationId")] = c
        for r in rows:
            d = details.get(r["combinationId"], {})
            r["users"] = (d.get("attributes") or {}).get("users")
            r["listGroups"] = [{"operator": g.get("operator"), "listIds": g.get("listIds", [])}
                               for g in d.get("listGroups", [])]

    if args.json:
        _output_json(rows)
        return
    if not rows:
        print("No retargeting combinations found.")
        return
    print(f"{'Comb. ID':<12} {'Name':<40} {'Status':<8}" + (f" {'Users':>9}  Groups" if args.detail else ""))
    print("-" * (62 + (40 if args.detail else 0)))
    for r in rows:
        line = f"{r['combinationId'] or '':<12} {(r['name'] or ''):<40} {(r['status'] or ''):<8}"
        if args.detail:
            groups = " AND ".join(f"{g['operator']}({','.join(map(str, g['listIds']))})"
                                  for g in r.get("listGroups", []))
            line += f" {r.get('users') if r.get('users') is not None else '?':>9}  {groups}"
        print(line)


def cmd_retargeting_combination_create(args: argparse.Namespace) -> None:
    """Create a retargeting combination from existing lists."""
    attributes: dict = {"name": args.name}
    if args.description:
        attributes["description"] = args.description
    combo = {"attributes": attributes, "listGroups": _combination_groups(args)}

    data = _api_call("retargeting.combinations.create", [[combo]], getattr(args, "user_id", None))
    ids = data.get("combinationIds", [])
    if args.json:
        _output_json({"combinationIds": ids, "listGroups": combo["listGroups"]})
    else:
        print(f"Retargeting combination created: ID {ids[0] if ids else '?'}")


def cmd_retargeting_combination_update(args: argparse.Namespace) -> None:
    """Rename / re-describe / pause / resume a combination (list groups are left as they are)."""
    attributes: dict = {}
    if args.name:
        attributes["name"] = args.name
    if args.description is not None:
        attributes["description"] = args.description
    if args.status:
        attributes["status"] = args.status
    if not attributes:
        _fail_msg("No fields to update. Use --name, --description or --status.")

    _api_call("retargeting.combinations.update", [[{
        "combinationId": args.combination_id, "attributes": attributes,
    }]], getattr(args, "user_id", None))
    if args.json:
        _output_json({"updated": True, "combinationId": args.combination_id})
    else:
        print(f"Retargeting combination {args.combination_id} updated.")


def cmd_retargeting_combination_remove(args: argparse.Namespace) -> None:
    """Remove a retargeting combination."""
    if not args.confirm:
        _fail_msg("Requires --confirm flag.")
    _api_call("retargeting.combinations.remove", [[args.combination_id]], getattr(args, "user_id", None))
    if args.json:
        _output_json({"removed": True, "combinationId": args.combination_id})
    else:
        print(f"Retargeting combination {args.combination_id} removed.")


def cmd_retargeting_combination_attach(args: argparse.Namespace) -> None:
    """Attach a combination to an ad group as targeting."""
    data = _api_call("retargeting.group.combinations.add", [[{
        "combinationId": args.combination_id, "groupId": args.group_id,
    }]], getattr(args, "user_id", None))
    if args.json:
        _output_json({"attached": True, "combinationId": args.combination_id,
                      "groupId": args.group_id, "count": data.get("count")})
    else:
        print(f"Retargeting combination {args.combination_id} attached to group {args.group_id}.")


def cmd_retargeting_combination_detach(args: argparse.Namespace) -> None:
    """Detach a combination from an ad group."""
    if not args.confirm:
        _fail_msg("Requires --confirm flag.")
    data = _api_call("retargeting.group.combinations.remove", [[{
        "combinationId": args.combination_id, "groupId": args.group_id,
    }]], getattr(args, "user_id", None))
    if args.json:
        _output_json({"detached": True, "combinationId": args.combination_id,
                      "groupId": args.group_id, "count": data.get("count")})
    else:
        print(f"Retargeting combination {args.combination_id} detached from group {args.group_id}.")


def cmd_retargeting_combinations_attached(args: argparse.Namespace) -> None:
    """List combinations attached to a group (or to all groups)."""
    uid = getattr(args, "user_id", None)
    attached = _list_by_groups("retargeting.group.combinations.list", "combinations",
                               _group_ids(args.group_id, uid), uid)
    rows = [{
        "combinationId": r.get("combinationId"),
        "groupId": r.get("groupId"),
        "name": r.get("name"),
        "status": r.get("status"),
    } for r in attached]

    if args.json:
        _output_json(rows)
        return
    if not rows:
        print("No combinations attached.")
        return
    print(f"{'Comb. ID':<12} {'Group ID':<12} {'Name':<40} {'Status'}")
    print("-" * 78)
    for r in rows:
        print(f"{r['combinationId'] or '':<12} {r['groupId'] or '':<12} "
              f"{(r['name'] or ''):<40} {r['status'] or ''}")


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
    ids = [int(x) for x in args.list_id.split(",") if x.strip()]
    data = _api_call("retargeting.lookalikes.remove", [ids], getattr(args, "user_id", None))
    if args.json:
        _output_json({"removed": ids, "count": data.get("numberOfRemoved")})
    else:
        print(f"Removed {data.get('numberOfRemoved', len(ids))} lookalike(s): {', '.join(map(str, ids))} "
              f"(lookalike-restore brings them back).")


def cmd_lookalike_restore(args: argparse.Namespace) -> None:
    """Restore removed lookalike audiences (retargeting.lookalikes.restore)."""
    ids = [int(x) for x in args.list_id.split(",") if x.strip()]
    data = _api_call("retargeting.lookalikes.restore", [ids], getattr(args, "user_id", None))
    if args.json:
        _output_json({"restored": ids, "count": data.get("numberOfRestored")})
    else:
        print(f"Restored {data.get('numberOfRestored', len(ids))} lookalike(s): {', '.join(map(str, ids))}.")


def cmd_retargeting_attached_update(args: argparse.Namespace) -> None:
    """Change CPC / CPM / status of an audience attached to a group
    (retargeting.group.lists.update)."""
    from sklik.commands.display_targeting import _bid_fields, _report_bid_update
    item = {"listId": args.list_id, "groupId": args.group_id, **_bid_fields(args)}
    data = _api_call("retargeting.group.lists.update", [[item]], getattr(args, "user_id", None))
    _report_bid_update(args, f"Audience {args.list_id} in group {args.group_id}", item, data)


# readReport whitelist of the `retargeting` report, read live 2026-12-21 from
# the 400 of a bogus column (no `quality`, unlike the base list).


_RETARGETING_STAT_COLUMNS = ["clicks", "impressions", "ctr", "avgCpc", "avgPos", "totalMoney",
                             "impressionMoney", "clickMoney", "conversions", "conversionValue",
                             "transactions", "pno", "missImpressions", "exhaustedBudget",
                             "exhaustedBudgetShare", "underLowerThreshold", "underForestThreshold",
                             "stoppedBySchedule", "ish"]


def cmd_retargeting_stats(args: argparse.Namespace) -> None:
    """Performance per audience (list or combination) attached to groups —
    retargeting.createReport / readReport, one row per audience × group."""
    from sklik.reports import _nested, _window
    from sklik.formatting import _convert_stats_to_czk, _format_money, _format_share, _format_stat_date
    date_from, date_to = _window(args)
    gran = getattr(args, "granularity", "total")
    cols = ["id", "name", "isCombination", "status", "group.id", "group.name",
            "campaign.id", "campaign.name"] + _RETARGETING_STAT_COLUMNS
    report = _fetch_report("retargeting", {}, date_from, date_to, cols, granularity=gran,
                           user_id=getattr(args, "user_id", None))
    if args.group_id:
        report = [r for r in report if _nested(r, "group.id") == args.group_id]
    if args.campaign_id:
        report = [r for r in report if _nested(r, "campaign.id") == args.campaign_id]
    if not args.with_zero:
        report = [r for r in report if any((s.get("impressions") or 0) for s in r.get("stats", []))]
    for r in report:
        if "stats" in r:
            r["stats"] = _convert_stats_to_czk(r["stats"])
    if args.json:
        _output_json(report)
        return
    if not report:
        print("No audience data (rows without impressions are hidden; --with-zero shows them).")
        return
    print(f"Audience stats ({date_from} — {date_to}):\n")
    for r in report:
        print(f"  {r.get('name', '')} (list {r.get('id')}, {_nested(r, 'campaign.name') or ''} / "
              f"{_nested(r, 'group.name') or ''}"
              f"{', combination' if r.get('isCombination') else ''})")
        for s in r.get("stats", []):
            print(f"    {_format_stat_date(s, gran)}Clicks: {s.get('clicks', 0)}  Impr: {s.get('impressions', 0)}  "
                  f"CTR: {_format_share(s.get('ctr'))}  Cost: {s.get('totalMoney') or 0} Kč  "
                  f"Conv: {s.get('conversions', 0)}  Value: {s.get('conversionValue') or 0} Kč")
