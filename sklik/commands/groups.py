"""Ad group commands."""
from __future__ import annotations

import argparse

from sklik.api import _api_call, _fail_msg, _fetch_all
from sklik.formatting import (
    _czk_to_halere,
    _format_money,
    _halere_to_czk,
    _output_json,
    _report_stats_to_czk,
    _stats_line,
)
from sklik.reports import _fetch_report, _nested, _stats_window, stat_columns

# ---------------------------------------------------------------------------
# Commands — Groups (ad groups)
# ---------------------------------------------------------------------------


def cmd_groups(args: argparse.Namespace) -> None:
    """List ad groups."""
    restriction: dict = {"isDeleted": False}

    cols = ["id", "name", "maxCpc", "status", "maxUserDailyImpressions",
            "campaign.id", "campaign.name"]

    groups = _fetch_all("groups.list", restriction, cols, "groups",
                        getattr(args, "user_id", None))

    # Client-side campaign filter
    if args.campaign_id:
        groups = [g for g in groups
                  if (g.get("campaign", {}).get("id") if isinstance(g.get("campaign"), dict) else g.get("campaign.id")) == args.campaign_id]

    if args.json:
        out = []
        for g in groups:
            out.append({
                "id": g.get("id"),
                "name": g.get("name"),
                "status": g.get("status"),
                "maxCpc": _halere_to_czk(g.get("maxCpc")),
                "maxUserDailyImpressions": g.get("maxUserDailyImpressions"),
                "campaignId": g.get("campaign", {}).get("id") if isinstance(g.get("campaign"), dict) else g.get("campaign.id"),
                "campaignName": g.get("campaign", {}).get("name") if isinstance(g.get("campaign"), dict) else g.get("campaign.name"),
            })
        _output_json(out)
    else:
        if not groups:
            print("No groups found.")
            return
        print(f"{'ID':<12} {'Name':<30} {'Status':<10} {'Max CPC':<12} {'Freq/day':<9} {'Campaign'}")
        print("-" * 98)
        for g in groups:
            c_name = g.get("campaign", {}).get("name", "?") if isinstance(g.get("campaign"), dict) else g.get("campaign.name", "?")
            freq = g.get("maxUserDailyImpressions")
            print(f"{g.get('id', ''):<12} {g.get('name', ''):<30} "
                  f"{g.get('status', ''):<10} {_format_money(g.get('maxCpc')):<12} "
                  f"{(str(freq) if freq is not None else '—'):<9} {c_name}")


def cmd_group_create(args: argparse.Namespace) -> None:
    """Create an ad group."""
    group: dict = {
        "campaignId": args.campaign_id,
        "name": args.name,
        "cpc": _czk_to_halere(args.cpc),
    }
    if getattr(args, "max_daily_impression", None) is not None:
        group["maxUserDailyImpression"] = args.max_daily_impression

    data = _api_call("groups.create", [[group]], getattr(args, "user_id", None))
    group_ids = data.get("groupIds", [])

    if args.json:
        _output_json({"groupIds": group_ids})
    else:
        print(f"Group created: ID {group_ids[0] if group_ids else '?'}")


def cmd_group_update(args: argparse.Namespace) -> None:
    """Update an ad group."""
    update: dict = {"id": args.group_id}
    if args.name:
        update["name"] = args.name
    if args.cpc is not None:
        update["cpc"] = _czk_to_halere(args.cpc)
    if args.status:
        update["status"] = args.status
    if getattr(args, "max_daily_impression", None) is not None:
        update["maxUserDailyImpression"] = args.max_daily_impression

    if len(update) == 1:
        _fail_msg("No fields to update. Use --name, --cpc, --status, or --max-daily-impression.")

    _api_call("groups.update", [[update]], getattr(args, "user_id", None))
    if args.json:
        _output_json({"updated": True, "groupId": args.group_id})
    else:
        print(f"Group {args.group_id} updated.")


def cmd_group_remove(args: argparse.Namespace) -> None:
    """Remove an ad group."""
    if not args.confirm:
        _fail_msg("Requires --confirm flag.")

    _api_call("groups.remove", [[args.group_id]], getattr(args, "user_id", None))
    if args.json:
        _output_json({"removed": True, "groupId": args.group_id})
    else:
        print(f"Group {args.group_id} removed.")


def cmd_group_stats(args: argparse.Namespace) -> None:
    """Show group statistics."""
    date_from, date_to = _stats_window(args)

    gran = getattr(args, "granularity", "total")
    restriction: dict = {}
    if args.group_id:
        restriction["ids"] = [args.group_id]

    cols = ["id", "name", "campaign.id", "campaign.name"] + stat_columns("groups")
    report = _fetch_report("groups", restriction, date_from, date_to,
                           cols, granularity=gran,
                           user_id=getattr(args, "user_id", None))

    # Client-side campaign filter (API doesn't support campaign.ids in report restriction)
    if args.campaign_id:
        report = [r for r in report
                  if _nested(r, "campaign.id") == args.campaign_id]

    if args.json:
        _output_json(_report_stats_to_czk(report))
    else:
        if not report:
            print("No data.")
            return
        print(f"Group stats ({date_from} — {date_to}):\n")
        for r in report:
            print(f"  {r.get('name', '?')} (ID: {r.get('id')})")
            for s in r.get("stats", []):
                print(f"    {_stats_line(s, gran)}")


def cmd_group_restore(args: argparse.Namespace) -> None:
    """Restore (undelete) a removed ad group."""
    _api_call("groups.restore", [[args.group_id]], getattr(args, "user_id", None))
    if args.json:
        _output_json({"restored": True, "groupId": args.group_id})
    else:
        print(f"Group {args.group_id} restored.")
