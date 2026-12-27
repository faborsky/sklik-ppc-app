"""Sklik campaign commands on the Fénix REST API (`fenix-*`): the authorized
user, campaigns, groups, ads and negative keywords.

Same engine and token as the Nákupy commands (`sklik/fenix.py`,
`SKLIK_FENIX_REFRESH_TOKEN`), but these endpoints (`/user/*`, `/sklik/*`) take
no `premiseId`. They do not replace the DRAK commands: Fénix (spec 1.30.0) has
no endpoints for positive keywords, keyword suggestions or search-query
reports. What it adds is `dryRun` validation of creates and — the one thing
DRAK cannot do at all — LISTING campaign-level negative keywords.

Written against the OpenAPI spec (v1.30.0). What a live account confirmed on
2026-10-02 and 2026-10-11 and what is still spec-only (details in
`docs/api-notes.md`):

* **verified live** — every read; the server-side dry run and the real create
  of a campaign, a group and an ETA ad (a valid payload answers 2xx, an invalid
  one 422 naming the field); `fenix-negative-add` / `fenix-negative-remove` at
  both levels with all three match types.
* **NOT run live** — `fenix-campaign-create --status active`, the `context` and
  `product` campaign types, `--user-id`, and a 429.

Money, per field:

* **haléře** — `budget.dayBudget` (campaigns) and `cpc` (groups): verified
  live, a 30 Kč budget reads `3000` and a 3 Kč bid reads `300`.
  `exhaustedDayBudget` and `cpm` are haléře per the spec (not seen live). The
  CLI takes CZK on the flags and converts; the human output converts back.
  `--json` passes the raw API payload through untouched (haléře), like the
  Nákupy commands do.
* **CZK** — `credit` / `creditWithVat` of `/user/me/credit`: verified live
  (same number as DRAK's `credit` command).
* **not stated** — `agencyLimit` of `/user/me/credit` ("Limit assigned by
  agency", an integer with no unit). Printed raw, never converted.

`devices.maxCpcMultiplier` is deliberately NOT requested: the spec words it
exactly like the Nákupy field of the same name ("multiplier in percent"), which
live data showed to be a signed modifier instead — showing it here would mean
guessing which of the two it is.
"""
from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime

import sklik.fenix as fenix
from sklik.api import _fail_msg
from sklik.args import _parse_ids
from sklik.formatting import _czk_to_halere, _format_money, _format_share, _output_json
from sklik.reports import _stats_window

# The listings return only the attributes named in the `a` query parameter, and
# the spec does not say what comes back when it is omitted — so every listing
# asks for its columns explicitly. `isDeleted` rides along so the deleted-filter
# can be re-applied client-side (see `_live`).
_CAMPAIGN_ATTRS = ("id", "name", "type", "status", "isDeleted", "adSelection",
                   "paymentMethod", "createDate", "exhaustedDayBudget",
                   "budget.id", "budget.name", "budget.dayBudget",
                   "startDate", "endDate",
                   # `capping` as a whole is a 422 — only its dotted fields work
                   "capping.maxImpressions", "capping.maxImpressionsPeriod",
                   # read live 2026-12-18 for every campaign type incl. zbozi/simple
                   "excludedUrls",
                   # spec 1.57.0 (2026-12-17); null on campaigns without one (live 2026-12-18)
                   "biddingStrategy")
_GROUP_ATTRS = ("id", "name", "status", "isDeleted", "createDate", "cpc", "cpm")
_AD_ATTRS = ("id", "type", "status", "adStatus", "isDeleted", "createDate",
             "startDate", "endDate",
             # ETA
             "headline1", "headline2", "headline3", "description", "description2",
             "path1", "path2", "finalUrl", "mobileFinalUrl", "trackingTemplate",
             # banner / combined naming, so non-ETA rows are not blank
             "name", "shortLine", "longLine", "companyName")
_NEGATIVE_ATTRS = ("name", "matchType", "network")
_ACCOUNT_ATTRS = ("id", "username", "access", "agencyStatus", "relationStatus")

# Fénix calls the broad negative match plain `negative` (DRAK: `negativeBroad`).
# The DRAK spelling is accepted too, so both command families take the same value.
_MATCH_ALIASES = {"negativeBroad": "negative"}


def _s(value: object, default: str = "") -> str:
    """A table cell: a listing only carries the attributes it has a value for,
    and a null in a padded column would crash the f-string format spec."""
    return default if value is None else str(value)


def _live(items: list[dict]) -> list[dict]:
    """Drop deleted rows. `isDeleted=false` is sent as a query filter as well;
    this repeats it locally so a filter the API ignored cannot pass unnoticed
    (DRAK ignores most of its filters — same belt and braces as `shop-items`)."""
    return [i for i in items if not i.get("isDeleted")]


def _negatives_path(campaign_id: int, group_id: int | None) -> str:
    """Negative-keyword collection of a campaign, or of one of its groups."""
    base = f"/sklik/campaigns/{campaign_id}"
    if group_id:
        base += f"/groups/{group_id}"
    return f"{base}/negative-keywords/"


def _negative_item(args: argparse.Namespace) -> dict:
    return {"name": args.name,
            "matchType": _MATCH_ALIASES.get(args.match_type, args.match_type)}


def _negative_body(args: argparse.Namespace, item: dict) -> dict:
    """Write body of the negative-keyword add/delete. `network` (spec 1.40.0) is
    one value for the whole body; omitted → server default by campaign type on
    add, BOTH networks on delete."""
    body: dict = {"negativeKeywords": [item]}
    if getattr(args, "network", None):
        body["network"] = args.network
    return body


def _created_ids(data: dict) -> list:
    return [i.get("id") for i in data.get("items") or [] if isinstance(i, dict)]


def _report_create(args: argparse.Namespace, label: str, key: str, data: dict,
                   **extra: object) -> None:
    """Shared output of the create commands (real create and server dry run).

    `extra` (e.g. the status a campaign was created with) is added to the JSON
    and shown in brackets in the human output."""
    if args.dry_run:
        # dryRun=true: the API validated the payload and persisted nothing. The
        # spec gives the dry-run answer no shape of its own (seen live for a
        # campaign: `{"items": []}`), so it is passed on as-is.
        if args.json:
            _output_json({"dryRun": True, "valid": True, "response": data})
        else:
            print(f"Dry run OK — {label.lower()} payload is valid; nothing was created.")
            if data:
                print(f"API response: {json.dumps(data, ensure_ascii=False)}")
        return
    ids = _created_ids(data)
    if args.json:
        _output_json({key: ids, **extra})
    else:
        note = ", ".join(f"{k}: {v}" for k, v in extra.items())
        print(f"{label} created: ID {ids[0] if ids else '?'}"
              + (f" ({note})" if note else ""))


def _local_dry_run(args: argparse.Namespace, method: str, path: str, body: dict) -> None:
    """`--dry-run` for the negative-keyword writes, which have NO `dryRun`
    parameter in the spec. Sending one would risk the API ignoring it and
    performing the write, so nothing is sent at all: the request is only shown.
    That makes it a preview, not a validation — and the output says so."""
    if args.json:
        _output_json({"dryRun": "local", "validated": False,
                      "wouldSend": {"method": method, "path": path, "body": body}})
    else:
        print(f"Dry run (local only — this endpoint has no server-side dryRun, "
              f"so nothing was validated or sent):\n  {method} {path}\n"
              f"  body: {json.dumps(body, ensure_ascii=False)}")


# ---------------------------------------------------------------------------
# User
# ---------------------------------------------------------------------------

def cmd_fenix_me(args: argparse.Namespace) -> None:
    """Who the Fénix token acts as, and which scopes it carries."""
    d = fenix.call("GET", "/user/me")

    if args.json:
        _output_json(d)
        return
    print(f"User:    {d.get('userName', '—')} (ID {d.get('userId', '—')})")
    actor = d.get("actor")
    if actor:
        print(f"Actor:   {actor.get('userName', '—')} (ID {actor.get('userId', '—')}) "
              "— acting on the user's behalf")
    print(f"Scopes:  {', '.join(d.get('scope') or []) or '—'}")


def cmd_fenix_credit(args: argparse.Namespace) -> None:
    """Credit of the authorized user (CZK), or the agency limit of a client."""
    d = fenix.call("GET", "/user/me/credit")

    if args.json:
        _output_json(d)
        return
    print(f"Agency status:       {d.get('agencyStatus', '—')}")
    print(f"Verified in wallet:  {d.get('verifiedInWallet', '—')}")
    if "credit" in d:
        # Plain CZK per the spec — not haléře, do NOT use _format_money.
        print(f"Credit:              {d.get('credit')} Kč "
              f"(with VAT {d.get('creditWithVat')} Kč)")
    else:
        # Agency clients get `agencyLimit` instead of a credit. The spec gives
        # it no unit, so it is printed as-is rather than labelled Kč or haléře.
        print(f"Agency limit:        {_s(d.get('agencyLimit'), '—')} (unit not documented)")


def cmd_fenix_accounts(args: argparse.Namespace) -> None:
    """Accounts (own and managed) the token can access — IDs for --user-id."""
    data = fenix.call("GET", "/user/linked-accounts", {"a": list(_ACCOUNT_ATTRS)})
    accounts = data.get("items") or []

    if args.json:
        _output_json(accounts)
        return
    if not accounts:
        print("No accessible accounts.")
        return
    print(f"{'ID':<12} {'Username':<40} {'Access':<7} {'Relation':<9} {'Agency'}")
    print("-" * 86)
    for a in accounts:
        print(f"{_s(a.get('id')):<12} {_s(a.get('username')):<40} "
              f"{_s(a.get('access')):<7} {_s(a.get('relationStatus')):<9} "
              f"{a.get('agencyStatus') or '—'}")


# ---------------------------------------------------------------------------
# Listings
# ---------------------------------------------------------------------------

# Statistics inside the listings: `statisticsDateFrom/To` add the columns named in
# `a`, `statisticConditions` filter by them on the server (conditions are ANDed).
# Live 2026-12-21 (reported in PR #37): money is haléře in the columns AND in the
# conditions, `pno` / `ctr` are 0-1 fractions, and `a=statistics` is a 422.
_STAT_ATTRS = ("impressions", "clicks", "ctr", "totalMoney", "conversions", "conversionValue", "pno")
_MONEY_STAT_ATTRS = frozenset({"totalMoney", "conversionValue"})
_WHERE_OPS = ("gt", "ge", "lt", "le")


def _where_condition(raw: str) -> str:
    """`totalMoney:gt:1000` (CZK) → `totalMoney:gt:100000` (haléře)."""
    attr, op, value = (raw.split(":") + ["", ""])[:3]
    if raw.count(":") != 2 or attr not in _STAT_ATTRS or op not in _WHERE_OPS:
        _fail_msg(f"--where wants COLUMN:OP:VALUE, got '{raw}'. "
                  f"Columns: {', '.join(_STAT_ATTRS)}; operators: {', '.join(_WHERE_OPS)}.")
    try:
        number = float(value.replace(",", "."))
    except ValueError:
        _fail_msg(f"--where '{raw}': '{value}' is not a number.")
    if attr in _MONEY_STAT_ATTRS:
        number = _czk_to_halere(number)
    elif attr in ("pno", "ctr") and number >= 5:
        _fail_msg(f"--where '{raw}': {attr} is a fraction — write 25 % as 0.25.")
    return f"{attr}:{op}:{number:.6f}".rstrip("0").rstrip(".")


def _stats_params(args: argparse.Namespace) -> dict:
    """Query params of --date-from / --date-to / --where; empty when none is given."""
    where = args.where or []
    if not (args.date_from or args.date_to or where):
        return {}
    date_from, date_to = _stats_window(args)
    params: dict = {"statisticsDateFrom": date_from, "statisticsDateTo": date_to}
    if where:
        params["statisticConditions"] = [_where_condition(w) for w in where]
    return params


def _listing_params(attrs: tuple[str, ...], stats: dict) -> dict:
    return {"a": [*attrs, *(_STAT_ATTRS if stats else ())], "isDeleted": "false",
            "order": "id:ASC", **stats}


def _print_stats(rows: list[dict], stats: dict) -> None:
    """Statistics table under a listing (haléře and fractions, as the API sends them)."""
    if not stats:
        return
    print(f"\nStatistics {stats['statisticsDateFrom']} — {stats['statisticsDateTo']}:")
    print(f"{'ID':<12} {'Impr':>9} {'Clicks':>8} {'CTR':>8} {'Cost':>14} {'Conv':>6} {'Value':>15} {'PNO':>9}")
    for r in rows:
        print(f"{_s(r.get('id')):<12} {_s(r.get('impressions'), '0'):>9} {_s(r.get('clicks'), '0'):>8} "
              f"{_format_share(r.get('ctr')):>8} {_format_money(r.get('totalMoney')):>14} "
              f"{_s(r.get('conversions'), '0'):>6} {_format_money(r.get('conversionValue')):>15} "
              f"{_format_share(r.get('pno') or None):>9}")


def cmd_fenix_campaigns(args: argparse.Namespace) -> None:
    """List campaigns."""
    stats = _stats_params(args)
    params = _listing_params(_CAMPAIGN_ATTRS, stats)
    if args.status:
        params["status"] = args.status
    campaigns = _live(fenix.fetch_all_offset("/sklik/campaigns/", params))
    if args.status:
        campaigns = [c for c in campaigns if c.get("status") == args.status]

    if args.json:
        _output_json(campaigns)
        return
    if not campaigns:
        print("No campaigns found.")
        return
    print(f"{'ID':<12} {'Name':<35} {'Status':<10} {'Type':<10} "
          f"{'Day Budget':<12} {'Rotation':<10} {'Start':<11} {'End':<11} {'Cap':<10} {'Excl'}")
    print("-" * 130)
    for c in campaigns:
        budget = c.get("budget") or {}
        cap = c.get("capping") or {}
        cap_txt = (f"{cap['maxImpressions']}/{cap.get('maxImpressionsPeriod') or '?'}"
                   if cap.get("maxImpressions") else "—")
        # budget.dayBudget is haléře (spec: `BudgetResponse`).
        print(f"{_s(c.get('id')):<12} {_s(c.get('name')):<35} "
              f"{_s(c.get('status')):<10} {_s(c.get('type')):<10} "
              f"{_format_money(budget.get('dayBudget')):<12} "
              f"{c.get('adSelection') or '—':<10} "
              f"{(c.get('startDate') or '—')[:10]:<11} "
              f"{(c.get('endDate') or '—')[:10]:<11} {cap_txt:<10} "
              f"{len(c.get('excludedUrls') or []) or '—'}")
    _print_stats(campaigns, stats)


def cmd_fenix_groups(args: argparse.Namespace) -> None:
    """List the ad groups of one campaign."""
    stats = _stats_params(args)
    groups = _live(fenix.fetch_all_offset(
        f"/sklik/campaigns/{args.campaign_id}/groups/", _listing_params(_GROUP_ATTRS, stats)))

    if args.json:
        _output_json(groups)
        return
    if not groups:
        print("No groups found.")
        return
    print(f"{'ID':<12} {'Name':<35} {'Status':<10} {'Max CPC':<12} {'Max CPM'}")
    print("-" * 84)
    for g in groups:
        # cpc / cpm are haléře (spec: "Max CPC in hellers").
        print(f"{_s(g.get('id')):<12} {_s(g.get('name')):<35} "
              f"{_s(g.get('status')):<10} {_format_money(g.get('cpc')):<12} "
              f"{_format_money(g.get('cpm'))}")
    _print_stats(groups, stats)


def cmd_fenix_ads(args: argparse.Namespace) -> None:
    """List the ads of one group."""
    stats = _stats_params(args)
    ads = _live(fenix.fetch_all_offset(
        f"/sklik/campaigns/{args.campaign_id}/groups/{args.group_id}/ads/",
        _listing_params(_AD_ATTRS, stats)))

    if args.json:
        _output_json(ads)
        return
    if not ads:
        print("No ads found.")
        return
    for a in ads:
        dates = ""
        if a.get("startDate") or a.get("endDate"):
            dates = (f"  {(a.get('startDate') or '…')[:10]} → "
                     f"{(a.get('endDate') or '…')[:10]}")
        print(f"[{a.get('id')}] {_s(a.get('type'), '?')}  "
              f"status={_s(a.get('status'), '—')}  approval={_s(a.get('adStatus'), '—')}"
              f"{dates}")
        if a.get("type") == "eta":
            heads = [a.get(k) for k in ("headline1", "headline2", "headline3")]
            print(f"    {' | '.join(h for h in heads if h)}")
            descs = [a.get(k) for k in ("description", "description2")]
            print(f"    {' '.join(d for d in descs if d)}")
        else:
            title = a.get("shortLine") or a.get("name")
            if title:
                print(f"    {title}")
        if a.get("finalUrl"):
            print(f"    → {a['finalUrl']}")
    _print_stats(ads, stats)


def cmd_fenix_negatives(args: argparse.Namespace) -> None:
    """List negative keywords of a campaign (campaign level) or of one group."""
    params: dict = {"a": list(_NEGATIVE_ATTRS)}
    if getattr(args, "network", None):
        params["network"] = args.network
    negatives = fenix.fetch_all_offset(
        _negatives_path(args.campaign_id, args.group_id), params)

    if args.json:
        _output_json(negatives)
        return
    level = (f"group {args.group_id}" if args.group_id
             else f"campaign {args.campaign_id} (campaign level)")
    if not negatives:
        print(f"No negative keywords on {level}.")
        return
    print(f"Negative keywords on {level}: {len(negatives)}\n")
    print(f"{'Keyword':<40} {'Match Type':<16} Network")
    print("-" * 66)
    for n in negatives:
        print(f"{_s(n.get('name')):<40} {_s(n.get('matchType')):<16} {_s(n.get('network'), '-')}")


# ---------------------------------------------------------------------------
# Writes
# ---------------------------------------------------------------------------

def cmd_fenix_campaign_create(args: argparse.Namespace) -> None:
    """Create a campaign — paused unless --status active is passed."""
    # `suspend` is the paused value of the spec's Status enum (active|suspend).
    # A campaign created by a script should never start spending by default.
    status = args.status or "suspend"
    campaign: dict = {
        "type": args.type,
        "name": args.name,
        "budget": {"dayBudget": _czk_to_halere(args.day_budget)},  # haléře
        "status": status,
    }
    if args.ad_selection:
        campaign["adSelection"] = args.ad_selection

    data = fenix.call("POST", "/sklik/campaigns/",
                      {"dryRun": "true"} if args.dry_run else None, body=campaign)
    _report_create(args, "Campaign", "campaignIds", data, status=status)


def cmd_fenix_group_create(args: argparse.Namespace) -> None:
    """Create an ad group in a campaign."""
    if args.cpc is None and args.cpm is None:
        # The spec requires only `name`, and does not say what bid a group gets
        # without one. A CLI rule, not an API one: never leave a bid to an
        # undocumented server default.
        _fail_msg("--cpc or --cpm is required. The API itself accepts a group "
                  "without a bid, but the spec does not say what bid it then gets.")
    group: dict = {"name": args.name}
    if args.cpc is not None:
        group["cpc"] = _czk_to_halere(args.cpc)   # haléře
    if args.cpm is not None:
        group["cpm"] = _czk_to_halere(args.cpm)   # haléře
    if args.status:
        group["status"] = args.status

    data = fenix.call("POST", f"/sklik/campaigns/{args.campaign_id}/groups/",
                      {"dryRun": "true"} if args.dry_run else None, body=group)
    _report_create(args, "Group", "groupIds", data)


def cmd_fenix_ad_create(args: argparse.Namespace) -> None:
    """Create an ETA ad in a group.

    No `status`: the spec allows it, the live API answers 422 "status: Invalid
    field value" for both values (2026-10-11). The ad is always created active.
    """
    ad: dict = {
        "type": "eta",
        "headline1": args.headline1,
        "headline2": args.headline2,
        "description": args.description1,
        "finalUrl": args.final_url,
    }
    for key, value in (("headline3", args.headline3),
                       ("description2", args.description2),
                       ("path1", args.path1), ("path2", args.path2),
                       ("mobileFinalUrl", args.mobile_final_url),
                       ("trackingTemplate", args.tracking_template)):
        if value:
            ad[key] = value

    data = fenix.call(
        "POST", f"/sklik/campaigns/{args.campaign_id}/groups/{args.group_id}/ads/",
        {"dryRun": "true"} if args.dry_run else None, body=ad)
    _report_create(args, "Ad", "adIds", data)


def _negative_items(args: argparse.Namespace) -> list[dict]:
    """[{name, matchType}] from --name / --match-type or --keywords-json
    (`[{"name": "kw", "matchType": "negativePhrase"}, …]` or plain strings,
    which take --match-type). matchType is normalised to Fénix spelling."""
    default = getattr(args, "match_type", None) or "negative"
    keywords_json = getattr(args, "keywords_json", None)
    if keywords_json:
        if args.name:
            _fail_msg("Use --name or --keywords-json, not both.")
        try:
            raw = json.loads(keywords_json)
        except json.JSONDecodeError as e:
            _fail_msg(f"Invalid --keywords-json: {e}")
        if not isinstance(raw, list) or not raw:
            _fail_msg('--keywords-json wants a non-empty list: [{"name": "kw", "matchType": "negativePhrase"}, …]')
        items = []
        for k in raw:
            name = k.get("name") if isinstance(k, dict) else k
            mt = (k.get("matchType") if isinstance(k, dict) else None) or default
            if not isinstance(name, str) or not name.strip():
                _fail_msg(f"--keywords-json: every item needs a name (got {k!r}).")
            items.append({"name": name.strip(), "matchType": _MATCH_ALIASES.get(mt, mt)})
    elif args.name:
        items = [{"name": args.name, "matchType": _MATCH_ALIASES.get(default, default)}]
    else:
        _fail_msg("Give --name (with --match-type) or --keywords-json.")
    bad = [i for i in items if i["matchType"] not in ("negative", "negativePhrase", "negativeExact")]
    if bad:
        _fail_msg(f"Bad match type for: {', '.join(i['name'] for i in bad)} "
                  "(negative / negativeBroad, negativePhrase, negativeExact).")
    seen, unique = set(), []
    for i in items:
        key = (i["name"].lower(), i["matchType"])
        if key not in seen:
            seen.add(key)
            unique.append(i)
    return unique


def _negative_key(item: dict) -> tuple[str, str]:
    mt = _MATCH_ALIASES.get(item.get("matchType"), item.get("matchType"))
    return ((item.get("name") or "").lower(), mt)


def _current_negatives(args: argparse.Namespace) -> list[dict]:
    return fenix.fetch_all_offset(_negatives_path(args.campaign_id, args.group_id),
                                  {"a": list(_NEGATIVE_ATTRS)})


def cmd_fenix_negative_add(args: argparse.Namespace) -> None:
    """Add negative keywords at campaign level, or to one group — one (--name)
    or a batch (--keywords-json). The current list is read first: keywords
    already there (in --network, or in any network without it) are skipped, so
    the add only appends."""
    path = _negatives_path(args.campaign_id, args.group_id)
    items = _negative_items(args)
    network = getattr(args, "network", None)
    existing = _current_negatives(args)
    if network:
        have = {_negative_key(k) for k in existing if k.get("network") in (network, None)}
        partial: list[dict] = []
    else:
        have = {_negative_key(k) for k in existing}
        nets: dict = {}
        for k in existing:
            nets.setdefault(_negative_key(k), set()).add(k.get("network"))
        # Only worth a note where the level evidently uses BOTH networks: a campaign
        # accepts only its own type's network (live 2026-11-22).
        level_nets = {k.get("network") for k in existing if k.get("network")}
        partial = [{**i, "onlyIn": sorted(n for n in nets[_negative_key(i)] if n)} for i in items
                   if len(level_nets) > 1 and _negative_key(i) in nets
                   and len({n for n in nets[_negative_key(i)] if n}) == 1]
    new = [i for i in items if _negative_key(i) not in have]
    skipped = [i for i in items if i not in new]
    body = {"negativeKeywords": new, **({"network": network} if network else {})}
    if args.dry_run:
        if new:
            _local_dry_run(args, "POST", path, body)
        if skipped:
            print(f"NOTE: already present, would be skipped: {', '.join(i['name'] for i in skipped)}",
                  file=sys.stderr)
        return
    if new:
        fenix.call("POST", path, body=body)   # 201, no body
    level = "group" if args.group_id else "campaign"
    if args.json:
        out: dict = {"added": len(new), "level": level, "campaignId": args.campaign_id,
                     "groupId": args.group_id, "network": network,
                     "addedKeywords": new, "alreadyPresent": skipped}
        if len(items) == 1 and not getattr(args, "keywords_json", None):
            out["negativeKeyword"] = items[0]
        if partial:
            out["presentInOneNetworkOnly"] = partial
        _output_json(out)
    else:
        print(f"Added {len(new)} negative keyword(s) ({level} level"
              f"{', network ' + network if network else ''})"
              + (f": {', '.join(i['name'] + ' [' + i['matchType'] + ']' for i in new)}" if new else "")
              + (f"; already present, skipped: {', '.join(i['name'] for i in skipped)}" if skipped else ""))
    if partial:
        print("NOTE: skipped as present, but only in one network — re-run with --network "
              "to add them to the other one: "
              + ", ".join(f"{p['name']} [{'/'.join(p['onlyIn'])}]" for p in partial), file=sys.stderr)


def cmd_fenix_negative_remove(args: argparse.Namespace) -> None:
    """Permanently delete negative keywords (matched by text + match type) —
    one (--name) or a batch (--keywords-json). The current list is read first;
    keywords that are not there are reported and not sent."""
    # Negative keywords have no IDs in Fénix — the delete names them by
    # name + matchType, in the request body of a POST to `…/delete`.
    path = _negatives_path(args.campaign_id, args.group_id) + "delete"
    if args.name and not args.match_type:
        _fail_msg("--match-type is required with --name (which match type to delete).")
    items = _negative_items(args)
    network = getattr(args, "network", None)
    have = {_negative_key(k) for k in _current_negatives(args)
            if not network or k.get("network") in (network, None)}
    found = [i for i in items if _negative_key(i) in have]
    missing = [i for i in items if i not in found]
    body = {"negativeKeywords": found, **({"network": network} if network else {})}
    if args.dry_run:
        if found:
            _local_dry_run(args, "POST", path, body)
        if missing:
            print(f"NOTE: not found, would not be sent: {', '.join(i['name'] for i in missing)}",
                  file=sys.stderr)
        return
    if not args.confirm:
        _fail_msg("Requires --confirm flag.")
    if not found:
        _fail_msg("None of the given negative keywords are there"
                  + (f" in network {network}" if network else "") + " — nothing removed.",
                  notFound=missing)

    fenix.call("POST", path, body=body)   # 204, no body
    level = "group" if args.group_id else "campaign"
    if args.json:
        out: dict = {"removed": True, "level": level,
                     "campaignId": args.campaign_id, "groupId": args.group_id,
                     "network": network or "both",
                     "removedKeywords": found, "notFound": missing}
        if len(items) == 1 and not getattr(args, "keywords_json", None):
            out["negativeKeyword"] = items[0]
        _output_json(out)
    else:
        print(f"Removed {len(found)} negative keyword(s) ({level} level, "
              f"{'network ' + network if network else 'both networks'})"
              + (f"; not found: {', '.join(i['name'] for i in missing)}" if missing else ""))


# ---------------------------------------------------------------------------
# Updates (PATCH) — spec 1.34.0
# ---------------------------------------------------------------------------

# A date flag takes YYYY-MM-DD, or `none` to clear the date (the API takes
# null). The spec types the dates as date-time; a bare date was accepted live
# (2026-10-22) and is stored as midnight local time (`…T00:00:00+01:00`).
_CLEAR = "none"

# Ad types whose PATCH schema has a `name` (UpdateAdBanner, UpdateAdBranding).
_NAMED_AD_TYPES = ("banner", "branding")


def _date_value(value: str | None, flag: str) -> str | None:
    """`YYYY-MM-DD` → the same string (validated); `none` → None (= clear)."""
    if value is None or value.lower() == _CLEAR:
        return None
    try:
        datetime.strptime(value, "%Y-%m-%d")
    except ValueError:
        _fail_msg(f"{flag} must be YYYY-MM-DD or '{_CLEAR}' (got {value!r}).")
    return value


def _put_dates(body: dict, args: argparse.Namespace) -> None:
    """Add --start-date / --end-date to a PATCH body when given."""
    for key, attr, flag in (("startDate", "start_date", "--start-date"),
                            ("endDate", "end_date", "--end-date")):
        raw = getattr(args, attr, None)
        if raw is not None:
            body[key] = _date_value(raw, flag)


def _campaign_info(campaign_id: int, attrs: tuple[str, ...] = ("id", "type")) -> dict:
    """One campaign's attributes; a PATCH body needs at least its `type`.

    *(live 2026-11-27)* a single `ids=<id>` is rejected with 422 (the server
    reads one repeated value as a scalar), while the spec's `id=<id>` filters
    to that campaign. The loop checks the ID in case the filter is ever ignored."""
    data = fenix.call("GET", "/sklik/campaigns/", {"id": campaign_id, "a": list(attrs)})
    for c in data.get("items") or []:
        if c.get("id") == campaign_id and c.get("type"):
            return c
    _fail_msg(f"Campaign {campaign_id} not found.", campaignId=campaign_id)
    return {}  # unreachable, _fail_msg exits


def _report_update(args: argparse.Namespace, label: str, sent: dict,
                   **ids: object) -> None:
    """Shared output of the update commands (real PATCH and server dry run)."""
    if args.json:
        _output_json({"updated": not args.dry_run, "dryRun": args.dry_run,
                      **ids, "sent": sent})
        return
    changed = ", ".join(f"{k}={json.dumps(v, ensure_ascii=False)}"
                        for k, v in sent.items() if k != "type")
    if args.dry_run:
        print(f"Dry run OK — {label} update is valid; nothing was changed.\n  {changed}")
    else:
        print(f"{label} updated: {changed}")


def cmd_fenix_campaign_update(args: argparse.Namespace) -> None:
    """Update a campaign: status, budgets, dates, frequency cap, excluded URLs."""
    body: dict = {}
    if args.name:
        body["name"] = args.name
    if args.status:
        body["status"] = args.status
    if args.day_budget is not None:
        body["budget"] = {"dayBudget": _czk_to_halere(args.day_budget)}   # haléře
    if args.total_budget is not None:
        # null = no total budget limit
        body["totalBudget"] = (None if args.total_budget.lower() == _CLEAR
                               else _czk_to_halere(_czk(args.total_budget, "--total-budget")))
    _put_dates(body, args)

    if args.no_capping:
        if any(v is not None for v in (args.capping_max, args.capping_period,
                                       args.capping_min_delay, args.capping_min_delay_period)):
            _fail_msg("--no-capping cannot be combined with other --capping-* flags.")
        body["capping"] = None
    else:
        capping: dict = {}
        if args.capping_max is not None:
            capping["maxImpressions"] = args.capping_max
        if args.capping_period:
            capping["maxImpressionsPeriod"] = args.capping_period
        if args.capping_min_delay is not None:
            capping["minDelay"] = args.capping_min_delay
        if args.capping_min_delay_period:
            capping["minDelayPeriod"] = args.capping_min_delay_period
        # Pairs go together: the spec does not say whether a PATCH merges the
        # nested object or replaces it, and a lone period could wipe the count.
        for a, b in (("maxImpressions", "maxImpressionsPeriod"),
                     ("minDelay", "minDelayPeriod")):
            if (a in capping) != (b in capping):
                _fail_msg("--capping-max needs --capping-period and "
                          "--capping-min-delay needs --capping-min-delay-period "
                          "(and vice versa).")
        if capping:
            body["capping"] = capping

    add = getattr(args, "add_excluded_urls", None) or []
    remove = getattr(args, "remove_excluded_urls", None) or []
    excl_modes = sum(bool(x) for x in (args.no_excluded_urls, args.excluded_urls, add or remove))
    if excl_modes > 1:
        _fail_msg("Use one of --excluded-urls (replace), --no-excluded-urls (clear) or "
                  "--add-excluded-urls / --remove-excluded-urls (edit the current list).")
    touches_excl = excl_modes == 1

    if not body and not touches_excl:
        _fail_msg("No fields to update.")

    # The PATCH replaces the whole excludedUrls list and the web UI's change history
    # does not log it, so the current list is always read first and reported as
    # `excludedUrlsBefore` — a replaced list cannot be recovered afterwards.
    before: list | None = None
    if touches_excl:
        info = _campaign_info(args.campaign_id, ("id", "type", "excludedUrls"))
        campaign_type = args.type or info["type"]
        before = list(info.get("excludedUrls") or [])
        if args.no_excluded_urls:
            body["excludedUrls"] = []
        elif args.excluded_urls:
            body["excludedUrls"] = args.excluded_urls   # replaces the whole list
        else:
            gone = {u.strip().lower() for u in remove}
            missing = [u for u in remove if u.strip().lower() not in {b.lower() for b in before}]
            if missing:
                print(f"NOTE: not in the current list, nothing to remove: {', '.join(missing)}",
                      file=sys.stderr)
            after = [u for u in before if u.lower() not in gone]
            have = {u.lower() for u in after}
            for u in add:
                if u.strip().lower() not in have:
                    after.append(u.strip())
                    have.add(u.strip().lower())
            if after == before:
                _fail_msg("Excluded URLs already match — nothing to change.",
                          campaignId=args.campaign_id, excludedUrls=before)
            body["excludedUrls"] = after
    else:
        campaign_type = args.type or _campaign_info(args.campaign_id)["type"]
    if "capping" in body and campaign_type == "simple":
        _fail_msg("Campaigns of type 'simple' have no frequency cap in the API.")
    if "excludedUrls" in body and campaign_type == "social":
        _fail_msg("Campaigns of type 'social' have no excluded URLs in the API.")
    body = {"type": campaign_type, **body}
    fenix.call("PATCH", f"/sklik/campaigns/{args.campaign_id}/",
               {"dryRun": "true"} if args.dry_run else None, body=body)
    extra: dict = {"campaignId": args.campaign_id}
    if before is not None:
        extra["excludedUrlsBefore"] = before
        if not args.json:
            after = body["excludedUrls"]
            print(f"Excluded URLs BEFORE ({len(before)}): {', '.join(before) or '—'}")
            print(f"Excluded URLs AFTER  ({len(after)}): {', '.join(after) or '—'}")
    _report_update(args, f"Campaign {args.campaign_id}", body, **extra)


def _czk(value: str, flag: str) -> float:
    try:
        return float(value)
    except ValueError:
        _fail_msg(f"{flag} must be an amount in CZK or '{_CLEAR}' (got {value!r}).")
        return 0.0  # unreachable


def _ad_types(campaign_id: int, group_id: int, ad_ids: list[int]) -> dict[int, str]:
    """`type` of each ad (the PATCH body needs it), read from the group's
    listing — one walk of the group instead of one call per ad."""
    ads = fenix.fetch_all_offset(
        f"/sklik/campaigns/{campaign_id}/groups/{group_id}/ads/",
        {"a": ["id", "type"], "isDeleted": "false", "order": "id:ASC"})
    types = {a.get("id"): a.get("type") for a in _live(ads)}
    missing = [i for i in ad_ids if not types.get(i)]
    if missing:
        _fail_msg(f"Ads not found in group {group_id}: "
                  f"{', '.join(map(str, missing))}.", adIds=missing)
    return {i: types[i] for i in ad_ids}


def _group_capping(args: argparse.Namespace) -> dict | bool:
    """`capping` for a group PATCH from the --capping-* flags, or False when no
    capping flag was given. There is no way to REMOVE a group cap through the
    API (live 2026-12-18): Fénix answers `capping: null` with 204 and changes
    nothing, DRAK `groups.update` rejects 0 (406) and null (400)."""
    capping: dict = {}
    if args.capping_max is not None:
        capping["maxImpressions"] = args.capping_max
    if args.capping_period:
        capping["maxImpressionsPeriod"] = args.capping_period
    if args.capping_min_delay is not None:
        capping["minDelay"] = args.capping_min_delay
    if args.capping_min_delay_period:
        capping["minDelayPeriod"] = args.capping_min_delay_period
    for a, b in (("maxImpressions", "maxImpressionsPeriod"), ("minDelay", "minDelayPeriod")):
        if (a in capping) != (b in capping):
            _fail_msg("--capping-max needs --capping-period and "
                      "--capping-min-delay needs --capping-min-delay-period (and vice versa).")
    return capping or False


def cmd_fenix_group_update(args: argparse.Namespace) -> None:
    """Update one ad group: name, status, max CPC / CPM, group frequency cap.

    PATCH /sklik/campaigns/{c}/groups/{g}/ (spec 1.58.0, `UpdateGroupAttributes`):
    every field optional, money in haléře; a cap cannot be removed (see `_group_capping`).
    `--dry-run` = the API's own dryRun=true (validates, persists nothing)."""
    body: dict = {}
    if args.name:
        body["name"] = args.name
    if args.status:
        body["status"] = args.status
    if args.cpc is not None:
        body["cpc"] = _czk_to_halere(args.cpc)
    if args.cpm is not None:
        body["cpm"] = _czk_to_halere(args.cpm)
    capping = _group_capping(args)
    if capping is not False:
        body["capping"] = capping
    if not body:
        _fail_msg("No fields to update.")
    path = f"/sklik/campaigns/{args.campaign_id}/groups/{args.group_id}/"
    if args.dry_run and "capping" in body:
        # dryRun=true with `capping` is an HTTP 500 on the live API (2026-12-18),
        # while the same PATCH without dryRun works — so validate the rest only.
        print("NOTE: the API's dry run fails (HTTP 500) whenever `capping` is sent; "
              "validating the other fields only — the cap itself is not checked.",
              file=sys.stderr)
        rest = {k: v for k, v in body.items() if k != "capping"}
        if rest:
            fenix.call("PATCH", path, {"dryRun": "true"}, body=rest)
        if args.json:
            _output_json({"updated": False, "dryRun": True, "campaignId": args.campaign_id,
                          "groupId": args.group_id, "sent": rest,
                          "notChecked": {"capping": body["capping"]}})
        else:
            print(f"Dry run — group {args.group_id}: "
                  + ("the other fields are valid" if rest else "no request was sent")
                  + "; `capping` NOT checked; nothing was changed.")
        return
    else:
        fenix.call("PATCH", path, {"dryRun": "true"} if args.dry_run else None, body=body)
    _report_update(args, f"Group {args.group_id}", body,
                   campaignId=args.campaign_id, groupId=args.group_id)


def cmd_fenix_ad_update(args: argparse.Namespace) -> None:
    """Update ads of one group (any type, banners included): status, dates, name.

    Only fields the API changes IN PLACE are offered. Changing a creative field
    (text, image) makes the API delete the ad and create a successor with a new
    ID — for ETA text use `ad-replace`; that path is not wrapped here."""
    fields: dict = {}
    if args.status:
        fields["status"] = args.status
    _put_dates(fields, args)
    if args.name:
        fields["name"] = args.name
    if not fields:
        _fail_msg("No fields to update.")

    ad_ids = list(dict.fromkeys(args.ad_id))
    types = ({i: args.type for i in ad_ids} if args.type
             else _ad_types(args.campaign_id, args.group_id, ad_ids))
    if "name" in fields:
        unnamed = [i for i, t in types.items() if t not in _NAMED_AD_TYPES]
        if unnamed:
            _fail_msg(f"--name exists only for {', '.join(_NAMED_AD_TYPES)} ads; "
                      f"not for {', '.join(map(str, unnamed))}.", adIds=unnamed)

    base = f"/sklik/campaigns/{args.campaign_id}/groups/{args.group_id}/ads"
    params = {"dryRun": "true"} if args.dry_run else None
    replaced: dict = {}
    done: list[int] = []
    for ad_id in ad_ids:
        try:
            data = fenix.call("PATCH", f"{base}/{ad_id}/", params,
                              body={"type": types[ad_id], **fields})
        except SystemExit:
            # The error itself is already out; say which ads did change.
            if done and not args.dry_run:
                print(f"Already updated before the failure: "
                      f"{', '.join(map(str, done))}", file=sys.stderr)
            raise
        done.append(ad_id)
        # 204 = changed in place; 200 with an `id` = the API replaced the ad.
        new_id = data.get("id") if isinstance(data, dict) else None
        if new_id and new_id != ad_id:
            replaced[ad_id] = new_id

    if args.json:
        _output_json({"updated": [] if args.dry_run else ad_ids,
                      "dryRun": args.dry_run, "replaced": replaced,
                      "campaignId": args.campaign_id, "groupId": args.group_id,
                      "sent": fields})
        return
    changed = ", ".join(f"{k}={json.dumps(v, ensure_ascii=False)}" for k, v in fields.items())
    verb = "Dry run OK — valid, nothing changed for" if args.dry_run else "Updated"
    print(f"{verb} {len(ad_ids)} ad(s) in group {args.group_id}: {changed}")
    for old, new in replaced.items():
        print(f"  ad {old} was replaced by the API with a new ad {new}")


# ---------------------------------------------------------------------------
# Account-level sitelinks and callouts (spec 1.51-1.52; DRAK has campaign/group only)
# ---------------------------------------------------------------------------

_ACCOUNT_SITELINKS = "/sklik/account/sitelinks/"


def _account_sitelinks() -> list[dict]:
    return fenix.fetch_all_offset(_ACCOUNT_SITELINKS, {"a": ["id", "name", "url", "approvalStatus"]})


def cmd_fenix_sitelinks_account(args: argparse.Namespace) -> None:
    """Sitelinks and callouts assigned to the whole account."""
    rows = [{**r, "kind": "sitelink" if r.get("url") else "callout"} for r in _account_sitelinks()]
    if args.json:
        _output_json(rows)
        return
    if not rows:
        print("No account-level sitelinks or callouts.")
        return
    print(f"{'ID':<12} {'Kind':<9} {'Name':<30} {'Approval':<12} URL")
    print("-" * 90)
    for r in rows:
        print(f"{_s(r.get('id')):<12} {r['kind']:<9} {_s(r.get('name')):<30} "
              f"{_s(r.get('approvalStatus')):<12} {_s(r.get('url'))}")


def cmd_fenix_sitelinks_account_set(args: argparse.Namespace) -> None:
    """Edit the account-level set. The PUT replaces the WHOLE set and has no server
    dry run, so the current one is always read first and reported as BEFORE."""
    ids, add, remove = (_parse_ids(getattr(args, k), f"--{k}") for k in ("ids", "add", "remove"))
    if sum(map(bool, (ids, add or remove, args.clear))) != 1:
        _fail_msg("Use one of --ids (replace), --add / --remove (edit the current set) or --clear.")
    before = [r.get("id") for r in _account_sitelinks()]
    missing = [i for i in remove if i not in before]
    if missing:
        _fail_msg(f"Not in the account-level set: {missing}.", before=before)
    after = ids if ids or args.clear else [i for i in before if i not in remove]
    after = list(dict.fromkeys([*after, *add]))
    if set(after) == set(before):
        _fail_msg("The account-level set already matches — nothing to change.", before=before)
    if args.dry_run:
        if args.json:
            _output_json({"updated": False, "dryRun": "local", "before": before, "after": after})
        else:
            print(f"Preview (nothing sent): BEFORE {before} → AFTER {after}")
        return
    if not args.confirm:
        _fail_msg("Requires --confirm flag (replaces the account-level set).", before=before, after=after)
    fenix.call("PUT", _ACCOUNT_SITELINKS, body={"sitelinkIds": after})
    now = [r.get("id") for r in _account_sitelinks()]
    if args.json:
        _output_json({"updated": True, "before": before, "after": now})
    else:
        print(f"Account-level sitelinks: BEFORE {before} → AFTER {now}")
