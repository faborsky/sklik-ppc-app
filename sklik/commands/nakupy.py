"""Seznam Nákupy commands (Fénix REST API): feed, offer diagnostics, campaign
bid multipliers, shopping statistics and per-item auction data.

These go through `sklik/fenix.py` — a different API and a different token from
every other command here. Each call needs a `premiseId` (shop): `--premise-id`
or `SKLIK_FENIX_PREMISE` in .env.

Money units are NOT uniform here, and the OpenAPI spec is not a reliable
guide — `/nakupy/campaigns/` proxies DRAK's own campaign storage, so that
endpoint keeps DRAK conventions while the rest of Fénix does not:

* **Statistics and shop-item CPCs are plain CZK floats** — never run those
  through `_format_money` / `_convert_stats_to_czk`, which would divide by 100.
* **`budget.dayBudget` is haléře**, like DRAK — as is its sibling
  `exhaustedDayBudget`. The spec calls it CZK; live data (the same campaign
  read through both APIs) says otherwise, so it gets divided by 100.
* **`maxCpcMultiplier` is a signed percentage modifier, not a multiplier** —
  0 (absent) means "no change", +20 means +20 %, -100 turns the placement off.
  Same convention as DRAK's `devicesPriceRatio` / `--device-bids`, so the two
  are copied across as-is. Despite the name and the spec's "multiplier in
  percent", live values are small signed deltas, and only placements with a
  modifier SET are returned at all — an untouched device is simply missing
  from the array, never present as 100.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
import urllib.parse
from datetime import datetime, timedelta

import sklik.fenix as fenix
from sklik.api import _fail_msg
from sklik.formatting import _output_json

_SPLIT_CHOICES = ("deviceType", "webType", "productType", "conversionId")

# Numeric columns of a statistics row; everything else in the row is a
# dimension the report was split by (webType, offerCategory, itemId, …).
# Kept as a set of METRICS so an undocumented new dimension shows up in the
# output instead of silently disappearing.
_STAT_METRICS = frozenset({
    "impressions", "clicks", "conversions", "conversionPrice", "conversionRatio",
    "conversionValue", "directConversions", "avgCpc", "ctr", "pno",
    "totalMoney", "itemsSold",
})

# Per-request caps from the OpenAPI spec: loading extra per-item data makes the
# call much slower, so the API lowers the page size for it.
_SHOP_ITEM_LIMITS = {"plain": 3000, "search_info": 300, "product_detail": 50}


def _czk(value: float | None) -> str:
    """Format a Fénix money value. Fénix sends CZK — do NOT use _format_money."""
    if value is None:
        return "—"
    return f"{value:,.2f} Kč".replace(",", " ")


def _ratio(numerator: float | None, denominator: float | None) -> str:
    """Percentage derived from two raw counters, '—' when undefined.

    Ratios are computed rather than read from the report's own `ctr` / `pno`
    columns: the API does not document whether those are fractions or percents,
    and a wrong guess understates or overstates them 100× (the exact bug that
    hit `ctr` and `conversionValue` in earlier versions). `--json` still passes
    the API's own columns through untouched.
    """
    if not denominator:
        return "—"
    return f"{(numerator or 0) / denominator * 100:.2f}%"


def _modifier(value: int | float | None) -> str:
    """Render a Fénix `maxCpcMultiplier` — a signed percentage modifier.

    Same convention as DRAK's `devicesPriceRatio`: 0 = no change, +20 = +20 %,
    -100 = placement off. Only placements with a modifier set are returned, so
    a missing row means "no change", not zero traffic.
    """
    if value is None:
        return "—"
    return f"{value:+g} %" if value else "0 % (beze změny)"


# ---------------------------------------------------------------------------
# Feed
# ---------------------------------------------------------------------------

# Query parameters whose value is an access secret. Many shops protect the feed
# with e.g. `?hash=…`; the URL must not reach terminals, logs, --json output or
# an agent's transcript with it. Matched as a whole name or a `_`/`-` suffix
# (`hash`, `feed_token`, `api-key`, `X-Amz-Signature`), case-insensitive.
_SECRET_PARAM = re.compile(
    r"(?:^|[_-])(hash|token|key|apikey|secret|auth|pass|passwd|password|pwd|"
    r"sig|signature|credential|access[_-]?token)$", re.I)


def _mask_feed_url(url: object) -> object:
    """Feed URL with secret query values and URL credentials replaced by `***`.
    Scheme, host, path and the parameter names stay, so diagnosis still works."""
    if not isinstance(url, str) or not url:
        return url
    try:
        parts = urllib.parse.urlsplit(url)
    except ValueError:
        return "(unparseable feed URL hidden)"
    netloc = parts.netloc
    if "@" in netloc:   # https://user:pass@host/…
        netloc = "***@" + netloc.rsplit("@", 1)[1]
    query = "&".join(
        (f"{k}=***" if _SECRET_PARAM.search(urllib.parse.unquote_plus(k)) and v else
         (f"{k}={v}" if sep else k))
        for k, sep, v in (pair.partition("=") for pair in parts.query.split("&") if pair))
    return urllib.parse.urlunsplit((parts.scheme, netloc, parts.path, query, parts.fragment))


def cmd_feed_status(args: argparse.Namespace) -> None:
    """Feed URL, last successful import and how often it may be downloaded."""
    premise = fenix.resolve_premise(args.premise_id)
    data = fenix.call("GET", "/nakupy/feeds/", {"premiseId": premise})
    feeds = [dict(f, feedUrl=_mask_feed_url(f["feedUrl"])) if isinstance(f, dict)
             and "feedUrl" in f else f for f in data.get("items") or []]

    if args.json:
        _output_json(feeds)
        return
    if not feeds:
        print("No feed configured for this shop.")
        return
    for f in feeds:
        # `id` (spec ≥ 1.27.0) is the feedId of `PATCH /nakupy/feeds/{feedId}`.
        if f.get("id") is not None:
            print(f"Feed ID:             {f['id']}")
        print(f"Feed URL:            {f.get('feedUrl', '—')}")
        print(f"Last import (OK):    {f.get('lastSuccessfulImport', '—')}")
        # null is a real value here, not "unknown": the spec defines it as
        # "downloaded as often as possible" (the other values are 1, 4, 16).
        per_day = f.get("maxFeedDownloadsPerDay", "—")
        print(f"Downloads per day:   "
              f"{per_day if per_day is not None else 'unlimited (as often as possible)'}")


def cmd_feed_diagnostics(args: argparse.Namespace) -> None:
    """Offer health: OK / error / not visible / improvable / without category."""
    premise = fenix.resolve_premise(args.premise_id)
    d = fenix.call("GET", "/nakupy/diagnostics/item", {"premiseId": premise})

    if args.json:
        _output_json(d)
        return
    print(f"Offers total:         {d.get('total', 0)}")
    for label, key in (("OK", "ok"), ("Error", "error"),
                       ("Not visible", "notVisible"),
                       ("Can be improved", "canBeImproved"),
                       ("Without category", "withoutCategory")):
        print(f"  {label + ':':<20}{d.get(key, 0)} ({d.get(key + 'Percentage', 0)} %)")
    print(f"  {'Assignable to cat.:':<20}{d.get('assignableToCategory', 0)}")
    print("\nOnly 'error' and 'not visible' stop an offer from serving; "
          "'can be improved' just means missing optional data (EAN, params, images).")


# ---------------------------------------------------------------------------
# Campaigns
# ---------------------------------------------------------------------------

def cmd_nakupy_campaigns(args: argparse.Namespace) -> None:
    """Shopping campaigns with the bid multipliers DRAK cannot show."""
    premise = fenix.resolve_premise(args.premise_id)
    data = fenix.call("GET", "/nakupy/campaigns/", {"premiseId": premise})
    camps = data.get("items") or []

    if args.json:
        _output_json(camps)
        return
    if not camps:
        print("No Nákupy campaigns for this shop.")
        return
    for c in camps:
        budget = (c.get("budget") or {}).get("dayBudget")
        # dayBudget is haléře here (so is `exhaustedDayBudget`) — this endpoint
        # proxies DRAK, unlike the CZK floats in stats and shop-items.
        print(f"Campaign {c.get('id')}  status={c.get('status')}  "
              f"dayBudget={_czk(budget / 100) if budget is not None else '—'}  "
              f"bidding={c.get('zboziBiddingType', '—')}")
        for label, rows, key in (("web ", c.get("websites"), "webType"),
                                 ("dev ", c.get("devices"), "deviceType"),
                                 ("type", c.get("products"), "productType")):
            for r in rows or []:
                print(f"  {label} {str(r.get(key)):10} "
                      f"{_modifier(r.get('maxCpcMultiplier'))}")
    print("\nModifiers are signed percentages (0 = no change), the same "
          "convention as campaign-update --device-bids; a placement with no "
          "modifier set is not listed at all. Only DEVICE modifiers are "
          "writable via API — web and auction-type ones are web-UI only.")


# ---------------------------------------------------------------------------
# Statistics
# ---------------------------------------------------------------------------

def _print_stat_row(head: str, r: dict) -> None:
    print(f"  {head}")
    print(f"      Impr: {r.get('impressions', 0)}  Clicks: {r.get('clicks', 0)}  "
          f"CTR: {_ratio(r.get('clicks'), r.get('impressions'))}  "
          f"Avg CPC: {_czk(r.get('avgCpc'))}  Cost: {_czk(r.get('totalMoney'))}")
    print(f"      Conv: {r.get('conversions', 0)}  Value: {_czk(r.get('conversionValue'))}  "
          f"PNO: {_ratio(r.get('totalMoney'), r.get('conversionValue'))}  "
          f"Sold: {r.get('itemsSold', 0)}")


def cmd_nakupy_stats(args: argparse.Namespace) -> None:
    """Shopping statistics, split by placement/device/auction type or category."""
    premise = fenix.resolve_premise(args.premise_id)
    date_from = args.date_from or (datetime.now() - timedelta(days=30)).strftime("%Y-%m-%d")
    date_to = args.date_to or datetime.now().strftime("%Y-%m-%d")

    body: dict = {
        "from": f"{date_from}T00:00:00Z",
        "to": f"{date_to}T23:59:59Z",
        "format": ["json"],
        "granularity": args.granularity,
    }
    if args.by_category:
        endpoint = "/nakupy/statistics/category"
        if args.split:
            _fail_msg("--split and --by-category are different reports — use one.")
    else:
        endpoint = "/nakupy/statistics/aggregated"
        if args.split:
            splits = [s.strip() for s in args.split.split(",") if s.strip()]
            bad = [s for s in splits if s not in _SPLIT_CHOICES]
            if bad:
                _fail_msg(f"invalid --split value(s): {', '.join(bad)}. "
                          f"Allowed: {', '.join(_SPLIT_CHOICES)}.")
            body["splitStats"] = splits

    created = fenix.call("POST", endpoint, {"premiseId": premise}, body=body)
    report_id = created.get("id")
    if report_id is None:
        _fail_msg("Fénix accepted the statistics request but returned no report id.",
                  detail=created)

    report = fenix.poll_report(report_id)
    rows = report.get("stats") or []
    sums = report.get("sums") or {}

    if args.json:
        _output_json({"from": date_from, "to": date_to,
                      "granularity": args.granularity,
                      "sums": sums, "stats": rows})
        return

    label = "by category" if args.by_category else (args.split or "no split")
    print(f"Nákupy stats ({date_from} — {date_to}, {label}):\n")
    if not rows and not sums:
        print("No data for this period.")
        return
    for r in rows:
        dims = [f"{k}={v}" for k, v in r.items()
                if k not in _STAT_METRICS and v is not None]
        _print_stat_row("  ".join(dims) if dims else "—", r)
    if sums:
        _print_stat_row("TOTAL", sums)


# ---------------------------------------------------------------------------
# Shop items
# ---------------------------------------------------------------------------

def _shop_item_limit(args: argparse.Namespace) -> int:
    """Page size allowed for the requested detail level (API-enforced caps)."""
    cap = _SHOP_ITEM_LIMITS["plain"]
    if args.search_info:
        cap = min(cap, _SHOP_ITEM_LIMITS["search_info"])
    if args.product_detail:
        cap = min(cap, _SHOP_ITEM_LIMITS["product_detail"])
    if args.limit is None:
        return cap
    if args.limit > cap:
        _fail_msg(f"--limit {args.limit} exceeds the API cap of {cap} for this "
                  "call (3000 plain, 300 with --search-info, 50 with "
                  "--product-detail).")
    return args.limit


def cmd_shop_items(args: argparse.Namespace) -> None:
    """Feed items: pairing, per-item CPC and (with --product-detail) the auction
    position plus the CPC needed to win it."""
    premise = fenix.resolve_premise(args.premise_id)
    limit = _shop_item_limit(args)

    params: dict = {"premiseId": premise}
    if args.unpaired:
        params["paired"] = "false"
    elif args.paired:
        params["paired"] = "true"
    if args.product_detail:
        params["loadProductDetail"] = "true"
    if args.search_info:
        params["loadSearchInfo"] = "true"
    if args.item_id:
        ids = [s.strip() for s in args.item_id.split(",") if s.strip()]
        cap = 50 if args.product_detail else 100
        if len(ids) > cap:
            _fail_msg(f"--item-id takes at most {cap} IDs per call"
                      f"{' with --product-detail' if args.product_detail else ''}; "
                      f"got {len(ids)}.")
        params["itemId"] = ids

    if args.all:
        items, total = fenix.fetch_all("/nakupy/shop-items/", params, limit)
    else:
        data = fenix.call("GET", "/nakupy/shop-items/", dict(params, limit=limit))
        items = data.get("items") or []
        total = (data.get("meta") or {}).get("totalCount")

    # The `paired` query filter is also applied client-side on the per-item
    # `product` field, which is what the pairing actually is. Belt and braces:
    # a filter silently ignored by the API would otherwise pass unnoticed.
    if args.unpaired:
        items = [it for it in items if not it.get("product")]
    elif args.paired:
        items = [it for it in items if it.get("product")]

    if args.json:
        _output_json({"totalCount": total, "complete": bool(args.all),
                      "items": items})
    else:
        print(f"Shop items: {len(items)} shown / {total if total is not None else '?'} total")
        for it in items:
            prod = it.get("product") or {}
            detail = prod.get("productDetailInfo") or {}
            line = (f"  {str(it.get('itemId')):24} "
                    f"{'paired' if prod else 'UNPAIRED':9} "
                    f"maxCpcSearch={_czk(it.get('maxCpcSearch'))} "
                    f"minCpc={_czk(it.get('minCpc'))}")
            if detail:
                line += (f"  pos={detail.get('fromCheapestPosition', '—')} "
                         f"top={detail.get('topPosition', '—')} "
                         f"cpcToWin={_czk(detail.get('maxCpc'))}")
            print(f"{line}  {(it.get('name') or '')[:40]}")

    # Never let a truncated list look complete — the v1.9.0 lesson, restated
    # for Fénix's cursor paging. stderr keeps --json output parseable.
    if not args.all and total is not None and total > len(items):
        print(f"NOTE: showing {len(items)} of {total} items — add --all to page "
              "through the whole feed.", file=sys.stderr)


# ---------------------------------------------------------------------------
# Per-item CPC (PATCH /nakupy/shop-items/)
# ---------------------------------------------------------------------------

_CPC_BATCH = 50   # spec: ItemChangesPayload.items maxItems


def _cpc_items(args: argparse.Namespace) -> list[dict]:
    """[{id, searchMaxCpc?, productMaxCpc?}] from --items-json or --item-id + the CPC flags."""
    if args.items_json:
        try:
            raw = json.loads(args.items_json)
        except json.JSONDecodeError as e:
            _fail_msg(f"Invalid --items-json: {e}")
        items = []
        for r in raw:
            if not isinstance(r, dict) or not r.get("id"):
                _fail_msg('--items-json wants [{"id": "ITEM_ID", "searchMaxCpc": 5, "productMaxCpc": 6}, …]')
            item = {"id": str(r["id"])}
            for k in ("searchMaxCpc", "productMaxCpc"):
                if r.get(k) is not None:
                    item[k] = round(float(r[k]), 2)
            items.append(item)
    else:
        if not args.item_id or (args.search_cpc is None and args.product_cpc is None):
            _fail_msg("Give --item-id with --search-cpc and/or --product-cpc, or --items-json.")
        items = []
        for i in [s.strip() for s in args.item_id.split(",") if s.strip()]:
            item = {"id": i}
            if args.search_cpc is not None:
                item["searchMaxCpc"] = round(args.search_cpc, 2)
            if args.product_cpc is not None:
                item["productMaxCpc"] = round(args.product_cpc, 2)
            items.append(item)
    bad = [i["id"] for i in items if len(i) == 1]
    if bad:
        _fail_msg(f"No CPC given for: {', '.join(bad)}.")
    for i in items:
        for k in ("searchMaxCpc", "productMaxCpc"):
            if k in i and i[k] <= 0:
                _fail_msg(f"{k} must be above 0 (item {i['id']}).")
    ids = [i["id"] for i in items]
    if len(set(ids)) != len(ids):
        _fail_msg("An item ID is listed twice.")
    return items


def _current_search_cpc(premise: int, ids: list[str]) -> dict[str, dict]:
    """Current maxCpcSearch / minCpc of the given items (itemId filter, ≤100 per call)."""
    out: dict[str, dict] = {}
    for k in range(0, len(ids), 100):
        data = fenix.call("GET", "/nakupy/shop-items/",
                          {"premiseId": premise, "itemId": ids[k:k + 100], "limit": 100})
        for it in data.get("items") or []:
            out[str(it.get("itemId"))] = {"maxCpcSearch": it.get("maxCpcSearch"),
                                          "minCpc": it.get("minCpc"), "name": it.get("name")}
    return out


def cmd_shop_items_cpc(args: argparse.Namespace) -> None:
    """Set the max CPC of individual shop items (search and/or product page) through
    the API instead of the feed — PATCH /nakupy/shop-items/ (≤50 items per call).

    The endpoint has NO dryRun, so --dry-run is a local preview only, and a real
    write needs --confirm. The current search CPC is read first and shown as
    BEFORE (the API does not return the product-page CPC). Whether the next feed
    import overwrites these values with MAX_CPC / MAX_CPC_SEARCH from the feed is
    not documented — check after the next import."""
    premise = fenix.resolve_premise(args.premise_id)
    items = _cpc_items(args)
    ids = [i["id"] for i in items]
    current = _current_search_cpc(premise, ids)
    unknown = [i for i in ids if i not in current]
    if unknown:
        _fail_msg(f"Not in the shop's items: {', '.join(unknown)} — nothing was sent.",
                  notFound=unknown)
    below = [i["id"] for i in items if i.get("searchMaxCpc") is not None
             and current[i["id"]].get("minCpc") and i["searchMaxCpc"] < current[i["id"]]["minCpc"]]
    preview = [{"id": i["id"], "name": current[i["id"]].get("name"),
                "searchMaxCpcBefore": current[i["id"]].get("maxCpcSearch"),
                "minCpc": current[i["id"]].get("minCpc"), **{k: v for k, v in i.items() if k != "id"}}
               for i in items]

    if args.dry_run or not args.confirm:
        if args.json:
            _output_json({"dryRun": "local", "sent": False, "premiseId": premise,
                          "items": preview, "belowMinCpc": below})
        else:
            print(f"PREVIEW (nothing sent{'' if args.dry_run else ' — add --confirm to write'}), "
                  f"shop {premise}, {len(items)} item(s):")
            for r in preview:
                new = ", ".join(f"{k}={_czk(r[k])}" for k in ("searchMaxCpc", "productMaxCpc") if k in r)
                print(f"  {r['id']:24} search CPC {_czk(r['searchMaxCpcBefore'])} → {new}"
                      f"  (min {_czk(r['minCpc'])})  {(r.get('name') or '')[:40]}")
        if below:
            print(f"NOTE: below the item's minimum CPC: {', '.join(below)}", file=sys.stderr)
        if not args.dry_run and not args.confirm:
            sys.exit(1)
        return

    failed: list = []
    for k in range(0, len(items), _CPC_BATCH):
        data = fenix.call("PATCH", "/nakupy/shop-items/", {"premiseId": premise},
                          body={"items": items[k:k + _CPC_BATCH]})
        # 206 = partial: the body lists the items that were NOT updated.
        if isinstance(data, dict):
            failed.extend(data.get("items") or data.get("errors") or [])
    after = _current_search_cpc(premise, ids)
    result = [{**r, "searchMaxCpcAfter": after.get(r["id"], {}).get("maxCpcSearch")} for r in preview]
    if args.json:
        _output_json({"sent": True, "premiseId": premise, "items": result, "failed": failed})
        return
    print(f"Sent {len(items)} item(s) to shop {premise}"
          + (f"; NOT updated: {json.dumps(failed, ensure_ascii=False)}" if failed else "") + ".")
    for r in result:
        print(f"  {r['id']:24} search CPC {_czk(r['searchMaxCpcBefore'])} → now {_czk(r['searchMaxCpcAfter'])}")
    print("NOTE: the change may take a while to show, and the next feed import may overwrite "
          "it with MAX_CPC / MAX_CPC_SEARCH from the feed (not documented) — check later.",
          file=sys.stderr)
