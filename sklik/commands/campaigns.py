"""Campaign commands."""
from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime, timedelta

from sklik.api import _api_call, _fail, _fail_msg, _fetch_all, _is_sem_blocked
from sklik.formatting import (
    _czk_to_halere, _halere_to_czk, _format_money, _format_share,
    _format_stat_date, _output_json, _convert_stats_to_czk,
)
from sklik.reports import _fetch_report, stat_columns



# ---------------------------------------------------------------------------
# Targeting helpers (campaign regions / device bids / schedule)
# ---------------------------------------------------------------------------

# Sentinel: --schedule-json not used at all (None means "clear the schedule").
_SCHEDULE_UNSET = object()

def _parse_regions(value: str | None) -> list[dict] | None:
    """Parse a comma-separated list of region IDs into the API's struct form.

    The API takes `regions` as an array of structs `[{"predefinedId": id}, …]`
    — bare ints are rejected with `400 … regions[0] must be struct, not int`.
    It also refuses an empty array AND nil, so geo targeting cannot be cleared
    through the API at all (web UI only) — we fail loudly instead of sending a
    payload that always 400s.
    """
    if value is None:
        return None
    value = value.strip()
    if not value:
        _fail_msg("--regions cannot be empty: the API rejects both an empty array "
                  "and nil, so geo targeting can't be cleared via the API "
                  "(remove it in the Sklik web UI). Pass region IDs to change it.")
    try:
        ids = [int(x.strip()) for x in value.split(",") if x.strip()]
    except ValueError:
        _fail_msg("--regions must be comma-separated integers (region IDs, see the `regions` command).")
    if not ids:
        _fail_msg("--regions contains no region IDs.")
    return [{"predefinedId": i} for i in ids]


def _parse_device_bids(value: str | None) -> dict | None:
    """Parse 'desktop:mobile:tablet:other' percentage modifiers into a struct.

    Values MUST be whole percents — the API rejects floats
    (`400 … devicesPriceRatio.desktop must be int, not double`).
    """
    if value is None:
        return None
    parts = value.split(":")
    if len(parts) != 4:
        _fail_msg("--device-bids must be 'desktop:mobile:tablet:other' "
                  "(e.g. 0:-30:-30:-100).")
    try:
        nums = [float(p) for p in parts]
    except ValueError:
        _fail_msg("--device-bids values must be numbers (percent modifiers).")
    if any(n != int(n) for n in nums):
        _fail_msg("--device-bids values must be whole percents — the API rejects "
                  "decimals (e.g. use -30, not -30.5).")
    desktop, mobile, tablet, other = (int(n) for n in nums)
    return {"desktop": desktop, "mobile": mobile, "tablet": tablet, "other": other}


def _parse_schedule(value: str | None) -> object:
    """Parse --schedule-json into the API's shape: 7 arrays of 24 hourly ints.

    The API takes `schedule` as an array of 7 day-arrays (week starts Monday),
    each with 24 values, or nil to clear it. The legacy
    `{"daySchedule":[{"value":[…]}, …]}` form (which the API rejects) is
    accepted here and normalised, since older docs advertised it.

    Returns `_SCHEDULE_UNSET` when the flag wasn't used, `None` for an explicit
    clear (JSON `null`), otherwise the normalised 7×24 array.
    """
    if value is None:
        return _SCHEDULE_UNSET
    try:
        parsed = json.loads(value)
    except json.JSONDecodeError as e:
        _fail_msg(f"Invalid --schedule-json: {e}")

    if parsed is None:
        return None  # explicit clear — the API accepts nil for schedule

    # Legacy/read shape: {"daySchedule": [{"value": [...]}, ...]}
    if isinstance(parsed, dict):
        days = parsed.get("daySchedule")
        if not isinstance(days, list):
            _fail_msg("--schedule-json must be an array of 7 day-arrays "
                      "(24 hourly values each), or null to clear.")
        parsed = [d.get("value") if isinstance(d, dict) else d for d in days]

    if not isinstance(parsed, list) or len(parsed) != 7:
        _fail_msg("--schedule-json must contain exactly 7 days (week starts Monday); "
                  "e.g. [[100,100,…×24], …×7]. Use null to clear the schedule.")

    normalised = []
    for i, day in enumerate(parsed):
        if isinstance(day, dict):  # {"value": [...]} per day
            day = day.get("value")
        if not isinstance(day, list) or len(day) != 24:
            _fail_msg(f"--schedule-json: day {i + 1} must be an array of 24 hourly values (0-100).")
        try:
            hours = [int(h) for h in day]
        except (TypeError, ValueError):
            _fail_msg(f"--schedule-json: day {i + 1} contains a non-numeric hourly value.")
        if any(h < 0 or h > 100 for h in hours):
            _fail_msg(f"--schedule-json: day {i + 1} has values outside the 0-100 range.")
        normalised.append(hours)
    return normalised


def _format_schedule(schedule: object) -> list[str]:
    """Summarise a campaign schedule (7×24 hourly %) into per-day active windows.

    The API returns `schedule` as an array of 7 day-arrays (empty array = no
    schedule); the legacy `{"daySchedule": …}` struct is still tolerated.
    """
    if isinstance(schedule, dict):
        days = schedule.get("daySchedule", [])
    elif isinstance(schedule, list):
        days = schedule
    else:
        days = []
    if not days:
        return ["(none — runs all the time)"]
    names = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]
    lines = []
    for i, day in enumerate(days[:7]):
        if isinstance(day, dict):
            hours = day.get("value", [])
        elif isinstance(day, list):
            hours = day
        else:
            hours = []
        active = [h for h, v in enumerate(hours) if v and v > 0]
        if not active:
            summary = "off"
        elif len(active) == 24:
            summary = "24h"
        else:
            summary = ", ".join(f"{h}:00" for h in active)
        lines.append(f"  {names[i] if i < 7 else i}: {summary}")
    return lines or ["(none — runs all the time)"]


# ---------------------------------------------------------------------------
# Output helpers
# ---------------------------------------------------------------------------

def _lookup_campaign_type(campaign_id: int, user_id: int | None = None) -> str | None:
    """Campaign type by ID, or None if the campaign doesn't exist.

    Asks for the ONE campaign (`ids` restriction) — never a whole-account
    listing, which would both waste rows and miss campaigns beyond the page.
    """
    # _soft: an ID from another account comes back as 403 Access Denied, which
    # for the caller means the same thing as "not here" — a clean message beats
    # a raw API status.
    data = _api_call("campaigns.list", [
        {"ids": [campaign_id]},
        {"limit": 1, "offset": 0, "displayColumns": ["id", "type"]},
    ], user_id, _soft=True)
    if data.get("status") not in (200, 206):
        return None
    campaigns = data.get("campaigns", [])
    return campaigns[0].get("type", "fulltext") if campaigns else None


def _get_campaign_type(campaign_id: int, user_id: int | None = None) -> str:
    """Campaign type (needed for campaigns.update), defaulting to fulltext."""
    return _lookup_campaign_type(campaign_id, user_id) or "fulltext"


# ---------------------------------------------------------------------------
# Commands — Campaigns
# ---------------------------------------------------------------------------

_DATE_UNSET = object()


def _parse_date(value: str | None, flag: str, allow_clear: bool) -> object:
    """`--start-date` / `--end-date`: YYYY-MM-DD (the date-only form the DRAK
    JSON API accepts for datetime fields). On update, 'none' sends nil, which
    campaigns.update documents as "unset". Returns _DATE_UNSET when the
    flag was not given."""
    if value is None:
        return _DATE_UNSET
    if allow_clear and value.lower() == "none":
        return None
    try:
        datetime.strptime(value, "%Y-%m-%d")
    except ValueError:
        _fail_msg(f"{flag} must be YYYY-MM-DD" + (" or 'none'" if allow_clear else "")
                  + f" (got {value!r}).")
    return value


def _put_campaign_dates(campaign: dict, args: argparse.Namespace, allow_clear: bool) -> None:
    for key, attr, flag in (("startDate", "start_date", "--start-date"),
                            ("endDate", "end_date", "--end-date")):
        value = _parse_date(getattr(args, attr, None), flag, allow_clear)
        if value is not _DATE_UNSET:
            campaign[key] = value


def cmd_campaigns(args: argparse.Namespace) -> None:
    """List campaigns."""
    restriction: dict = {"isDeleted": False}

    cols = ["id", "name", "status", "budget.dayBudget", "type",
            "adSelection", "createDate", "startDate", "endDate"]

    campaigns = _fetch_all("campaigns.list", restriction, cols, "campaigns",
                           getattr(args, "user_id", None))

    # Client-side status filter (API doesn't support it in restriction)
    if args.status:
        campaigns = [c for c in campaigns if c.get("status") == args.status]

    if args.json:
        out = []
        for c in campaigns:
            budget = c.get("budget", {}) if isinstance(c.get("budget"), dict) else {}
            out.append({
                "id": c.get("id"),
                "name": c.get("name"),
                "status": c.get("status"),
                "type": c.get("type"),
                "dayBudget": _halere_to_czk(budget.get("dayBudget")),
                "adSelection": c.get("adSelection"),
                "createDate": c.get("createDate"),
                "startDate": c.get("startDate"),
                "endDate": c.get("endDate"),
            })
        _output_json(out)
    else:
        if not campaigns:
            print("No campaigns found.")
            return
        print(f"{'ID':<12} {'Name':<35} {'Status':<10} {'Type':<10} "
              f"{'Day Budget':<12} {'Rotation':<10}")
        print("-" * 96)
        for c in campaigns:
            budget = c.get("budget", {}) if isinstance(c.get("budget"), dict) else {}
            print(f"{c.get('id', ''):<12} {c.get('name', ''):<35} "
                  f"{c.get('status', ''):<10} {c.get('type', ''):<10} "
                  f"{_format_money(budget.get('dayBudget')):<12} "
                  f"{c.get('adSelection') or '—':<10}")


_CHECK_UNSUPPORTED = ("status",)


def _check_campaign(struct: dict, user_id: int | None, label: str, json_out: bool) -> None:
    """`--dry-run`: send the very payload to campaigns.check (same struct as
    create/update; with `id` it checks an update, without it a create). Nothing
    is written. Live 2026-12-21: valid → 200, invalid → 406 with diagnostics
    naming the field (e.g. `campaign_dayBudget_is_too_low`, minimum 30).

    campaigns.check rejects `status` outright ("Struct campaigns[0] cannot
    contain field 'status'", live 2026-12-21), so it is left out of the check
    and reported as `notChecked`. A status-only update has nothing left to
    check: then no request is sent and the preview says so."""
    not_checked = [k for k in _CHECK_UNSUPPORTED if k in struct]
    checked = {k: v for k, v in struct.items() if k not in _CHECK_UNSUPPORTED}
    only_keys = set(checked) <= {"id", "type"}
    if not (only_keys and "id" in struct):
        data = _api_call("campaigns.check", [[checked]], user_id, _soft=True)
        if data.get("status") not in (200, 206) or data.get("diagnostics"):
            _fail("campaigns.check", data)
    if json_out:
        _output_json({"dryRun": True, "valid": True, "sent": checked,
                      "notChecked": {k: struct[k] for k in not_checked}})
    else:
        if only_keys and "id" in struct:
            print(f"Dry run — {label}: nothing campaigns.check can validate; nothing was written.")
        else:
            print(f"Dry run OK — {label} is valid (campaigns.check); nothing was written.")
        for k in not_checked:
            print(f"  not checked (campaigns.check does not accept it): {k} = {struct[k]}")


def cmd_campaign_create(args: argparse.Namespace) -> None:
    """Create a campaign."""
    campaign: dict = {
        "name": args.name,
        "dayBudget": _czk_to_halere(args.day_budget),
        "type": args.type,
    }
    if args.status:
        campaign["status"] = args.status
    regions = _parse_regions(getattr(args, "regions", None))
    if regions is not None:
        campaign["regions"] = regions
    device_bids = _parse_device_bids(getattr(args, "device_bids", None))
    if device_bids is not None:
        campaign["devicesPriceRatio"] = device_bids
    if getattr(args, "ad_selection", None):
        campaign["adSelection"] = args.ad_selection
    _put_campaign_dates(campaign, args, allow_clear=False)

    if getattr(args, "dry_run", False):
        _check_campaign(campaign, getattr(args, "user_id", None), "new campaign", args.json)
        return
    data = _api_call("campaigns.create", [[campaign]], getattr(args, "user_id", None))
    campaign_ids = data.get("campaignIds", [])

    if args.json:
        _output_json({"campaignIds": campaign_ids})
    else:
        print(f"Campaign created: ID {campaign_ids[0] if campaign_ids else '?'}")


def cmd_campaign_update(args: argparse.Namespace) -> None:
    """Update a campaign."""
    # campaigns.update always needs the 'type' field — fetch just this campaign
    # (a whole-account listing used to be paged and silently missed campaign
    # #101 onwards, failing the update with a bogus "not found").
    user_id = getattr(args, "user_id", None)
    dates: dict = {}
    _put_campaign_dates(dates, args, allow_clear=True)   # validate before any call
    campaign_type = _lookup_campaign_type(args.campaign_id, user_id)
    if not campaign_type:
        _fail_msg(f"Campaign {args.campaign_id} not found.", campaignId=args.campaign_id)

    update: dict = {"id": args.campaign_id, "type": campaign_type}
    if args.name:
        update["name"] = args.name
    if args.day_budget is not None:
        update["dayBudget"] = _czk_to_halere(args.day_budget)
    if args.status:
        update["status"] = args.status
    regions = _parse_regions(getattr(args, "regions", None))
    if regions is not None:
        update["regions"] = regions
    device_bids = _parse_device_bids(getattr(args, "device_bids", None))
    if device_bids is not None:
        update["devicesPriceRatio"] = device_bids
    schedule = _parse_schedule(getattr(args, "schedule_json", None))
    if schedule is not _SCHEDULE_UNSET:
        update["schedule"] = schedule  # None = explicit clear (API accepts nil)
    if getattr(args, "ad_selection", None):
        update["adSelection"] = args.ad_selection
    update.update(dates)

    if len(update) == 2:  # only id + type, no actual changes
        _fail_msg("No fields to update.")

    if getattr(args, "dry_run", False):
        _check_campaign(update, user_id, f"update of campaign {args.campaign_id}", args.json)
        return
    data = _api_call("campaigns.update", [[update]], user_id)
    if args.json:
        _output_json({"updated": True, "campaignId": args.campaign_id})
    else:
        print(f"Campaign {args.campaign_id} updated.")


def cmd_campaign_remove(args: argparse.Namespace) -> None:
    """Remove a campaign."""
    if not args.confirm:
        print("ERROR: Requires --confirm flag.", file=sys.stderr)
        sys.exit(1)

    _api_call("campaigns.remove", [[args.campaign_id]], getattr(args, "user_id", None))
    if args.json:
        _output_json({"removed": True, "campaignId": args.campaign_id})
    else:
        print(f"Campaign {args.campaign_id} removed.")


def cmd_campaign_stats(args: argparse.Namespace) -> None:
    """Show campaign statistics."""
    date_from = args.date_from or (datetime.now() - timedelta(days=30)).strftime("%Y-%m-%d")
    date_to = args.date_to or datetime.now().strftime("%Y-%m-%d")

    gran = getattr(args, "granularity", "total")
    restriction: dict = {}
    if args.campaign_id:
        restriction["ids"] = [args.campaign_id]

    cols = ["id", "name"] + stat_columns("campaigns")
    report = _fetch_report("campaigns", restriction, date_from, date_to,
                           cols, granularity=gran,
                           user_id=getattr(args, "user_id", None))

    if args.json:
        for r in report:
            if "stats" in r:
                r["stats"] = _convert_stats_to_czk(r["stats"])
        _output_json(report)
    else:
        if not report:
            print("No data.")
            return
        print(f"Campaign stats ({date_from} — {date_to}):\n")
        for r in report:
            print(f"  {r.get('name', '?')} (ID: {r.get('id')})")
            for s in r.get("stats", []):
                print(f"    {_format_stat_date(s, gran)}"
                      f"Clicks: {s.get('clicks', 0)}  Impr: {s.get('impressions', 0)}  "
                      f"CTR: {_format_share(s.get('ctr'))}  Avg CPC: {_format_money(s.get('avgCpc'))}  "
                      f"Cost: {_format_money(s.get('totalMoney'))}  "
                      f"Conv: {s.get('conversions', 0)}")


def cmd_campaign_targeting(args: argparse.Namespace) -> None:
    """Show geo / device / schedule targeting for a campaign."""
    cols = ["id", "name", "regions.id", "regions.name",
            "devicesPriceRatio", "schedule"]
    data = _api_call("campaigns.list", [
        {"ids": [args.campaign_id]},
        {"limit": 1, "offset": 0, "displayColumns": cols},
    ], getattr(args, "user_id", None))
    campaigns = data.get("campaigns", [])
    if not campaigns:
        print(f"ERROR: Campaign {args.campaign_id} not found.", file=sys.stderr)
        sys.exit(1)
    c = campaigns[0]
    regions = c.get("regions", []) or []
    devices = c.get("devicesPriceRatio", {}) or {}
    schedule = c.get("schedule")

    if args.json:
        _output_json({
            "id": c.get("id"),
            "name": c.get("name"),
            "regions": regions,
            "devicesPriceRatio": devices,
            "schedule": schedule,
        })
    else:
        print(f"Targeting for: {c.get('name', '?')} (ID: {c.get('id')})\n")
        print("Regions (geo):")
        if regions:
            for r in regions:
                print(f"  {r.get('id')}: {r.get('name', '?')}")
        else:
            print("  (all regions)")
        print("\nDevice bid modifiers (%):")
        if devices:
            print(f"  desktop: {devices.get('desktop', 0)}  mobile: {devices.get('mobile', 0)}  "
                  f"tablet: {devices.get('tablet', 0)}  other: {devices.get('other', 0)}")
        else:
            print("  (none)")
        print("\nSchedule (active hours per day):")
        for line in _format_schedule(schedule):
            print(line)


def cmd_campaign_restore(args: argparse.Namespace) -> None:
    """Restore (undelete) a removed campaign."""
    _api_call("campaigns.restore", [[args.campaign_id]], getattr(args, "user_id", None))
    if args.json:
        _output_json({"restored": True, "campaignId": args.campaign_id})
    else:
        print(f"Campaign {args.campaign_id} restored.")


# ---------------------------------------------------------------------------
# change-check: before/after a change (bid or budget boost) + PNO safeguard
# ---------------------------------------------------------------------------

def _window_summary(per_day: dict, days: list[str]) -> dict:
    """Sum daily rows (cost CZK, conversions, value CZK) over `days`."""
    cost = sum(per_day.get(d, (0, 0, 0))[0] for d in days)
    conv = sum(per_day.get(d, (0, 0, 0))[1] for d in days)
    value = sum(per_day.get(d, (0, 0, 0))[2] for d in days)
    n = len(days) or 1
    return {
        "days": len(days),
        "cost_czk": round(cost, 2),
        "costPerDay_czk": round(cost / n, 2),
        "conversions": conv,
        "conversionValue_czk": round(value, 2),
        "pno": round(cost / value, 4) if value else None,
    }


def _over_limit_streak(per_day: dict, days: list[str], limit: float) -> int:
    """Consecutive days at the END of `days` whose PNO is above `limit` (fraction).

    A day with spend and no conversion value counts as over the limit; a day
    without spend breaks the streak (nothing was bought, nothing to judge).
    """
    streak = 0
    for d in reversed(days):
        cost, _conv, value = per_day.get(d, (0, 0, 0))
        if cost <= 0:
            break
        if value and cost / value <= limit:
            break
        streak += 1
    return streak


def cmd_change_check(args: argparse.Namespace) -> None:
    """Compare campaigns before vs after a change and flag the PNO safeguard.

    Built for "we raised bids/budgets on day X — did it pay off, and has the
    agreed safeguard (PNO above N % for M days in a row) fired?". The before
    window is the `--before-days` days ending the day before `--change-date`;
    the after window runs from `--change-date` to `--date-to` (default
    yesterday — today is incomplete and recent conversions are still arriving).
    Figures are per day so windows of different length compare fairly. PNO is
    computed from totalMoney and conversionValue and reported as a FRACTION
    (0.25 = 25 %), unlike the API's own `pno` column (a percentage).
    """
    try:
        change = datetime.strptime(args.change_date, "%Y-%m-%d")
        end = (datetime.strptime(args.date_to, "%Y-%m-%d") if args.date_to
               else datetime.now() - timedelta(days=1))
    except ValueError:
        _fail_msg("--change-date / --date-to must be YYYY-MM-DD.")
    if end < change:
        _fail_msg("--date-to is before --change-date: the after window would be empty.")
    if args.before_days < 1:
        _fail_msg("--before-days must be >= 1.")
    if not 0 < args.pno_limit < 1000:
        _fail_msg("--pno-limit is a percentage (e.g. 25).")

    before_start = change - timedelta(days=args.before_days)
    span = lambda a, b: [(a + timedelta(days=i)).strftime("%Y%m%d")
                         for i in range((b - a).days + 1)]
    before_days = span(before_start, change - timedelta(days=1))
    after_days = span(change, end)
    limit = args.pno_limit / 100

    restriction: dict = {}
    if args.campaign_id:
        restriction["ids"] = args.campaign_id
    report = _fetch_report(
        "campaigns", restriction, before_start.strftime("%Y-%m-%d"), end.strftime("%Y-%m-%d"),
        ["id", "name", "totalMoney", "conversions", "conversionValue"],
        granularity="daily", user_id=getattr(args, "user_id", None))

    wanted = set(args.campaign_id or [])
    rows = []
    account: dict = {}
    for r in report:
        if wanted and r.get("id") not in wanted:
            continue  # the API ignores some restrictions; filter locally
        per_day: dict = {}
        for s in r.get("stats") or []:
            d = str(s.get("date") or "")[:8]
            c, k, v = per_day.get(d, (0, 0, 0))
            per_day[d] = (c + (s.get("totalMoney") or 0) / 100,
                          k + (s.get("conversions") or 0),
                          v + (s.get("conversionValue") or 0))  # value is CZK already
        for d, (c, k, v) in per_day.items():
            a = account.get(d, (0, 0, 0))
            account[d] = (a[0] + c, a[1] + k, a[2] + v)
        before = _window_summary(per_day, before_days)
        after = _window_summary(per_day, after_days)
        if before["cost_czk"] == 0 and after["cost_czk"] == 0:
            continue
        streak = _over_limit_streak(per_day, after_days, limit)
        rows.append({
            "id": r.get("id"),
            "name": r.get("name"),
            "before": before,
            "after": after,
            "costPerDayChangePct": (round((after["costPerDay_czk"] / before["costPerDay_czk"] - 1) * 100)
                                    if before["costPerDay_czk"] else None),
            "overLimitStreak": streak,
            "safeguardTriggered": streak >= args.streak_days,
        })
    rows.sort(key=lambda x: -x["after"]["cost_czk"])
    acc_streak = _over_limit_streak(account, after_days, limit)
    fmt = lambda d: f"{d[:4]}-{d[4:6]}-{d[6:]}"
    result = {
        "changeDate": change.strftime("%Y-%m-%d"),
        "before": {"from": fmt(before_days[0]), "to": fmt(before_days[-1])},
        "after": {"from": fmt(after_days[0]), "to": fmt(after_days[-1])},
        "pnoLimit": limit,
        "streakDays": args.streak_days,
        "account": {
            "before": _window_summary(account, before_days),
            "after": _window_summary(account, after_days),
            "overLimitStreak": acc_streak,
            "safeguardTriggered": acc_streak >= args.streak_days,
        },
        "campaigns": rows,
    }
    if args.json:
        _output_json(result)
        return

    def line(w: dict) -> str:
        pno = f"{w['pno'] * 100:.1f} %" if w["pno"] is not None else "—"
        return (f"{w['costPerDay_czk']:7.0f} Kč/den  {w['conversions']:>3} konv.  "
                f"hodnota {w['conversionValue_czk']:8.0f} Kč  PNO {pno}")

    print(f"Změna od {result['changeDate']}: před {result['before']['from']} → "
          f"{result['before']['to']} ({len(before_days)} d), po {result['after']['from']} → "
          f"{result['after']['to']} ({len(after_days)} d). Pojistka: PNO nad "
          f"{args.pno_limit:g} % {args.streak_days} dny po sobě.")
    if len(after_days) < 3:
        print("Pozor: okno po změně má méně než 3 dny a konverze se ještě dopisují.")
    groups = [("CELÝ ÚČET", result["account"])] + [(f"{x['name']} (id {x['id']})", x) for x in rows]
    for title, x in groups:
        flag = "  ← POJISTKA" if x["safeguardTriggered"] else ""
        print(f"\n{title}{flag}")
        print(f"  před: {line(x['before'])}")
        print(f"  po:   {line(x['after'])}")
        if x["overLimitStreak"]:
            print(f"  nad limitem posledních {x['overLimitStreak']} d po sobě")
