"""Sitelink commands."""
from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime, timedelta

from sklik.api import _api_call, _fail, _fail_msg, _is_sem_blocked
from sklik.formatting import (
    _czk_to_halere, _halere_to_czk, _format_money,
    _output_json, _convert_stats_to_czk,
)
from sklik.reports import _fetch_report, STAT_COLUMNS


def _is_callout(record: dict) -> bool:
    """A callout (popisek) is stored by the API as a sitelink without a URL."""
    return not record.get("url")



# ---------------------------------------------------------------------------
# Commands — Sitelinks
# ---------------------------------------------------------------------------

def cmd_sitelinks(args: argparse.Namespace) -> None:
    """List sitelinks (sitelinks.list returns soft-deleted rows too — filter them)."""
    data = _api_call("sitelinks.list", [], getattr(args, "user_id", None))
    sitelinks = [s for s in data.get("sitelinks", []) if not s.get("deleted")]

    if args.json:
        out = []
        for s in sitelinks:
            out.append({
                "id": s.get("id"),
                "name": s.get("name"),
                "url": s.get("url"),
                "status": s.get("status"),
            })
        _output_json(out)
    else:
        if not sitelinks:
            print("No sitelinks found.")
            return
        print(f"{'ID':<12} {'Name':<30} {'URL':<40} {'Status'}")
        print("-" * 95)
        for s in sitelinks:
            # `or ''` not `.get(k, '')`: the API returns url=null for sitelinks
            # created without one, and a present-but-None key skips the default.
            print(f"{s.get('id', ''):<12} {(s.get('name') or ''):<30} "
                  f"{(s.get('url') or ''):<40} {s.get('status') or ''}")


def cmd_sitelink_create(args: argparse.Namespace) -> None:
    """Create a sitelink."""
    sitelink: dict = {
        "name": args.name,
        "url": args.url,
    }

    data = _api_call("sitelinks.create", [[sitelink]], getattr(args, "user_id", None))
    ids = data.get("ids", [])

    if args.json:
        _output_json({"sitelinkIds": ids})
    else:
        print(f"Sitelink created: ID {ids[0] if ids else '?'}")


def cmd_sitelink_remove(args: argparse.Namespace) -> None:
    """Remove a sitelink."""
    if not args.confirm:
        print("ERROR: Requires --confirm flag.", file=sys.stderr)
        sys.exit(1)

    _api_call("sitelinks.remove", [[args.sitelink_id]], getattr(args, "user_id", None))
    if args.json:
        _output_json({"removed": True, "sitelinkId": args.sitelink_id})
    else:
        print(f"Sitelink {args.sitelink_id} removed.")


def cmd_sitelink_update(args: argparse.Namespace) -> None:
    """Update a sitelink. NOTE: renaming creates a NEW sitelink ID server-side."""
    if not args.name and not args.url:
        print("ERROR: No fields to update. Use --name or --url.", file=sys.stderr)
        sys.exit(1)

    # The API requires `name` in every update payload — merge over current values.
    # Always look the record up: a callout (no URL) shares this endpoint and
    # sending it a URL would silently turn it into a sitelink.
    data = _api_call("sitelinks.list", [], getattr(args, "user_id", None))
    current = next((s for s in data.get("sitelinks", [])
                    if s.get("id") == args.sitelink_id), None)
    if current is None:
        print(f"ERROR: Sitelink {args.sitelink_id} not found.", file=sys.stderr)
        sys.exit(1)
    if _is_callout(current):
        print(f"ERROR: {args.sitelink_id} is a callout, not a sitelink. "
              "Callouts cannot be updated here; use callout-remove and callout-create.",
              file=sys.stderr)
        sys.exit(1)

    sitelink: dict = {
        "id": args.sitelink_id,
        "name": args.name or current.get("name"),
        "url": args.url or current.get("url"),
    }

    data = _api_call("sitelinks.update", [[sitelink]], getattr(args, "user_id", None))
    ids = data.get("ids", [])
    new_id = ids[0] if ids else args.sitelink_id

    if args.json:
        _output_json({"updated": True, "sitelinkId": new_id,
                      "idChanged": new_id != args.sitelink_id})
    else:
        if new_id != args.sitelink_id:
            print(f"Sitelink updated — renaming created a NEW ID: {new_id} "
                  f"(old {args.sitelink_id} was removed). Use the new ID from now on.")
        else:
            print(f"Sitelink {args.sitelink_id} updated.")


# ---------------------------------------------------------------------------
# Assigning sitelinks to campaigns / groups (sitelinks.campaign|group.set/list)
# ---------------------------------------------------------------------------
# set REPLACES the entire assignment of the campaign/group; empty list clears it.

def cmd_sitelink_assign(args: argparse.Namespace) -> None:
    """Assign sitelinks to a campaign or group. Replaces its sitelinks, keeps its callouts.

    The API keeps sitelinks and callouts in ONE set and `set` replaces all of
    it, so the callouts already assigned are sent again (mirror of
    callout-assign). Before v1.12.0 this wiped the callouts too.
    """
    if bool(args.campaign_id) == bool(args.group_id):
        print("ERROR: Use exactly one of --campaign-id or --group-id.", file=sys.stderr)
        sys.exit(1)

    sitelink_ids = [int(x) for x in args.sitelink_ids.split(",") if x.strip()]
    uid = getattr(args, "user_id", None)

    kept_callouts = [s.get("id") for s in _assigned_records(args, uid)
                     if _is_callout(s) and s.get("id") not in sitelink_ids]
    ids = sitelink_ids + kept_callouts

    if args.campaign_id:
        _api_call("sitelinks.campaign.set",
                  [[{"id": args.campaign_id, "sitelinkIds": ids}]], uid)
        target = f"campaign {args.campaign_id}"
    else:
        _api_call("sitelinks.group.set",
                  [[{"id": args.group_id, "sitelinkIds": ids}]], uid)
        target = f"group {args.group_id}"

    if args.json:
        _output_json({"assigned": sitelink_ids, "keptCallouts": kept_callouts,
                      "campaignId": args.campaign_id, "groupId": args.group_id})
    else:
        kept = f"; callouts kept: {kept_callouts}" if kept_callouts else ""
        if sitelink_ids:
            print(f"Sitelinks {sitelink_ids} assigned to {target} "
                  f"(previous sitelinks replaced{kept}).")
        else:
            print(f"All sitelinks cleared from {target}{kept}.")


def cmd_sitelinks_assigned(args: argparse.Namespace) -> None:
    """Show sitelinks assigned to a campaign or group."""
    if bool(args.campaign_id) == bool(args.group_id):
        print("ERROR: Use exactly one of --campaign-id or --group-id.", file=sys.stderr)
        sys.exit(1)

    uid = getattr(args, "user_id", None)
    if args.campaign_id:
        data = _api_call("sitelinks.campaign.list", [[args.campaign_id]], uid)
        rows = data.get("campaigns", [])
    else:
        data = _api_call("sitelinks.group.list", [[args.group_id]], uid)
        rows = data.get("groups", [])

    out = []
    for row in rows:
        for s in row.get("sitelinks", []):
            out.append({
                "entityId": row.get("id"),
                "sitelinkId": s.get("id"),
                "name": s.get("name"),
                "url": s.get("url"),
                "status": s.get("status"),
            })

    if args.json:
        _output_json(out)
    else:
        if not out:
            print("No sitelinks assigned.")
            return
        print(f"{'Sitelink ID':<12} {'Name':<30} {'URL':<40} {'Status'}")
        print("-" * 95)
        for s in out:
            print(f"{s['sitelinkId'] or '':<12} {s['name'] or '':<30} "
                  f"{s['url'] or '':<40} {s['status'] or ''}")


# ---------------------------------------------------------------------------
# Commands — Callouts (popisky)
# ---------------------------------------------------------------------------
# DRAK has no callout endpoint: a callout is a sitelinks.* record without a URL
# (changelog 10.2.0). The CLI still treats the two as separate entities — callout
# commands only ever touch URL-less records and leave sitelinks alone.

def _live_records(uid) -> list[dict]:
    data = _api_call("sitelinks.list", [], uid)
    return [s for s in data.get("sitelinks", []) if not s.get("deleted")]


def _parse_ids(raw: str) -> list[int]:
    return [int(x) for x in raw.split(",") if x.strip()]


def cmd_callouts(args: argparse.Namespace) -> None:
    """List callouts (sitelinks.list records without a URL)."""
    callouts = [s for s in _live_records(getattr(args, "user_id", None)) if _is_callout(s)]

    if args.json:
        _output_json([{"id": s.get("id"), "name": s.get("name"),
                       "status": s.get("status")} for s in callouts])
    else:
        if not callouts:
            print("No callouts found.")
            return
        print(f"{'ID':<12} {'Name':<30} {'Status'}")
        print("-" * 55)
        for s in callouts:
            print(f"{s.get('id', ''):<12} {(s.get('name') or ''):<30} {s.get('status') or ''}")


def cmd_callout_create(args: argparse.Namespace) -> None:
    """Create a callout."""
    data = _api_call("sitelinks.create", [[{"name": args.name}]],
                     getattr(args, "user_id", None))
    ids = data.get("ids", [])

    if args.json:
        _output_json({"calloutIds": ids})
    else:
        print(f"Callout created: ID {ids[0] if ids else '?'}")


def cmd_callout_remove(args: argparse.Namespace) -> None:
    """Remove a callout. Refuses an ID that belongs to a sitelink."""
    if not args.confirm:
        print("ERROR: Requires --confirm flag.", file=sys.stderr)
        sys.exit(1)

    uid = getattr(args, "user_id", None)
    current = next((s for s in _live_records(uid) if s.get("id") == args.callout_id), None)
    if current is None:
        print(f"ERROR: Callout {args.callout_id} not found.", file=sys.stderr)
        sys.exit(1)
    if not _is_callout(current):
        print(f"ERROR: {args.callout_id} is a sitelink, not a callout. Use sitelink-remove.",
              file=sys.stderr)
        sys.exit(1)

    _api_call("sitelinks.remove", [[args.callout_id]], uid)
    if args.json:
        _output_json({"removed": True, "calloutId": args.callout_id})
    else:
        print(f"Callout {args.callout_id} removed.")


def _assigned_records(args: argparse.Namespace, uid) -> list[dict]:
    if args.campaign_id:
        data = _api_call("sitelinks.campaign.list", [[args.campaign_id]], uid)
        rows = data.get("campaigns", [])
    else:
        data = _api_call("sitelinks.group.list", [[args.group_id]], uid)
        rows = data.get("groups", [])
    return [s for row in rows for s in row.get("sitelinks", [])]


def cmd_callout_assign(args: argparse.Namespace) -> None:
    """Assign callouts to a campaign or group. Replaces its callouts, keeps its sitelinks."""
    if bool(args.campaign_id) == bool(args.group_id):
        print("ERROR: Use exactly one of --campaign-id or --group-id.", file=sys.stderr)
        sys.exit(1)

    uid = getattr(args, "user_id", None)
    callout_ids = _parse_ids(args.callout_ids)

    # Only real callouts may go in — a sitelink ID here would be a mix-up.
    known = {s.get("id"): s for s in _live_records(uid)}
    missing = [i for i in callout_ids if i not in known]
    if missing:
        print(f"ERROR: Callout ID(s) not found: {missing}.", file=sys.stderr)
        sys.exit(1)
    wrong = [i for i in callout_ids if not _is_callout(known[i])]
    if wrong:
        print(f"ERROR: ID(s) {wrong} are sitelinks, not callouts. Use sitelink-assign.",
              file=sys.stderr)
        sys.exit(1)

    # The API has one assignment set for both, and set REPLACES it — so resend
    # the sitelinks that are already there, untouched and in their order.
    kept_sitelinks = [s.get("id") for s in _assigned_records(args, uid) if not _is_callout(s)]
    ids = kept_sitelinks + callout_ids
    target = (f"campaign {args.campaign_id}" if args.campaign_id
              else f"group {args.group_id}")

    if not args.dry_run:
        method = "sitelinks.campaign.set" if args.campaign_id else "sitelinks.group.set"
        _api_call(method, [[{"id": args.campaign_id or args.group_id,
                             "sitelinkIds": ids}]], uid)

    if args.json:
        _output_json({"assigned": callout_ids, "keptSitelinks": kept_sitelinks,
                      "campaignId": args.campaign_id, "groupId": args.group_id,
                      "dryRun": args.dry_run})
    else:
        prefix = "DRY RUN — would assign" if args.dry_run else "Assigned"
        what = f"callouts {callout_ids}" if callout_ids else "no callouts (cleared)"
        print(f"{prefix} {what} to {target}; sitelinks kept: {kept_sitelinks}.")


def cmd_callouts_assigned(args: argparse.Namespace) -> None:
    """Show callouts assigned to a campaign or group."""
    if bool(args.campaign_id) == bool(args.group_id):
        print("ERROR: Use exactly one of --campaign-id or --group-id.", file=sys.stderr)
        sys.exit(1)

    callouts = [s for s in _assigned_records(args, getattr(args, "user_id", None))
                if _is_callout(s)]

    if args.json:
        _output_json([{"calloutId": s.get("id"), "name": s.get("name"),
                       "status": s.get("status")} for s in callouts])
    else:
        if not callouts:
            print("No callouts assigned.")
            return
        print(f"{'Callout ID':<12} {'Name':<30} {'Status'}")
        print("-" * 55)
        for s in callouts:
            print(f"{s.get('id') or '':<12} {s.get('name') or '':<30} {s.get('status') or ''}")


# readReport whitelist of the `sitelinks` report, read live 2026-12-21: no
# conversionValue / avgCpc / quality.
_SITELINK_STAT_COLUMNS = ["clicks", "impressions", "ctr", "avgPos", "totalMoney", "clickMoney",
                          "impressionMoney", "conversions", "transactions", "pno",
                          "missImpressions", "exhaustedBudget", "underLowerThreshold",
                          "stoppedBySchedule", "ish"]


def cmd_sitelink_stats(args: argparse.Namespace) -> None:
    """Performance per sitelink / callout assignment — sitelinks.createReport.

    The report needs a `type` restriction (`campaign` and/or `group`); without
    one it comes back empty (docs/api-notes.md). One row per sitelink × place."""
    from sklik.reports import _nested, _window
    from sklik.formatting import _convert_stats_to_czk, _format_share, _format_stat_date
    date_from, date_to = _window(args)
    gran = getattr(args, "granularity", "total")
    level = ["group"] if args.group_id else (["campaign"] if args.campaign_id else ["campaign", "group"])
    cols = ["id", "name", "url", "status", "campaign.id", "campaign.name",
            "group.id", "group.name"] + _SITELINK_STAT_COLUMNS
    report = _fetch_report("sitelinks", {"type": level, "isDeleted": False}, date_from, date_to,
                           cols, granularity=gran, user_id=getattr(args, "user_id", None))
    if args.campaign_id:
        report = [r for r in report if _nested(r, "campaign.id") == args.campaign_id]
    if args.group_id:
        report = [r for r in report if _nested(r, "group.id") == args.group_id]
    if not args.with_zero:
        report = [r for r in report if any((s.get("impressions") or 0) for s in r.get("stats", []))]
    for r in report:
        r["kind"] = "sitelink" if r.get("url") else "callout"
        if "stats" in r:
            r["stats"] = _convert_stats_to_czk(r["stats"])
    if args.json:
        _output_json(report)
        return
    if not report:
        print("No sitelink data (rows without impressions are hidden; --with-zero shows them).")
        return
    print(f"Sitelink stats ({date_from} — {date_to}):\n")
    for r in report:
        place = _nested(r, "group.name") or _nested(r, "campaign.name") or ""
        print(f"  [{r['kind']}] {r.get('name', '')} (ID {r.get('id')}, {place})")
        for s in r.get("stats", []):
            print(f"    {_format_stat_date(s, gran)}Clicks: {s.get('clicks', 0)}  Impr: {s.get('impressions', 0)}  "
                  f"CTR: {_format_share(s.get('ctr'))}  Cost: {s.get('totalMoney') or 0} Kč  "
                  f"Conv: {s.get('conversions', 0)}")
