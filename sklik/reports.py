"""Two-step report helper (createReport -> readReport)."""
from __future__ import annotations

import argparse
import sys
from datetime import datetime, timedelta

from sklik.api import _api_call, _fetch_all, _list_page_size

# ---------------------------------------------------------------------------
# Report helper (two-step: createReport → readReport)
# ---------------------------------------------------------------------------

BASE_STAT_COLUMNS = [
    "clicks", "impressions", "ctr", "avgCpc", "avgPos",
    "totalMoney", "conversions", "conversionValue",
    "transactions", "pno",
    "missImpressions", "underLowerThreshold", "exhaustedBudget",
    "ish", "ishContext", "ishSum",
]

# Columns the API accepts only for SOME report entities. Asking for one where
# it isn't allowed fails the whole readReport with 400, so they can't live in
# the shared base. Verified live 2026-08-11 by sending an invalid column and
# reading the whitelist the API returns in the error (see docs/api-notes.md).
_ENTITY_EXTRA_STAT_COLUMNS = {
    "campaigns": ["impressionMoney", "clickMoney", "avgCpt",
                  "exhaustedBudgetShare", "underForestThreshold", "stoppedBySchedule"],
    "groups": ["impressionMoney", "clickMoney", "avgCpt",
               "exhaustedBudgetShare", "underForestThreshold", "stoppedBySchedule",
               "winRate"],
    "keywords": ["impressionMoney", "clickMoney",
                 "exhaustedBudgetShare", "underForestThreshold", "stoppedBySchedule"],
    "ads": ["impressionMoney", "clickMoney", "avgCpt",
            "exhaustedBudgetShare", "underForestThreshold", "stoppedBySchedule"],
}

# Kept for backwards compatibility with anything importing the old name.
STAT_COLUMNS = list(BASE_STAT_COLUMNS)

# Granularity values the API's displayOptions.statGranularity accepts.
STAT_GRANULARITIES = ["total", "daily", "weekly", "monthly", "quarterly", "yearly"]

# Entities whose whitelist does NOT contain the whole shared base: their full
# stat-column list. `patterns` (placements) lacks `ishContext`/`ishSum` —
# whitelist read live 2026-11-19 from the 400 of a bogus column.
_ENTITY_STAT_COLUMNS = {
    "patterns": ["clicks", "impressions", "ctr", "avgCpc", "avgCpt", "avgPos",
                 "totalMoney", "impressionMoney", "clickMoney",
                 "conversions", "conversionValue", "transactions", "pno",
                 "missImpressions", "underLowerThreshold", "underForestThreshold",
                 "exhaustedBudget", "exhaustedBudgetShare", "stoppedBySchedule", "ish"],
    # read live 2026-12-21: no `quality`
    "retargeting": ["clicks", "impressions", "ctr", "avgCpc", "avgPos",
                    "totalMoney", "impressionMoney", "clickMoney",
                    "conversions", "conversionValue", "transactions", "pno",
                    "missImpressions", "underLowerThreshold", "underForestThreshold",
                    "exhaustedBudget", "exhaustedBudgetShare", "stoppedBySchedule", "ish"],
    # read live 2026-12-21: no conversionValue / avgCpc / quality
    "sitelinks": ["clicks", "impressions", "ctr", "avgPos",
                  "totalMoney", "impressionMoney", "clickMoney",
                  "conversions", "transactions", "pno",
                  "missImpressions", "underLowerThreshold",
                  "exhaustedBudget", "stoppedBySchedule", "ish"],
}


def stat_columns(entity: str) -> list[str]:
    """Stat columns valid for `entity`: the shared base plus its extras.

    `winRate` (share of auctions won) exists ONLY on groups — the campaign
    report has no equivalent, and campaign-level frequency capping isn't
    exposed by the API at all.
    """
    if entity in _ENTITY_STAT_COLUMNS:
        return list(_ENTITY_STAT_COLUMNS[entity])
    return BASE_STAT_COLUMNS + _ENTITY_EXTRA_STAT_COLUMNS.get(entity, [])


def _period_count(date_from: str, date_to: str, granularity: str) -> int:
    """Upper bound of the periods one entity spans in a split report.

    The data cap (`statsDataLimit`, 5000) counts entities × periods: a daily
    report of 5000 keywords over 29 days fails with "you are requiring 145000
    data" (seen live 2026-11-18). Overestimating is harmless (smaller pages),
    underestimating is a 406, so partial periods at both ends count as whole."""
    if granularity in (None, "", "total"):
        return 1
    d1 = datetime.strptime(date_from, "%Y-%m-%d").date()
    d2 = datetime.strptime(date_to, "%Y-%m-%d").date()
    days = max((d2 - d1).days + 1, 1)
    months = (d2.year - d1.year) * 12 + d2.month - d1.month + 1
    return {
        "daily": days,
        "weekly": days // 7 + 2,
        "monthly": months,
        "quarterly": months // 3 + 2,
        "yearly": d2.year - d1.year + 1,
    }.get(granularity, days)


def _read_report_rows(
    entity: str,
    report_id: object,
    total_count: int,
    read_opts: dict,
    limit: int | None,
    user_id: int | None,
    periods: int = 1,
) -> list[dict]:
    """Read a prepared report, walking offsets to the end of `total_count`.

    One readReport call returns at most the account's `statsDataLimit` (5000) —
    asking for more is a `406`, and asking for exactly the cap on a bigger
    report silently drops the rest.

    **`offset`/`limit`/`totalCount` count ENTITIES, not returned rows.** On the
    entity reports (campaigns/groups/keywords/ads) that's the same thing, but
    the `queries` report returns all search queries of the keywords in the
    window — asking for 5 keywords can hand back 6 rows, and 138 keywords
    yield 127 query rows (verified live 2026-08-20). So the offset advances by
    the page size, NEVER by len(rows) — that would re-read and duplicate.

    `limit` (when given) is the caller's own cap on ROWS, e.g. `--limit`.
    `periods` (from `_period_count`) shrinks the page for split reports, where
    the cap counts entities × periods.
    """
    page_size = max(_list_page_size(user_id) // max(periods, 1), 1)
    rows: list[dict] = []
    offset = 0
    while offset < total_count:
        page_limit = min(page_size, total_count - offset)
        opts = dict(read_opts)
        opts["offset"] = offset
        opts["limit"] = page_limit
        data = _api_call(f"{entity}.readReport", [report_id, opts], user_id)
        rows.extend(data.get("report", []) or [])
        offset += page_limit
        if limit is not None and len(rows) >= limit:
            break
    return rows[:limit] if limit is not None else rows


_TODAY_STATS_WARNING = (
    "Okno zahrnuje dnešek: je to neúplný den a jeho čísla ještě porostou."
)
_today_stats_warned = False


def _reaches_today(date_to: str) -> bool:
    """True when the report window ends today or later (local date)."""
    try:
        return datetime.strptime(date_to, "%Y-%m-%d").date() >= datetime.now().date()
    except (TypeError, ValueError):
        return False


def _warn_today_stats(date_to: str, *, suffix: str = "", emit: bool = True) -> str | None:
    """Warn once per process; always return the warning for an affected window."""
    global _today_stats_warned
    if not _reaches_today(date_to):
        return None
    warning = _TODAY_STATS_WARNING + suffix
    if emit and not _today_stats_warned:
        print(f"⚠️  {warning}", file=sys.stderr)
    _today_stats_warned = True
    return warning


def _stats_window(args: argparse.Namespace) -> tuple[str, str]:
    """--date-from / --date-to of every statistics command; default = the last 30
    complete days, i.e. ending yesterday (today is partial, see `_warn_today_stats`)."""
    date_from, date_to = getattr(args, "date_from", None), getattr(args, "date_to", None)
    if not date_to:
        yesterday = (datetime.now() - timedelta(days=1)).strftime("%Y-%m-%d")
        date_to = max(yesterday, date_from) if date_from else yesterday
    if not date_from:
        date_from = (datetime.strptime(date_to, "%Y-%m-%d") - timedelta(days=29)).strftime("%Y-%m-%d")
    return date_from, date_to


def _nested(r: dict, key: str) -> object:
    """`group.id` of a report row; the API nests the parent or sends a flat key."""
    head, _, tail = key.partition(".")
    if tail and isinstance(r.get(head), dict):
        return r[head].get(tail)
    return r.get(key)


def _fetch_report(
    entity: str,
    restriction: dict,
    date_from: str,
    date_to: str,
    display_columns: list[str] | None = None,
    granularity: str = "total",
    limit: int | None = None,
    user_id: int | None = None,
    *,
    warn_today: bool = True,
) -> list[dict]:
    """Create and read a report in one step (all rows unless `limit` says less).

    Configuration listings and callers rendering their own warning opt out
    with `warn_today=False`.
    """
    if warn_today:
        _warn_today_stats(date_to)
    # Dates go in restrictionFilter, granularity in displayOptions
    restriction_with_dates = dict(restriction)
    restriction_with_dates["dateFrom"] = date_from
    restriction_with_dates["dateTo"] = date_to

    display_opts: dict = {
        "statGranularity": granularity,
    }
    # A window that reaches today needs includeCurrentDayStats: without it the API
    # answers 400 ("current day statistics aren't wanted") — seen live 2026-12-18
    # for a today-only window and for a daily split ending today.
    if _reaches_today(date_to):
        display_opts["includeCurrentDayStats"] = True

    create_data = _api_call(f"{entity}.createReport", [restriction_with_dates, display_opts], user_id)
    report_id = create_data["reportId"]
    total_count = create_data.get("totalCount", 0)

    if total_count == 0:
        return []

    cols = display_columns or ["id", "name"] + STAT_COLUMNS
    return _read_report_rows(entity, report_id, total_count, {
        "allowEmptyStatistics": True,
        "displayColumns": cols,
    }, limit, user_id, periods=_period_count(date_from, date_to, granularity))


def _group_entity_ids(list_method: str, result_key: str, group_id: int,
                      user_id: int | None) -> list[int]:
    """IDs of the keywords/ads of ONE group, for an `ids` report restriction.

    The report API ignores `group.ids`, so a per-group report used to fetch the
    stats of the whole account and filter afterwards — on a 15 000-keyword
    account that is hundreds of thousands of data points. `ids` (own entity
    IDs) IS honoured, so the group's IDs are listed first (deleted ones too:
    they can still carry stats in the window)."""
    rows = _fetch_all(list_method, {}, ["id", "group.id"], result_key, user_id)
    return [r["id"] for r in rows
            if _nested(r, "group.id") == group_id]


def _fetch_listing_report(
    entity: str,
    restriction: dict,
    display_columns: list[str],
    limit: int | None = None,
    user_id: int | None = None,
) -> list[dict]:
    """createReport → readReport for pure LISTING entities.

    Some namespaces (e.g. patterns.negative) have no .list method and their
    report is a plain listing: the restrictionFilter must NOT contain
    dateFrom/dateTo and there is no displayOptions struct on create.
    """
    create_data = _api_call(f"{entity}.createReport", [dict(restriction)], user_id)
    report_id = create_data["reportId"]
    total_count = create_data.get("totalCount", 0)

    if total_count == 0:
        return []

    return _read_report_rows(entity, report_id, total_count,
                             {"displayColumns": display_columns}, limit, user_id)
