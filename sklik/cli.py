"""CLI: argument parsing and command dispatch."""
from __future__ import annotations

import argparse
import os
import sys

import sklik.api as api
import sklik.fenix as fenix
from sklik import __version__
from sklik.args import _add_bid_args
from sklik.commands.account import (
    cmd_account,
    cmd_account_stats,
    cmd_api_limits,
    cmd_autotagging,
    cmd_autotagging_update,
    cmd_credit,
    cmd_pulse,
    cmd_regions,
)
from sklik.commands.ads import (
    cmd_ad_create,
    cmd_ad_remove,
    cmd_ad_replace,
    cmd_ad_restore,
    cmd_ad_stats,
    cmd_ad_update,
    cmd_ads,
    cmd_combined_create,
)
from sklik.commands.banners import (
    cmd_banner_create,
    cmd_banner_download,
    cmd_banner_formats,
    cmd_banner_remove,
    cmd_banner_restore,
    cmd_banner_update,
    cmd_banners,
)
from sklik.commands.budgets import (
    cmd_budget_check,
    cmd_budget_create,
    cmd_budget_remove,
    cmd_budget_update,
    cmd_budgets,
)
from sklik.commands.campaigns import (
    cmd_campaign_create,
    cmd_campaign_remove,
    cmd_campaign_restore,
    cmd_campaign_stats,
    cmd_campaign_targeting,
    cmd_campaign_update,
    cmd_campaigns,
    cmd_change_check,
)
from sklik.commands.conversions import (
    cmd_conversion_create,
    cmd_conversion_remove,
    cmd_conversion_types,
    cmd_conversion_update,
    cmd_conversions,
)
from sklik.commands.display_targeting import (
    cmd_targeting,
    cmd_targeting_add,
    cmd_targeting_categories,
    cmd_targeting_exclude,
    cmd_targeting_remove,
    cmd_targeting_restore,
    cmd_targeting_update,
)
from sklik.commands.fenix_sklik import (
    cmd_fenix_accounts,
    cmd_fenix_ad_create,
    cmd_fenix_ad_update,
    cmd_fenix_ads,
    cmd_fenix_campaign_create,
    cmd_fenix_campaign_update,
    cmd_fenix_campaigns,
    cmd_fenix_credit,
    cmd_fenix_group_create,
    cmd_fenix_group_update,
    cmd_fenix_groups,
    cmd_fenix_me,
    cmd_fenix_negative_add,
    cmd_fenix_negative_remove,
    cmd_fenix_negatives,
    cmd_fenix_sitelinks_account,
    cmd_fenix_sitelinks_account_set,
)
from sklik.commands.groups import (
    cmd_group_create,
    cmd_group_remove,
    cmd_group_restore,
    cmd_group_stats,
    cmd_group_update,
    cmd_groups,
)
from sklik.commands.keywords import (
    cmd_keyword_create,
    cmd_keyword_create_batch,
    cmd_keyword_remove,
    cmd_keyword_restore,
    cmd_keyword_set,
    cmd_keyword_stats,
    cmd_keyword_update,
    cmd_keywords,
    cmd_negative_add,
    cmd_negative_add_batch,
    cmd_negative_remove,
    cmd_negatives,
)
from sklik.commands.lookalikes import (
    cmd_lookalike_create,
    cmd_lookalike_remove,
    cmd_lookalike_restore,
    cmd_lookalike_update,
    cmd_lookalikes,
)
from sklik.commands.nakupy import (
    cmd_feed_diagnostics,
    cmd_feed_status,
    cmd_nakupy_campaigns,
    cmd_nakupy_item_stats,
    cmd_nakupy_stats,
    cmd_shop_items,
)
from sklik.commands.placements import (
    cmd_placement_create,
    cmd_placement_exclude,
    cmd_placement_exclude_remove,
    cmd_placement_exclude_restore,
    cmd_placement_remove,
    cmd_placement_stats,
    cmd_placement_update,
    cmd_placements,
    cmd_placements_excluded,
)
from sklik.commands.research import cmd_search_queries, cmd_suggest, cmd_suggest_stats
from sklik.commands.retargeting import (
    cmd_retargeting,
    cmd_retargeting_attach,
    cmd_retargeting_attached,
    cmd_retargeting_attached_update,
    cmd_retargeting_combination_attach,
    cmd_retargeting_combination_create,
    cmd_retargeting_combination_detach,
    cmd_retargeting_combination_remove,
    cmd_retargeting_combination_update,
    cmd_retargeting_combinations,
    cmd_retargeting_combinations_attached,
    cmd_retargeting_create,
    cmd_retargeting_detach,
    cmd_retargeting_email_add,
    cmd_retargeting_email_clear,
    cmd_retargeting_email_create,
    cmd_retargeting_email_remove_emails,
    cmd_retargeting_email_terms,
    cmd_retargeting_email_update,
    cmd_retargeting_emails,
    cmd_retargeting_exclude,
    cmd_retargeting_exclude_remove,
    cmd_retargeting_excluded,
    cmd_retargeting_remove,
    cmd_retargeting_stats,
    cmd_retargeting_update,
)
from sklik.commands.sem import (
    SEM_EVENTS,
    cmd_sem_conversion_create,
    cmd_sem_conversion_remove,
    cmd_sem_conversion_update,
    cmd_sem_conversions,
    cmd_sem_status,
)
from sklik.commands.sitelinks import (
    cmd_callout_assign,
    cmd_callout_create,
    cmd_callout_remove,
    cmd_callouts,
    cmd_callouts_assigned,
    cmd_sitelink_assign,
    cmd_sitelink_create,
    cmd_sitelink_remove,
    cmd_sitelink_stats,
    cmd_sitelink_update,
    cmd_sitelinks,
    cmd_sitelinks_assigned,
)
from sklik.reports import STAT_GRANULARITIES

# ---------------------------------------------------------------------------
# Visual signature — humans only. Printed ONLY when stdout is a TTY and the
# run isn't --json, so pipes, scripts and agent tool-calls always get clean,
# token-free output.
# ---------------------------------------------------------------------------

_ART = [
    "███████╗ ██╗  ██╗ ██╗      ██╗ ██╗  ██╗",
    "██╔════╝ ██║ ██╔╝ ██║      ██║ ██║ ██╔╝",
    "███████╗ █████╔╝  ██║      ██║ █████╔╝ ",
    "╚════██║ ██╔═██╗  ██║      ██║ ██╔═██╗ ",
    "███████║ ██║  ██╗ ███████╗ ██║ ██║  ██╗",
    "╚══════╝ ╚═╝  ╚═╝ ╚══════╝ ╚═╝ ╚═╝  ╚═╝",
]


def _colors() -> tuple[str, str, str, str]:
    """(red, bold, dim, reset) — empty strings when colors are off."""
    if not sys.stdout.isatty() or "NO_COLOR" in os.environ:
        return "", "", "", ""
    return "\033[38;5;196m", "\033[1m", "\033[2m", "\033[0m"   # Seznam red


def _print_banner() -> None:
    if not sys.stdout.isatty() or "--json" in sys.argv:
        return
    red, bold, dim, reset = _colors()
    info = [
        "",
        f"{bold}Sklik DRAK CLI{reset} v{__version__}",
        f"{dim}PPC kampaně na Skliku — search & display{reset}",
        f"{dim}./run.sh <příkaz> --help · dokumentace: README.md{reset}",
        f"{dim}by Jindřich Fáborský · AIFirst.cz{reset}",
        "",
    ]
    for art_line, info_line in zip(_ART, info):
        print(f"{red}{art_line}{reset}   {info_line}")
    print()


# Grouped --help: the flat argparse listing of ~90 commands is unreadable.
# Groups are matched by name prefix, first match wins (order matters:
# "retargeting" before "targeting"). Anything unmatched lands in "Ostatní"
# so no command can silently disappear from the help.
_GROUPS: list[tuple[str, tuple[str, ...]]] = [
    ("Účet & přehled", ("account", "api-limits", "pulse", "credit", "regions", "autotagging")),
    ("Kampaně", ("campaign", "change-check")),
    ("Sestavy", ("group",)),
    ("Klíčová slova & negativa", ("keyword", "negative")),
    ("Inzeráty (search)", ("ad", "combined-create")),
    ("Výzkum", ("suggest", "search-queries")),
    ("Sitelinky", ("sitelink",)),
    ("Popisky", ("callout",)),
    ("Konverze", ("conversion",)),
    ("Retargeting", ("retargeting", "lookalike")),
    ("Bannery (display)", ("banner",)),
    ("Umístění (display)", ("placement",)),
    ("Cílení obsahovky", ("targeting",)),
    ("Rozpočty", ("budget",)),
    ("Nákupy / feed (API Fénix)", ("feed-", "nakupy-", "shop-items")),
    ("Kampaně přes API Fénix", ("fenix-",)),
    ("SEM — měření událostí (API Fénix)", ("sem-",)),
]

# Commands served by the Fénix REST API. They authenticate with
# SKLIK_FENIX_REFRESH_TOKEN (the Nákupy ones + a premiseId), not the DRAK API
# token, so their config is checked against a different variable.
_FENIX_COMMANDS = frozenset({
    "feed-status", "feed-diagnostics", "nakupy-campaigns",
    "nakupy-stats", "shop-items", "nakupy-item-stats",
    "fenix-me", "fenix-credit", "fenix-accounts",
    "fenix-campaigns", "fenix-groups", "fenix-ads", "fenix-negatives",
    "fenix-sitelinks-account", "fenix-sitelinks-account-set",
    "fenix-campaign-create", "fenix-group-create", "fenix-ad-create",
    "fenix-negative-add", "fenix-negative-remove",
    "fenix-campaign-update", "fenix-ad-update", "fenix-group-update",
    "sem-status", "sem-conversions", "sem-conversion-create",
    "sem-conversion-update", "sem-conversion-remove",
})


def _build_epilog(subparsers) -> str:
    """Grouped command overview, generated from the registered subparsers —
    can never drift from the real command set."""
    red, bold, _dim, reset = _colors()
    helps = {a.dest: (a.help or "") for a in subparsers._choices_actions}
    buckets: dict[str, list[str]] = {title: [] for title, _ in _GROUPS}
    other: list[str] = []
    for name in subparsers.choices:
        for title, prefixes in _GROUPS:
            if any(name == p or name.startswith(p) for p in prefixes):
                buckets[title].append(name)
                break
        else:
            other.append(name)

    lines = [f"{bold}Příkazy ({len(subparsers.choices)}):{reset}"]
    for title, _prefixes in _GROUPS:
        if not buckets[title]:
            continue
        lines.append("")
        lines.append(f"{red}{bold}{title}{reset}")
        for name in buckets[title]:
            help_text = helps.get(name, "")
            if len(help_text) > 72:
                help_text = help_text[:71] + "…"
            lines.append(f"  {name:<28} {help_text}")
    if other:
        lines.append("")
        lines.append(f"{red}{bold}Ostatní{reset}")
        lines.extend(f"  {n:<28} {helps.get(n, '')}" for n in other)
    lines += ["", "Detail příkazu: ./run.sh <příkaz> --help"]
    return "\n".join(lines)


class _GroupedHelpFormatter(argparse.RawDescriptionHelpFormatter):
    """Skip argparse's flat subcommand listing — the grouped epilog covers it."""

    def _format_action(self, action):
        if isinstance(action, argparse._SubParsersAction):
            return ""
        return super()._format_action(action)


# ---------------------------------------------------------------------------
# CLI setup
# ---------------------------------------------------------------------------

def _add_fenix_stats_args(p: argparse.ArgumentParser) -> None:
    """Statistics columns and the server-side filter of the fenix-* listings."""
    p.add_argument("--date-from", help="Add statistics from YYYY-MM-DD (default 30 days ending yesterday)")
    p.add_argument("--date-to", help="Add statistics up to YYYY-MM-DD (default yesterday)")
    p.add_argument("--where", action="append", metavar="COLUMN:OP:VALUE",
                   help="Only rows matching the statistics, repeatable (AND): pno:gt:0.25, "
                        "totalMoney:gt:1000 (money in CZK, pno/ctr as fractions; gt/ge/lt/le)")


def main() -> None:
    _print_banner()
    parser = argparse.ArgumentParser(
        description="Sklik DRAK CLI — manage PPC search campaigns.",
        formatter_class=_GroupedHelpFormatter,
    )
    parser.add_argument("--version", action="version",
                        version=f"%(prog)s {__version__}")
    parser.add_argument(
        "--account",
        default=api.DEFAULT_ACCOUNT,
        metavar="NAME",
        help="Sklik login to use: 'default' uses SKLIK_API_TOKEN, '<name>' uses "
             f"SKLIK_API_TOKEN_<NAME>. Default: {api.DEFAULT_ACCOUNT}",
    )
    parser.add_argument("--user-id", type=int, default=None, help="Managed account user ID")
    # --json works before the subcommand too ("sklik_cli.py --json campaigns"); the
    # subcommands' own --json uses SUPPRESS so an absent flag keeps the global value.
    parser.add_argument("--json", action="store_true", default=False, help="Output as JSON")
    subparsers = parser.add_subparsers(dest="command", required=True, metavar="<příkaz>")

    json_kwargs: dict = {"action": "store_true", "default": argparse.SUPPRESS,
                         "help": "Output as JSON"}

    # --- account ---
    p = subparsers.add_parser("account", help="Account info")
    p.add_argument("--json", **json_kwargs)

    # --- api-limits ---
    p = subparsers.add_parser(
        "api-limits",
        help="Show account API limits (rate/batch/value ranges) + local request-budget usage",
    )
    p.add_argument("--json", **json_kwargs)

    # --- pulse (account-wide compact digest) ---
    p = subparsers.add_parser(
        "pulse",
        help="Account-wide PPC pulse: one compact digest (totals + per-campaign + deltas)",
    )
    p.add_argument("--days", type=int, default=7,
                   help="Window length in days (default 7), ending yesterday")
    p.add_argument("--include-today", action="store_true",
                   help="End the --days window today (partial day) instead of yesterday")
    p.add_argument("--date-from", help="Start date YYYY-MM-DD (use with --date-to; overrides --days)")
    p.add_argument("--date-to", help="End date YYYY-MM-DD (use with --date-from; overrides --days)")
    p.add_argument("--no-compare", action="store_true",
                   help="Skip vs-previous-period deltas (one fewer API call)")
    p.add_argument("--json", **json_kwargs)

    # --- campaigns ---
    p = subparsers.add_parser("campaigns", help="List campaigns")
    p.add_argument("--status", choices=["active", "suspend"], help="Filter by status")
    p.add_argument("--json", **json_kwargs)

    # --- campaign-create ---
    p = subparsers.add_parser("campaign-create", help="Create campaign")
    p.add_argument("--name", required=True, help="Campaign name")
    p.add_argument("--day-budget", type=float, required=True, help="Day budget in CZK")
    p.add_argument("--type", default="fulltext", choices=["fulltext", "context", "product"], help="Campaign type")
    p.add_argument("--status", choices=["active", "suspend"], help="Initial status")
    p.add_argument("--regions", help="Comma-separated region IDs for geo targeting (see the `regions` command)")
    p.add_argument("--device-bids", dest="device_bids",
                   help="Device bid modifiers 'desktop:mobile:tablet:other' in whole %% (e.g. 0:-30:-30:-100)")
    p.add_argument("--ad-selection", dest="ad_selection",
                   choices=["weighted", "random", "cpa", "cos"],
                   help="Ad rotation: weighted=prefer higher CTR (default), "
                        "random=even split (clean creative A/B test), "
                        "cpa=prefer lower CPA, cos=prefer lower CTR")
    p.add_argument("--start-date", help="Campaign start, YYYY-MM-DD")
    p.add_argument("--end-date", help="Campaign end, YYYY-MM-DD")
    p.add_argument("--dry-run", action="store_true",
                   help="Validate only via campaigns.check; nothing is written")
    p.add_argument("--json", **json_kwargs)

    # --- campaign-update ---
    p = subparsers.add_parser("campaign-update", help="Update campaign")
    p.add_argument("--campaign-id", type=int, required=True, help="Campaign ID")
    p.add_argument("--name", help="New name")
    p.add_argument("--day-budget", type=float, help="New day budget in CZK")
    p.add_argument("--status", choices=["active", "suspend"], help="New status")
    p.add_argument("--regions", help="Comma-separated region IDs (geo targeting cannot be cleared via the API)")
    p.add_argument("--device-bids", dest="device_bids",
                   help="Device bid modifiers 'desktop:mobile:tablet:other' in whole %% (e.g. 0:-30:-30:-100)")
    p.add_argument("--schedule-json", dest="schedule_json",
                   help="Schedule as JSON: 7 day-arrays of 24 hourly values 0-100, week starts Monday "
                        "(e.g. '[[100,...×24], ...×7]'); 'null' clears the schedule")
    p.add_argument("--ad-selection", dest="ad_selection",
                   choices=["weighted", "random", "cpa", "cos"],
                   help="Ad rotation: weighted=prefer higher CTR (default), "
                        "random=even split (clean creative A/B test), "
                        "cpa=prefer lower CPA, cos=prefer lower CTR")
    p.add_argument("--start-date", help="Campaign start, YYYY-MM-DD; 'none' clears it")
    p.add_argument("--end-date", help="Campaign end, YYYY-MM-DD; 'none' clears it")
    p.add_argument("--dry-run", action="store_true",
                   help="Validate only via campaigns.check; nothing is written")
    p.add_argument("--json", **json_kwargs)

    # --- campaign-targeting ---
    p = subparsers.add_parser("campaign-targeting", help="Show geo/device/schedule targeting")
    p.add_argument("--campaign-id", type=int, required=True, help="Campaign ID")
    p.add_argument("--json", **json_kwargs)

    # --- campaign-remove ---
    p = subparsers.add_parser("campaign-remove", help="Remove campaign")
    p.add_argument("--campaign-id", type=int, required=True, help="Campaign ID")
    p.add_argument("--confirm", action="store_true", help="Required for deletion")
    p.add_argument("--json", **json_kwargs)

    # --- campaign-stats ---
    p = subparsers.add_parser("campaign-stats", help="Campaign statistics")
    p.add_argument("--campaign-id", type=int, help="Campaign ID (all if omitted)")
    p.add_argument("--date-from", help="Start date YYYY-MM-DD")
    p.add_argument("--date-to", help="End date YYYY-MM-DD")
    p.add_argument("--granularity", choices=STAT_GRANULARITIES, default="total",
                   help="Split stats by period (default: total)")
    p.add_argument("--json", **json_kwargs)

    # --- change-check ---
    p = subparsers.add_parser(
        "change-check",
        help="Campaigns before vs after a change (bid/budget boost) + PNO safeguard streak")
    p.add_argument("--change-date", required=True,
                   help="First day the change was in effect (YYYY-MM-DD)")
    p.add_argument("--before-days", type=int, default=7,
                   help="Days before the change to compare against (default 7)")
    p.add_argument("--date-to", help="Last day of the after window (default yesterday)")
    p.add_argument("--campaign-id", type=int, action="append",
                   help="Limit to a campaign (repeatable; all if omitted)")
    p.add_argument("--pno-limit", type=float, default=25,
                   help="Safeguard PNO limit in percent (default 25)")
    p.add_argument("--streak-days", type=int, default=3,
                   help="Days in a row above the limit that trigger the safeguard (default 3)")
    p.add_argument("--json", **json_kwargs)

    # --- campaign-restore ---
    p = subparsers.add_parser("campaign-restore", help="Restore (undelete) a removed campaign")
    p.add_argument("--campaign-id", type=int, required=True, help="Campaign ID")
    p.add_argument("--json", **json_kwargs)

    # --- groups ---
    p = subparsers.add_parser("groups", help="List ad groups")
    p.add_argument("--campaign-id", type=int, help="Filter by campaign ID")
    p.add_argument("--json", **json_kwargs)

    # --- group-create ---
    p = subparsers.add_parser("group-create", help="Create ad group")
    p.add_argument("--campaign-id", type=int, required=True, help="Campaign ID")
    p.add_argument("--name", required=True, help="Group name")
    p.add_argument("--cpc", type=float, required=True, help="Default max CPC in CZK")
    p.add_argument("--max-daily-impression", type=int, dest="max_daily_impression",
                   help="Frequency cap: max impressions per user per day")
    p.add_argument("--json", **json_kwargs)

    # --- group-update ---
    p = subparsers.add_parser("group-update", help="Update ad group")
    p.add_argument("--group-id", type=int, required=True, help="Group ID")
    p.add_argument("--name", help="New name")
    p.add_argument("--cpc", type=float, help="New max CPC in CZK")
    p.add_argument("--status", choices=["active", "suspend"], help="New status")
    p.add_argument("--max-daily-impression", type=int, dest="max_daily_impression",
                   help="Frequency cap: max impressions per user per day")
    p.add_argument("--json", **json_kwargs)

    # --- group-remove ---
    p = subparsers.add_parser("group-remove", help="Remove ad group")
    p.add_argument("--group-id", type=int, required=True, help="Group ID")
    p.add_argument("--confirm", action="store_true", help="Required for deletion")
    p.add_argument("--json", **json_kwargs)

    # --- group-stats ---
    p = subparsers.add_parser("group-stats", help="Group statistics")
    p.add_argument("--group-id", type=int, help="Group ID")
    p.add_argument("--campaign-id", type=int, help="Campaign ID")
    p.add_argument("--date-from", help="Start date YYYY-MM-DD")
    p.add_argument("--date-to", help="End date YYYY-MM-DD")
    p.add_argument("--granularity", choices=STAT_GRANULARITIES, default="total",
                   help="Split stats by period (default: total)")
    p.add_argument("--json", **json_kwargs)

    # --- group-restore ---
    p = subparsers.add_parser("group-restore", help="Restore (undelete) a removed ad group")
    p.add_argument("--group-id", type=int, required=True, help="Group ID")
    p.add_argument("--json", **json_kwargs)

    # --- keywords ---
    p = subparsers.add_parser("keywords", help="List keywords")
    p.add_argument("--group-id", type=int, help="Filter by group ID")
    p.add_argument("--campaign-id", type=int, help="Filter by campaign ID")
    p.add_argument("--json", **json_kwargs)

    # --- keyword-create ---
    p = subparsers.add_parser("keyword-create", help="Create keyword")
    p.add_argument("--group-id", type=int, required=True, help="Group ID")
    p.add_argument("--name", required=True, help="Keyword text")
    p.add_argument("--match-type", default="broad", choices=["broad", "phrase", "exact"], help="Match type")
    p.add_argument("--cpc", type=float, help="Max CPC in CZK (default: group CPC)")
    p.add_argument("--url", help="Landing page URL")
    p.add_argument("--json", **json_kwargs)

    # --- keyword-create-batch ---
    p = subparsers.add_parser("keyword-create-batch", help="Batch create keywords")
    p.add_argument("--group-id", type=int, required=True, help="Group ID")
    p.add_argument("--keywords-json", required=True, help='JSON array: [{"name":"kw","matchType":"broad","cpc":5.0}]')
    p.add_argument("--json", **json_kwargs)

    # --- keyword-update ---
    p = subparsers.add_parser("keyword-update", help="Update keyword")
    p.add_argument("--keyword-id", type=int, required=True, help="Keyword ID")
    p.add_argument("--cpc", type=float, help="New CPC in CZK")
    p.add_argument("--status", choices=["active", "suspend"], help="New status")
    p.add_argument("--url", help="New URL")
    p.add_argument("--json", **json_kwargs)

    # --- keyword-remove ---
    p = subparsers.add_parser("keyword-remove", help="Remove keyword")
    p.add_argument("--keyword-id", type=int, required=True, help="Keyword ID")
    p.add_argument("--confirm", action="store_true", help="Required for deletion")
    p.add_argument("--json", **json_kwargs)

    # --- keyword-stats ---
    p = subparsers.add_parser("keyword-stats", help="Keyword statistics")
    p.add_argument("--group-id", type=int, help="Group ID")
    p.add_argument("--campaign-id", type=int, help="Campaign ID")
    p.add_argument("--date-from", help="Start date YYYY-MM-DD")
    p.add_argument("--date-to", help="End date YYYY-MM-DD")
    p.add_argument("--granularity", choices=STAT_GRANULARITIES, default="total",
                   help="Split stats by period (default: total)")
    p.add_argument("--json", **json_kwargs)

    # --- keyword-restore ---
    p = subparsers.add_parser("keyword-restore", help="Restore (undelete) a removed keyword")
    p.add_argument("--keyword-id", type=int, required=True, help="Keyword ID")
    p.add_argument("--json", **json_kwargs)

    # --- keyword-set ---
    p = subparsers.add_parser(
        "keyword-set",
        help="Declaratively set a group's keywords (upsert; --remove-others = full sync)")
    p.add_argument("--group-id", type=int, required=True, help="Group ID")
    p.add_argument("--keywords-json", required=True,
                   help='JSON array: [{"name":"kw","matchType":"broad","cpc":5.0,"url":"…"}] or ["kw1","kw2"]')
    p.add_argument("--remove-others", action="store_true",
                   help="Also DELETE every keyword not present in the payload (needs --confirm)")
    p.add_argument("--confirm", action="store_true",
                   help="Required with --remove-others (the sync deletes keywords)")
    p.add_argument("--json", **json_kwargs)

    # --- ads ---
    p = subparsers.add_parser("ads", help="List ads")
    p.add_argument("--group-id", type=int, help="Filter by group ID")
    p.add_argument("--campaign-id", type=int, help="Filter by campaign ID")
    p.add_argument("--json", **json_kwargs)

    # --- ad-create ---
    p = subparsers.add_parser("ad-create", help="Create ETA ad")
    p.add_argument("--group-id", type=int, required=True, help="Group ID")
    p.add_argument("--headline1", required=True, help="Headline 1 (max 30 chars)")
    p.add_argument("--headline2", required=True, help="Headline 2 (max 30 chars)")
    p.add_argument("--headline3", help="Headline 3 (max 30 chars)")
    # --description is an alias for --description1 (the list output field is
    # `description`, so both spellings are accepted to avoid confusion).
    p.add_argument("--description1", "--description", dest="description1", required=True,
                   help="Description 1 / description (max 90 chars)")
    p.add_argument("--description2", help="Description 2 (max 90 chars)")
    p.add_argument("--final-url", required=True, help="Final URL")
    p.add_argument("--path1", help="Display path 1 (max 15 chars)")
    p.add_argument("--path2", help="Display path 2 (max 15 chars)")
    p.add_argument("--json", **json_kwargs)

    # --- combined-create ---
    p = subparsers.add_parser(
        "combined-create",
        help="Create combined (native) ad for the display network")
    p.add_argument("--group-id", type=int, required=True, help="Group ID")
    p.add_argument("--short-line", required=True, help="Short headline (max 25 chars)")
    p.add_argument("--long-line", required=True, help="Long headline (max 90 chars)")
    p.add_argument("--description", required=True, help="Description (max 90 chars)")
    p.add_argument("--company-name", dest="company_name", required=True,
                   help="Company or brand name (max 25 chars)")
    p.add_argument("--final-url", required=True, help="Final URL")
    p.add_argument("--image-landscape", required=True,
                   help="Landscape image 1.91:1, min 600x314 px (local path or URL)")
    p.add_argument("--image-square", required=True,
                   help="Square image 1:1, min 300x300 px (local path or URL)")
    p.add_argument("--image-logo", help="Square logo 1:1, min 128x128 px (optional)")
    p.add_argument("--image-landscape-logo",
                   help="Landscape logo 4:1, min 512x128 px (optional)")
    p.add_argument("--color-main", help="Main color in HEX (with or without #)")
    p.add_argument("--color-accent", help="Accent color in HEX (with or without #)")
    p.add_argument("--mobile-final-url", help="Mobile final URL")
    p.add_argument("--tracking-template", help="Tracking template")
    p.add_argument("--status", choices=["active", "suspend"], help="Initial status")
    p.add_argument("--json", **json_kwargs)

    # --- ad-update ---
    p = subparsers.add_parser("ad-update", help="Update ad status (in place, no new ID)")
    p.add_argument("--ad-id", type=int, required=True, help="Ad ID")
    p.add_argument("--status", choices=["active", "suspend"], help="New status")
    p.add_argument("--json", **json_kwargs)

    # --- ad-replace ---
    p = subparsers.add_parser(
        "ad-replace",
        help="Safely change a text ad's creative (atomic swap; original kept if the new ad fails validation)")
    p.add_argument("--ad-id", type=int, required=True, help="Ad ID to replace")
    p.add_argument("--headline1", help="New headline 1")
    p.add_argument("--headline2", help="New headline 2")
    p.add_argument("--headline3", help="New headline 3")
    p.add_argument("--description1", "--description", dest="description1", help="New description 1")
    p.add_argument("--description2", help="New description 2")
    p.add_argument("--final-url", help="New final URL")
    p.add_argument("--path1", help="New display path 1")
    p.add_argument("--path2", help="New display path 2")
    p.add_argument("--json", **json_kwargs)

    # --- ad-remove ---
    p = subparsers.add_parser("ad-remove", help="Remove ad")
    p.add_argument("--ad-id", type=int, required=True, help="Ad ID")
    p.add_argument("--confirm", action="store_true", help="Required for deletion")
    p.add_argument("--json", **json_kwargs)

    # --- ad-stats ---
    p = subparsers.add_parser("ad-stats", help="Ad statistics")
    p.add_argument("--group-id", type=int, help="Group ID")
    p.add_argument("--date-from", help="Start date YYYY-MM-DD")
    p.add_argument("--date-to", help="End date YYYY-MM-DD")
    p.add_argument("--granularity", choices=STAT_GRANULARITIES, default="total",
                   help="Split stats by period (default: total)")
    p.add_argument("--json", **json_kwargs)

    # --- ad-restore ---
    p = subparsers.add_parser("ad-restore", help="Restore (undelete) a removed ad")
    p.add_argument("--ad-id", type=int, required=True, help="Ad ID")
    p.add_argument("--json", **json_kwargs)

    # --- negatives ---
    p = subparsers.add_parser("negatives", help="List negative keywords")
    p.add_argument("--group-id", type=int, help="Filter by group ID")
    p.add_argument("--campaign-id", type=int, help="Filter by campaign ID")
    p.add_argument("--json", **json_kwargs)

    # --- negative-add ---
    p = subparsers.add_parser("negative-add", help="Add negative keyword")
    p.add_argument("--group-id", type=int, help="Group ID")
    p.add_argument("--campaign-id", type=int, help="Campaign ID")
    p.add_argument("--name", required=True, help="Negative keyword text")
    p.add_argument("--match-type", default="negativeBroad",
                   choices=["negativeBroad", "negativePhrase", "negativeExact"], help="Match type")
    p.add_argument("--json", **json_kwargs)

    # --- negative-add-batch ---
    p = subparsers.add_parser("negative-add-batch", help="Batch add negatives")
    p.add_argument("--group-id", type=int, help="Group ID")
    p.add_argument("--campaign-id", type=int, help="Campaign ID")
    p.add_argument("--keywords-json", required=True, help='JSON array: [{"name":"kw","matchType":"negativeBroad"}] or ["kw1","kw2"]')
    p.add_argument("--json", **json_kwargs)

    # --- negative-remove ---
    p = subparsers.add_parser(
        "negative-remove",
        help="Permanently delete a group negative (by --group-id + --name + --match-type, or --keyword-id)")
    p.add_argument("--group-id", type=int, help="Group ID")
    p.add_argument("--name", help="Negative keyword text")
    p.add_argument("--match-type", default="negativeBroad",
                   choices=["negativeBroad", "negativePhrase", "negativeExact",
                            "broad", "phrase", "exact"],
                   help="Match type (default: negativeBroad; the short forms from `negatives` work too)")
    p.add_argument("--keyword-id", type=int,
                   help="Negative keyword ID from `negatives` — looked up, then deleted by name + match type")
    p.add_argument("--confirm", action="store_true", help="Required for deletion")
    p.add_argument("--json", **json_kwargs)

    # --- suggest ---
    p = subparsers.add_parser("suggest", help="Keyword suggestions")
    p.add_argument("--query", required=True, help="Seed query")
    p.add_argument("--limit", type=int, default=50, help="Max results (default: 50)")
    p.add_argument("--related", action="store_true", help="Include related keywords")
    p.add_argument("--order-by", default="avgSearchCount",
                   choices=["avgSearchCount", "cpc", "score"], help="Sort order")
    p.add_argument("--json", **json_kwargs)

    # --- suggest-stats ---
    p = subparsers.add_parser("suggest-stats", help="Search volume for keywords")
    p.add_argument("--queries", required=True, help="Comma-separated keywords")
    p.add_argument("--granularity", default="monthly", choices=["monthly", "daily"], help="Granularity")
    p.add_argument("--json", **json_kwargs)

    # --- search-queries ---
    p = subparsers.add_parser("search-queries", help="Search query report")
    p.add_argument("--campaign-id", type=int, help="Campaign ID")
    p.add_argument("--group-id", type=int, help="Group ID")
    p.add_argument("--date-from", help="Start date YYYY-MM-DD")
    p.add_argument("--date-to", help="End date YYYY-MM-DD")
    p.add_argument("--limit", type=int, default=100, help="Max results (default: 100)")
    p.add_argument("--json", **json_kwargs)

    # --- sitelinks ---
    p = subparsers.add_parser("sitelinks", help="List sitelinks")
    p.add_argument("--json", **json_kwargs)

    # --- sitelink-create ---
    p = subparsers.add_parser("sitelink-create", help="Create sitelink (for a callout use callout-create)")
    p.add_argument("--name", required=True, help="Sitelink text")
    p.add_argument("--url", required=True, help="Sitelink URL")
    p.add_argument("--json", **json_kwargs)

    # --- sitelink-remove ---
    p = subparsers.add_parser("sitelink-remove", help="Remove sitelink")
    p.add_argument("--sitelink-id", type=int, required=True, help="Sitelink ID")
    p.add_argument("--confirm", action="store_true", help="Required for deletion")
    p.add_argument("--json", **json_kwargs)

    # --- sitelink-update ---
    p = subparsers.add_parser(
        "sitelink-update",
        help="Update sitelink (NOTE: renaming creates a NEW sitelink ID)")
    p.add_argument("--sitelink-id", type=int, required=True, help="Sitelink ID")
    p.add_argument("--name", help="New name (creates a new ID server-side)")
    p.add_argument("--url", help="New URL")
    p.add_argument("--json", **json_kwargs)

    # --- sitelink-assign ---
    p = subparsers.add_parser(
        "sitelink-assign",
        help="Assign sitelinks to a campaign or group — replaces its sitelinks, "
             "keeps its callouts (mirror of callout-assign)")
    p.add_argument("--campaign-id", type=int, help="Campaign ID")
    p.add_argument("--group-id", type=int, help="Group ID")
    p.add_argument("--sitelink-ids", required=True,
                   help='Comma-separated sitelink IDs; "" clears the assignment')
    p.add_argument("--json", **json_kwargs)

    # --- sitelinks-assigned ---
    p = subparsers.add_parser(
        "sitelinks-assigned", help="Show sitelinks assigned to a campaign or group")
    p.add_argument("--campaign-id", type=int, help="Campaign ID")
    p.add_argument("--group-id", type=int, help="Group ID")
    p.add_argument("--json", **json_kwargs)

    # --- callouts ---
    p = subparsers.add_parser("callouts", help="List callouts (popisky)")
    p.add_argument("--json", **json_kwargs)

    # --- callout-create ---
    p = subparsers.add_parser("callout-create", help="Create callout")
    p.add_argument("--name", required=True, help="Callout text")
    p.add_argument("--json", **json_kwargs)

    # --- callout-remove ---
    p = subparsers.add_parser("callout-remove", help="Remove callout")
    p.add_argument("--callout-id", type=int, required=True, help="Callout ID")
    p.add_argument("--confirm", action="store_true", help="Required for deletion")
    p.add_argument("--json", **json_kwargs)

    # --- callout-assign ---
    p = subparsers.add_parser(
        "callout-assign",
        help="Assign callouts to a campaign or group — replaces its callouts, keeps its sitelinks")
    p.add_argument("--campaign-id", type=int, help="Campaign ID")
    p.add_argument("--group-id", type=int, help="Group ID")
    p.add_argument("--callout-ids", required=True,
                   help='Comma-separated callout IDs; "" removes all callouts')
    p.add_argument("--dry-run", action="store_true",
                   help="Show the resulting set without writing")
    p.add_argument("--json", **json_kwargs)

    # --- callouts-assigned ---
    p = subparsers.add_parser(
        "callouts-assigned", help="Show callouts assigned to a campaign or group")
    p.add_argument("--campaign-id", type=int, help="Campaign ID")
    p.add_argument("--group-id", type=int, help="Group ID")
    p.add_argument("--json", **json_kwargs)

    # --- conversions ---
    p = subparsers.add_parser("conversions", help="List conversion definitions")
    p.add_argument("--json", **json_kwargs)

    # --- conversion-types ---
    p = subparsers.add_parser("conversion-types", help="List conversion type IDs (for conversion-create)")
    p.add_argument("--json", **json_kwargs)

    # --- conversion-create ---
    p = subparsers.add_parser("conversion-create", help="Create conversion definition")
    p.add_argument("--name", required=True, help="Conversion name")
    p.add_argument("--type-id", type=int, required=True, help="Conversion type ID (see conversion-types)")
    p.add_argument("--value", type=float, help="Conversion value in CZK")
    p.add_argument("--color", help="Hex color (e.g. #ff0000)")
    p.add_argument("--json", **json_kwargs)

    # --- conversion-update ---
    p = subparsers.add_parser("conversion-update", help="Update conversion definition")
    p.add_argument("--conversion-id", type=int, required=True, help="Conversion ID")
    p.add_argument("--name", help="New name")
    p.add_argument("--value", type=float, help="New value in CZK")
    p.add_argument("--color", help="New hex color")
    p.add_argument("--json", **json_kwargs)

    # --- conversion-remove ---
    p = subparsers.add_parser("conversion-remove", help="Remove conversion definition")
    p.add_argument("--conversion-id", type=int, required=True, help="Conversion ID")
    p.add_argument("--confirm", action="store_true", help="Required for deletion")
    p.add_argument("--json", **json_kwargs)

    # --- SEM (API Fénix; needs SKLIK_FENIX_REFRESH_TOKEN[_NAME] in .env) ---
    p = subparsers.add_parser(
        "sem-status", help="Is SEM (Seznam Event Measurement) activated? (Fénix)")
    p.add_argument("--json", **json_kwargs)

    p = subparsers.add_parser(
        "sem-conversions", help="List SEM conversions with event and conditions (Fénix)")
    p.add_argument("--include-deleted", action="store_true", help="Also show removed conversions")
    p.add_argument("--json", **json_kwargs)

    condition_help = ("KEY:TYPE:VALUE, repeatable (all in one group). Keys: url, value (CZK), "
                      "content_category, content_name, content_type, item_id, event_source, "
                      "user_region, user_ge, user_ct. Types: contains, equals, starts, ends, their "
                      "not_ forms, greater_than, less_than. E.g. value:greater_than:1500")

    p = subparsers.add_parser(
        "sem-conversion-create",
        help="Create a SEM conversion — also creates a retargeting list from it (Fénix)")
    p.add_argument("--name", required=True, help='Name, e.g. "Nákup nad 1 500 Kč (vedlejší)"')
    p.add_argument("--event", required=True, choices=SEM_EVENTS, help="SEM event the conversion counts")
    p.add_argument("--value", type=int, default=0,
                   help="Conversion value in CZK (default 0 = secondary conversion)")
    p.add_argument("--description", help="Optional description")
    p.add_argument("--condition", action="append", metavar="KEY:TYPE:VALUE", help=condition_help)
    p.add_argument("--conditions-json", help="Advanced: raw conditionGroups (value key in haléře)")
    p.add_argument("--dry-run", action="store_true", help="Only validate on the API side, create nothing")
    p.add_argument("--json", **json_kwargs)

    p = subparsers.add_parser("sem-conversion-update", help="Update a SEM conversion (Fénix)")
    p.add_argument("--conversion-id", type=int, required=True, help="SEM conversion ID")
    p.add_argument("--name", help="New name")
    p.add_argument("--description", help="New description")
    p.add_argument("--value", type=int, help="New value in CZK")
    p.add_argument("--condition", action="append", metavar="KEY:TYPE:VALUE",
                   help="Replace conditions (see sem-conversion-create)")
    p.add_argument("--conditions-json", help="Advanced: raw conditionGroups (value key in haléře)")
    p.add_argument("--dry-run", action="store_true", help="Only validate on the API side, change nothing")
    p.add_argument("--json", **json_kwargs)

    p = subparsers.add_parser(
        "sem-conversion-remove", help="Remove (or --restore) a SEM conversion (Fénix)")
    p.add_argument("--conversion-id", type=int, required=True, help="SEM conversion ID")
    p.add_argument("--restore", action="store_true", help="Restore a removed conversion instead")
    p.add_argument("--confirm", action="store_true", help="Required for removal")
    p.add_argument("--json", **json_kwargs)

    # --- retargeting ---
    p = subparsers.add_parser("retargeting", help="List retargeting (audience) lists")
    p.add_argument("--detail", action="store_true",
                   help="Add audience size (users), membership days and URL conditions")
    p.add_argument("--json", **json_kwargs)

    # --- lookalikes ---
    p = subparsers.add_parser(
        "lookalikes", help="List lookalike audiences (size, accuracy, source list)")
    p.add_argument("--include-deleted", action="store_true", help="Also list deleted lookalikes")
    p.add_argument("--json", **json_kwargs)

    # --- retargeting-create ---
    p = subparsers.add_parser("retargeting-create", help="Create retargeting list")
    p.add_argument("--name", required=True, help="List name")
    p.add_argument("--membership", type=int, required=True, help="Membership duration in days")
    p.add_argument("--description", help="Optional description")
    p.add_argument("--use-historic", action="store_true", help="Include historic URL requests")
    p.add_argument("--take-all-users", dest="take_all_users", action="store_const", const=True,
                   default=None, help="Capture all visitors (default unless --conditions-json given)")
    p.add_argument("--conditions-json",
                   help='URL condition groups as JSON (advanced): '
                        '\'[{"conditions":[{"type":"contains","value":"/dekujeme"}]}]\' — '
                        'type: contains/not_contains/equals/not_equals/starts/not_starts/ends/not_ends')
    p.add_argument("--json", **json_kwargs)

    # --- lookalike-create ---
    p = subparsers.add_parser(
        "lookalike-create",
        help="Create a lookalike retargeting list from a source list (modelling runs only while both "
             "lists are attached to an active ad group)")
    p.add_argument("--name", required=True, help="Lookalike list name")
    p.add_argument("--source-list-id", dest="source_list_id", type=int, required=True,
                   help="Source retargeting list ID")
    p.add_argument("--accuracy", choices=["low", "medium", "high"], default="medium",
                   help="Accuracy vs reach (default medium)")
    p.add_argument("--description", help="Optional description")
    p.add_argument("--json", **json_kwargs)

    # --- retargeting-update ---
    p = subparsers.add_parser("retargeting-update", help="Update retargeting list")
    p.add_argument("--list-id", type=int, required=True, help="Retargeting list ID")
    p.add_argument("--name", help="New name")
    p.add_argument("--membership", type=int, help="New membership duration in days")
    p.add_argument("--description", help="New description")
    p.add_argument("--json", **json_kwargs)

    # --- retargeting-remove ---
    p = subparsers.add_parser("retargeting-remove", help="Remove retargeting list")
    p.add_argument("--list-id", type=int, required=True, help="Retargeting list ID")
    p.add_argument("--confirm", action="store_true", help="Required for deletion")
    p.add_argument("--rename-first", action="store_true",
                   help="Rename the list to 'ZRUŠENO <name>' before removing it: a removed "
                        "list keeps its name reserved (406 retargeting_list_name_unique)")
    p.add_argument("--json", **json_kwargs)

    # --- retargeting-attach ---
    p = subparsers.add_parser(
        "retargeting-attach", help="Attach an audience list to an ad group as targeting")
    p.add_argument("--list-id", type=int, required=True, help="Retargeting list ID")
    p.add_argument("--group-id", type=int, required=True, help="Group ID")
    p.add_argument("--json", **json_kwargs)

    # --- lookalike audiences: update / remove / restore ---
    p = subparsers.add_parser("lookalike-update",
                              help="Update a lookalike audience: name, status, accuracy, source list")
    p.add_argument("--list-id", type=int, required=True, help="Lookalike list ID")
    p.add_argument("--name", help="New name")
    p.add_argument("--description", help="New description")
    p.add_argument("--status", choices=["active", "suspend"], help="Status")
    p.add_argument("--accuracy", choices=["low", "medium", "high"], help="Modelling accuracy")
    p.add_argument("--source-list-id", type=int, help="New source retargeting list")
    p.add_argument("--json", **json_kwargs)

    p = subparsers.add_parser("lookalike-remove", help="Remove lookalike audiences (restorable)")
    p.add_argument("--list-id", required=True, help="Lookalike list ID(s), comma-separated")
    p.add_argument("--confirm", action="store_true", help="Required for removal")
    p.add_argument("--json", **json_kwargs)

    p = subparsers.add_parser("lookalike-restore", help="Restore removed lookalike audiences")
    p.add_argument("--list-id", required=True, help="Lookalike list ID(s), comma-separated")
    p.add_argument("--json", **json_kwargs)

    # --- retargeting-attached-update ---
    p = subparsers.add_parser(
        "retargeting-attached-update",
        help="Change CPC / CPM / status of an audience attached to a group")
    p.add_argument("--list-id", type=int, required=True, help="Retargeting list ID")
    p.add_argument("--group-id", type=int, required=True, help="Group ID")
    _add_bid_args(p)
    p.add_argument("--json", **json_kwargs)

    # --- retargeting e-mail audiences ---
    p = subparsers.add_parser(
        "retargeting-emails", help="List e-mail audiences (customer e-mail lists)")
    p.add_argument("--detail", action="store_true", help="Add user counts and membership")
    p.add_argument("--include-deleted", action="store_true", help="Also show removed lists")
    p.add_argument("--json", **json_kwargs)

    p = subparsers.add_parser(
        "retargeting-email-create",
        help="Create an empty e-mail audience (needs e-mail retargeting terms accepted)")
    p.add_argument("--name", required=True, help="List name (unique, must not contain 'drtg')")
    p.add_argument("--description", help="Optional description")
    p.add_argument("--json", **json_kwargs)

    p = subparsers.add_parser(
        "retargeting-email-update", help="Rename / re-describe / pause / resume an e-mail audience")
    p.add_argument("--list-id", type=int, required=True, help="E-mail audience ID")
    p.add_argument("--name", help="New name")
    p.add_argument("--description", help="New description")
    p.add_argument("--status", choices=["active", "suspend"], help="Activate or pause")
    p.add_argument("--json", **json_kwargs)

    p = subparsers.add_parser(
        "retargeting-email-add",
        help="Add addresses to an e-mail audience (normalised, de-duplicated, sent in batches of 1000)")
    p.add_argument("--list-id", type=int, required=True, help="E-mail audience ID")
    p.add_argument("--emails", help="Comma-separated addresses (prefer --file: addresses typed here stay in the shell history)")
    p.add_argument("--file", help="File with one address per line (CSV: first column)")
    p.add_argument("--json", **json_kwargs)

    p = subparsers.add_parser(
        "retargeting-email-remove-emails", help="Remove specific addresses from an e-mail audience")
    p.add_argument("--list-id", type=int, required=True, help="E-mail audience ID")
    p.add_argument("--emails", help="Comma-separated addresses (prefer --file: addresses typed here stay in the shell history)")
    p.add_argument("--file", help="File with one address per line (CSV: first column)")
    p.add_argument("--confirm", action="store_true", help="Required for removal")
    p.add_argument("--json", **json_kwargs)

    p = subparsers.add_parser(
        "retargeting-email-clear", help="Remove ALL addresses from an e-mail audience (list stays)")
    p.add_argument("--list-id", type=int, required=True, help="E-mail audience ID")
    p.add_argument("--confirm", action="store_true", help="Required for removal")
    p.add_argument("--json", **json_kwargs)

    p = subparsers.add_parser(
        "retargeting-email-terms", help="Check whether e-mail retargeting terms are accepted")
    p.add_argument("--json", **json_kwargs)

    # --- retargeting-detach ---
    p = subparsers.add_parser(
        "retargeting-detach", help="Detach an audience list from an ad group")
    p.add_argument("--list-id", type=int, required=True, help="Retargeting list ID")
    p.add_argument("--group-id", type=int, required=True, help="Group ID")
    p.add_argument("--confirm", action="store_true", help="Required for detaching")
    p.add_argument("--json", **json_kwargs)

    # --- retargeting-attached ---
    p = subparsers.add_parser(
        "retargeting-attached",
        help="List audience lists attached to a group (all groups if omitted)")
    p.add_argument("--group-id", type=int, help="Group ID (all groups if omitted)")
    p.add_argument("--json", **json_kwargs)

    # --- retargeting-exclude ---
    p = subparsers.add_parser(
        "retargeting-exclude",
        help="Exclude an audience from a campaign or group (negative retargeting)")
    p.add_argument("--list-id", type=int, required=True, help="Retargeting list ID")
    p.add_argument("--campaign-id", type=int, help="Campaign ID")
    p.add_argument("--group-id", type=int, help="Group ID")
    p.add_argument("--json", **json_kwargs)

    # --- retargeting-exclude-remove ---
    p = subparsers.add_parser(
        "retargeting-exclude-remove",
        help="Stop excluding an audience from a campaign or group")
    p.add_argument("--list-id", type=int, required=True, help="Retargeting list ID")
    p.add_argument("--campaign-id", type=int, help="Campaign ID")
    p.add_argument("--group-id", type=int, help="Group ID")
    p.add_argument("--confirm", action="store_true", help="Required for removal")
    p.add_argument("--json", **json_kwargs)

    # --- retargeting-excluded ---
    p = subparsers.add_parser(
        "retargeting-excluded",
        help="List excluded audiences (campaign- and group-level)")
    p.add_argument("--campaign-id", type=int, help="Filter by campaign ID")
    p.add_argument("--group-id", type=int, help="Filter by group ID")
    p.add_argument("--json", **json_kwargs)

    # --- retargeting combinations ---
    p = subparsers.add_parser(
        "retargeting-combinations",
        help="List retargeting combinations (lists joined with and/or/not)")
    p.add_argument("--detail", action="store_true", help="Add list groups and user counts")
    p.add_argument("--include-deleted", action="store_true", help="Also show removed combinations")
    p.add_argument("--json", **json_kwargs)

    p = subparsers.add_parser(
        "retargeting-combination-create",
        help="Create a combination; each --and/--or/--not is one list group, groups are ANDed")
    p.add_argument("--name", required=True, help="Combination name")
    p.add_argument("--description", help="Optional description")
    p.add_argument("--and", dest="op_and", action="append", metavar="IDS",
                   help="List IDs (comma-separated) the user must be in ALL of; repeatable")
    p.add_argument("--or", dest="op_or", action="append", metavar="IDS",
                   help="List IDs (comma-separated) the user must be in AT LEAST ONE of; repeatable")
    p.add_argument("--not", dest="op_not", action="append", metavar="IDS",
                   help="List IDs (comma-separated) the user must be in NONE of; repeatable")
    p.add_argument("--groups-json",
                   help='Advanced: raw listGroups, e.g. \'[{"operator":"or","listIds":[1,2]}]\'')
    p.add_argument("--json", **json_kwargs)

    p = subparsers.add_parser(
        "retargeting-combination-update",
        help="Rename / re-describe / pause / resume a combination (list groups unchanged)")
    p.add_argument("--combination-id", type=int, required=True, help="Combination ID")
    p.add_argument("--name", help="New name")
    p.add_argument("--description", help="New description")
    p.add_argument("--status", choices=["active", "suspend"], help="Activate or pause")
    p.add_argument("--json", **json_kwargs)

    p = subparsers.add_parser("retargeting-combination-remove", help="Remove a combination")
    p.add_argument("--combination-id", type=int, required=True, help="Combination ID")
    p.add_argument("--confirm", action="store_true", help="Required for deletion")
    p.add_argument("--json", **json_kwargs)

    p = subparsers.add_parser(
        "retargeting-combination-attach", help="Attach a combination to an ad group as targeting")
    p.add_argument("--combination-id", type=int, required=True, help="Combination ID")
    p.add_argument("--group-id", type=int, required=True, help="Group ID")
    p.add_argument("--json", **json_kwargs)

    p = subparsers.add_parser(
        "retargeting-combination-detach", help="Detach a combination from an ad group")
    p.add_argument("--combination-id", type=int, required=True, help="Combination ID")
    p.add_argument("--group-id", type=int, required=True, help="Group ID")
    p.add_argument("--confirm", action="store_true", help="Required for detaching")
    p.add_argument("--json", **json_kwargs)

    p = subparsers.add_parser(
        "retargeting-combinations-attached",
        help="List combinations attached to a group (all groups if omitted)")
    p.add_argument("--group-id", type=int, help="Group ID (all groups if omitted)")
    p.add_argument("--json", **json_kwargs)

    # --- banner-formats ---
    p = subparsers.add_parser("banner-formats", help="List allowed banner formats")
    p.add_argument("--json", **json_kwargs)

    # --- banners ---
    p = subparsers.add_parser("banners", help="List image banners")
    p.add_argument("--group-id", type=int, help="Filter by group ID")
    p.add_argument("--json", **json_kwargs)

    # --- banner-create ---
    p = subparsers.add_parser("banner-create", help="Create image banner")
    p.add_argument("--group-id", type=int, required=True, help="Group ID")
    p.add_argument("--name", required=True, help="Banner name")
    p.add_argument("--clickthru-url", dest="clickthru_url", required=True, help="Click-through URL")
    p.add_argument("--image", required=True, help="Image: local path or http(s) URL (jpg/png/gif)")
    p.add_argument("--status", choices=["active", "suspend"], help="Initial status")
    p.add_argument("--json", **json_kwargs)

    # --- banner-download ---
    p = subparsers.add_parser("banner-download", help="Download a group's banner images to a directory")
    p.add_argument("--group-id", type=int, required=True, help="Group ID")
    p.add_argument("--out", required=True, help="Output directory (created if missing)")
    p.add_argument("--json", **json_kwargs)

    # --- banner-remove ---
    p = subparsers.add_parser("banner-remove", help="Remove image banner")
    p.add_argument("--banner-id", type=int, required=True, help="Banner ID")
    p.add_argument("--confirm", action="store_true", help="Required for deletion")
    p.add_argument("--json", **json_kwargs)

    # --- banner-update ---
    p = subparsers.add_parser(
        "banner-update",
        help="Update banner status/name/clickthru URL (image change = create-first replace)")
    p.add_argument("--banner-id", type=int, required=True, help="Banner ID")
    p.add_argument("--name", help="New name")
    p.add_argument("--clickthru-url", dest="clickthru_url", help="New click-through URL")
    p.add_argument("--status", choices=["active", "suspend"], help="New status")
    p.add_argument("--json", **json_kwargs)

    # --- banner-restore ---
    p = subparsers.add_parser("banner-restore", help="Restore (undelete) a removed banner")
    p.add_argument("--banner-id", type=int, required=True, help="Banner ID")
    p.add_argument("--json", **json_kwargs)

    # --- placements ---
    p = subparsers.add_parser("placements", help="List placement patterns (content network targeting)")
    p.add_argument("--group-id", type=int, help="Filter by group ID")
    p.add_argument("--include-deleted", action="store_true",
                   help="Also list removed placements (marked deleted; hidden by default)")
    p.add_argument("--json", **json_kwargs)

    # --- placement-stats ---
    p = subparsers.add_parser("placement-stats",
                              help="Placement statistics: cost, clicks, conversions per pattern")
    p.add_argument("--campaign-id", type=int, help="Filter by campaign ID")
    p.add_argument("--group-id", type=int, help="Filter by group ID")
    p.add_argument("--date-from", help="Start date YYYY-MM-DD")
    p.add_argument("--date-to", help="End date YYYY-MM-DD")
    p.add_argument("--granularity", choices=STAT_GRANULARITIES, default="total",
                   help="Split stats by period (default: total)")
    p.add_argument("--json", **json_kwargs)

    # --- placement-create ---
    p = subparsers.add_parser("placement-create", help="Add placement (target website) to a display group")
    p.add_argument("--group-id", type=int, required=True, help="Group ID")
    p.add_argument("--pattern", required=True,
                   help='URL pattern, e.g. "forbes.cz" or "www.e15.cz/byznys"')
    p.add_argument("--cpc", type=float, help="Placement max CPC in CZK (default: group CPC)")
    p.add_argument("--status", choices=["active", "suspend"], help="Initial status")
    p.add_argument("--json", **json_kwargs)

    # --- placement-update ---
    p = subparsers.add_parser("placement-update",
                              help="Change CPC / CPM / status of a placement pattern")
    p.add_argument("--pattern-id", type=int, required=True, help="Pattern ID (from `placements`)")
    _add_bid_args(p)
    p.add_argument("--json", **json_kwargs)

    # --- placement-remove ---
    p = subparsers.add_parser("placement-remove", help="Remove placement pattern")
    p.add_argument("--pattern-id", type=int, required=True, help="Pattern ID")
    p.add_argument("--confirm", action="store_true", help="Required for deletion")
    p.add_argument("--json", **json_kwargs)

    # --- placements-excluded ---
    p = subparsers.add_parser(
        "placements-excluded", help="List excluded websites (negative placements)")
    p.add_argument("--group-id", type=int, help="Filter by group ID")
    p.add_argument("--json", **json_kwargs)

    # --- placement-exclude ---
    p = subparsers.add_parser(
        "placement-exclude", help="Exclude a website from a display group")
    p.add_argument("--group-id", type=int, required=True, help="Group ID")
    p.add_argument("--pattern", required=True,
                   help='URL pattern to exclude, e.g. "spamweb.cz"')
    p.add_argument("--json", **json_kwargs)

    # --- placement-exclude-remove ---
    p = subparsers.add_parser(
        "placement-exclude-remove",
        help="Remove a negative placement (stop excluding the website)")
    p.add_argument("--pattern-id", type=int, required=True, help="Negative pattern ID")
    p.add_argument("--confirm", action="store_true", help="Required for deletion")
    p.add_argument("--json", **json_kwargs)

    # --- placement-exclude-restore ---
    p = subparsers.add_parser(
        "placement-exclude-restore",
        help="Restore a removed negative placement (re-exclude the website)")
    p.add_argument("--pattern-id", type=int, required=True, help="Negative pattern ID")
    p.add_argument("--json", **json_kwargs)

    # --- display targeting: interests / themes / intends ---
    type_kwargs: dict = {
        "choices": ["interest", "theme", "intend"], "required": True,
        "help": "Targeting dimension: interest (zájmy), theme (témata), intend (úmysly)",
    }

    p = subparsers.add_parser(
        "targeting-categories",
        help="List available categories of a display-targeting dimension")
    p.add_argument("--type", **type_kwargs)
    p.add_argument("--json", **json_kwargs)

    p = subparsers.add_parser(
        "targeting",
        help="List display-targeting entries (interests/themes/intends) on groups")
    p.add_argument("--type", **type_kwargs)
    p.add_argument("--group-id", type=int, help="Filter by group ID")
    p.add_argument("--negative", action="store_true", help="Show exclusions instead")
    p.add_argument("--json", **json_kwargs)

    p = subparsers.add_parser(
        "targeting-add", help="Add a category targeting to a display group")
    p.add_argument("--type", **type_kwargs)
    p.add_argument("--group-id", type=int, required=True, help="Group ID")
    p.add_argument("--category-id", type=int, required=True,
                   help="Category ID (see targeting-categories)")
    p.add_argument("--cpc", type=float, help="Max CPC in CZK (default: group CPC)")
    p.add_argument("--cpt", type=float, help="Max CPT in CZK (default: group setting)")
    p.add_argument("--status", choices=["active", "suspend"], help="Initial status")
    p.add_argument("--json", **json_kwargs)

    p = subparsers.add_parser(
        "targeting-exclude", help="Exclude a category from a display group")
    p.add_argument("--type", **type_kwargs)
    p.add_argument("--group-id", type=int, required=True, help="Group ID")
    p.add_argument("--category-id", type=int, required=True,
                   help="Category ID (see targeting-categories)")
    p.add_argument("--json", **json_kwargs)

    p = subparsers.add_parser(
        "targeting-remove",
        help="Remove a targeting entry (or an exclusion with --negative)")
    p.add_argument("--type", **type_kwargs)
    p.add_argument("--id", type=int, required=True, help="Targeting entry ID")
    p.add_argument("--negative", action="store_true", help="The ID is an exclusion")
    p.add_argument("--confirm", action="store_true", help="Required for deletion")
    p.add_argument("--json", **json_kwargs)

    p = subparsers.add_parser(
        "targeting-update",
        help="Change CPC / CPM / status of a targeting entry (interest, theme, intend)")
    p.add_argument("--type", **type_kwargs)
    p.add_argument("--id", type=int, required=True, help="Targeting entry ID (from `targeting`)")
    _add_bid_args(p)
    p.add_argument("--json", **json_kwargs)

    p = subparsers.add_parser(
        "targeting-restore",
        help="Restore a removed targeting entry (re-add same category = 409; restore instead)")
    p.add_argument("--type", **type_kwargs)
    p.add_argument("--id", type=int, required=True, help="Targeting entry ID")
    p.add_argument("--negative", action="store_true", help="The ID is an exclusion")
    p.add_argument("--json", **json_kwargs)

    # --- shared budgets ---
    p = subparsers.add_parser("budgets", help="List shared budgets (amounts in CZK)")
    p.add_argument("--json", **json_kwargs)

    p = subparsers.add_parser("budget-create", help="Create shared budget")
    p.add_argument("--name", required=True, help="Budget name")
    p.add_argument("--day-budget", type=float, required=True, help="Daily budget in CZK")
    p.add_argument("--campaign-ids", help="Comma-separated campaign IDs to assign")
    p.add_argument("--json", **json_kwargs)

    p = subparsers.add_parser(
        "budget-update", help="Update shared budget / its campaign assignment")
    p.add_argument("--budget-id", type=int, required=True, help="Shared budget ID")
    p.add_argument("--name", help="New name")
    p.add_argument("--day-budget", type=float, help="New daily budget in CZK")
    p.add_argument("--add-campaign-ids", help="Comma-separated campaign IDs to assign")
    p.add_argument("--remove-campaign-ids", help="Comma-separated campaign IDs to unassign")
    p.add_argument("--remove-all-campaigns", action="store_true",
                   help="Unassign ALL campaigns (excludes the add/remove flags)")
    p.add_argument("--json", **json_kwargs)

    p = subparsers.add_parser(
        "budget-check",
        help="Flag campaigns whose daily spend keeps hitting the daily budget (spend vs budget, not API flags)")
    p.add_argument("--days", type=int, default=7, help="Window length in days (default 7, ends yesterday)")
    p.add_argument("--threshold", type=float, default=90,
                   help="Spend as %% of the daily budget that counts as 'at cap' (default 90)")
    p.add_argument("--min-days", type=int, default=2,
                   help="Days at cap needed to flag the budget as limiting (default 2)")
    p.add_argument("--include-today", action="store_true",
                   help="Count today too (partial day, usually under-spent)")
    p.add_argument("--all", action="store_true",
                   help="List every active budget, not only the limited ones")
    p.add_argument("--min-history", type=int, default=3,
                   help="A budget that started spending inside the window with fewer days "
                        "of spend than this is marked newInWindow (default 3)")
    p.add_argument("--json", **json_kwargs)

    p = subparsers.add_parser("budget-remove", help="Remove shared budget")
    p.add_argument("--budget-id", type=int, required=True, help="Shared budget ID")
    p.add_argument("--confirm", action="store_true", help="Required for deletion")
    p.add_argument("--json", **json_kwargs)

    # --- credit ---
    p = subparsers.add_parser("credit", help="Show wallet credit (CZK)")
    p.add_argument("--json", **json_kwargs)

    # --- account-stats ---
    p = subparsers.add_parser("account-stats",
                              help="Whole-account stats in one call (client.stats), Zboží included")
    p.add_argument("--date-from", help="Start date YYYY-MM-DD (default: 30 days ending yesterday)")
    p.add_argument("--date-to", help="End date YYYY-MM-DD (default: yesterday)")
    p.add_argument("--granularity", choices=STAT_GRANULARITIES, default="total",
                   help="Split stats by period (default: total)")
    p.add_argument("--no-zbozi", action="store_true", help="Leave out Seznam Nákupy (Zboží)")
    p.add_argument("--no-fulltext", action="store_true", help="Leave out search")
    p.add_argument("--no-context", action="store_true", help="Leave out the content network")
    p.add_argument("--by-conversion", action="store_true", help="Split by conversion")
    p.add_argument("--json", **json_kwargs)

    # --- retargeting-stats ---
    p = subparsers.add_parser("retargeting-stats",
                              help="Performance per audience attached to groups (retargeting report)")
    p.add_argument("--campaign-id", type=int, help="Filter by campaign ID")
    p.add_argument("--group-id", type=int, help="Filter by group ID")
    p.add_argument("--with-zero", action="store_true", help="Also rows without impressions")
    p.add_argument("--date-from", help="Start date YYYY-MM-DD (default: 30 days ending yesterday)")
    p.add_argument("--date-to", help="End date YYYY-MM-DD (default: yesterday)")
    p.add_argument("--granularity", choices=STAT_GRANULARITIES, default="total",
                   help="Split stats by period (default: total)")
    p.add_argument("--json", **json_kwargs)

    # --- sitelink-stats ---
    p = subparsers.add_parser("sitelink-stats",
                              help="Performance per sitelink / callout (sitelinks report)")
    p.add_argument("--campaign-id", type=int, help="Filter by campaign ID")
    p.add_argument("--group-id", type=int, help="Filter by group ID (group-level assignments)")
    p.add_argument("--with-zero", action="store_true", help="Also rows without impressions")
    p.add_argument("--date-from", help="Start date YYYY-MM-DD (default: 30 days ending yesterday)")
    p.add_argument("--date-to", help="End date YYYY-MM-DD (default: yesterday)")
    p.add_argument("--granularity", choices=STAT_GRANULARITIES, default="total",
                   help="Split stats by period (default: total)")
    p.add_argument("--json", **json_kwargs)

    # --- regions ---
    p = subparsers.add_parser(
        "regions", help="List predefined region IDs for --regions targeting")
    p.add_argument("--json", **json_kwargs)

    # --- autotagging ---
    p = subparsers.add_parser("autotagging", help="Show autotagging (UTM) config")
    p.add_argument("--json", **json_kwargs)

    p = subparsers.add_parser(
        "autotagging-update",
        help="Update autotagging config (merged over the current settings)")
    p.add_argument("--enabled", choices=["on", "off"], help="Enable/disable autotagging")
    p.add_argument("--config-json", help="Partial config as JSON, merged over current")
    p.add_argument("--json", **json_kwargs)

    # --- Nákupy / feed (Fénix REST API) ---
    premise_kwargs: dict = {
        "type": int, "dest": "premise_id", "default": None, "metavar": "ID",
        "help": "Shop (provozovna) ID — default: SKLIK_FENIX_PREMISE in .env",
    }

    p = subparsers.add_parser("feed-status",
                              help="Nákupy feed URL + last import (Fénix)")
    p.add_argument("--premise-id", **premise_kwargs)
    p.add_argument("--json", **json_kwargs)

    p = subparsers.add_parser(
        "feed-diagnostics",
        help="Nákupy offer health: OK / error / not visible / improvable (Fénix)")
    p.add_argument("--premise-id", **premise_kwargs)
    p.add_argument("--json", **json_kwargs)

    p = subparsers.add_parser(
        "nakupy-campaigns",
        help="Nákupy campaigns + bid multipliers (web/device/auction type) (Fénix)")
    p.add_argument("--premise-id", **premise_kwargs)
    p.add_argument("--json", **json_kwargs)

    p = subparsers.add_parser(
        "nakupy-stats",
        help="Nákupy statistics split by placement/device/auction type or category (Fénix)")
    p.add_argument("--premise-id", **premise_kwargs)
    p.add_argument("--date-from", help="Start date YYYY-MM-DD (default: 30 days ago)")
    p.add_argument("--date-to", help="End date YYYY-MM-DD (default: today)")
    p.add_argument("--split", metavar="DIMS",
                   help="Comma-separated split: deviceType,webType,productType,"
                        "conversionId (conversionId only from 2026-01-01)")
    p.add_argument("--by-category", dest="by_category", action="store_true",
                   help="Group by product category instead of --split dimensions")
    p.add_argument("--granularity", default="none",
                   choices=["none", "daily", "weekly", "monthly", "quarterly", "yearly"],
                   help="Split stats by period (default: none = whole window)")
    p.add_argument("--json", **json_kwargs)

    p = subparsers.add_parser(
        "shop-items",
        help="Nákupy feed items: pairing, per-item CPC, auction position (Fénix)")
    p.add_argument("--premise-id", **premise_kwargs)
    p.add_argument("--limit", type=int, default=None,
                   help="Items per request (default and max: 3000, "
                        "300 with --search-info, 50 with --product-detail)")
    p.add_argument("--all", action="store_true",
                   help="Page through the whole feed (default: first page only)")
    pairing = p.add_mutually_exclusive_group()
    pairing.add_argument("--unpaired", action="store_true",
                         help="Only items NOT paired to a product")
    pairing.add_argument("--paired", action="store_true",
                         help="Only items paired to a product")
    p.add_argument("--item-id", dest="item_id", metavar="IDS",
                   help="Comma-separated ITEM_IDs (max 100, or 50 with --product-detail)")
    p.add_argument("--product-detail", dest="product_detail", action="store_true",
                   help="Also load auction position + CPC needed to win (slower)")
    p.add_argument("--search-info", dest="search_info", action="store_true",
                   help="Also load max-CPC info for Zboží inzeráty (slower)")
    p.add_argument("--json", **json_kwargs)

    p = subparsers.add_parser(
        "nakupy-item-stats",
        help="Per-product Seznam Nákupy statistics: cost, conversions, PNO (Fénix)")
    p.add_argument("--premise-id", **premise_kwargs)
    p.add_argument("--date-from", help="Start date YYYY-MM-DD (default: 30 days back)")
    p.add_argument("--date-to", help="End date YYYY-MM-DD (default: today)")
    p.add_argument("--sort", choices=["cost", "value", "clicks", "conversions", "impressions"],
                   default="cost", help="Sort rows (default cost)")
    p.add_argument("--limit", type=int, default=30, help="Rows to show (default 30, 0 = all)")
    p.add_argument("--only-converting", action="store_true", help="Only items with a conversion")
    p.add_argument("--no-conversion-cost", type=float, metavar="KC",
                   help="Only items with zero conversions that cost at least KC — wasted spend")
    p.add_argument("--json", **json_kwargs)

    # --- Sklik campaigns via the Fénix REST API (same token, no premiseId) ---
    dry_run_kwargs: dict = {
        "dest": "dry_run", "action": "store_true",
        "help": "Validate only (API dryRun=true): nothing is created",
    }
    # The negative-keyword endpoints have no dryRun in the spec, so there the
    # flag only previews the request locally — see fenix_sklik._local_dry_run.
    local_dry_run_kwargs: dict = {
        "dest": "dry_run", "action": "store_true",
        "help": "Show the request and send NOTHING (local preview only — this "
                "endpoint has no server-side dryRun, so nothing is validated)",
    }
    fenix_match_choices = ["negative", "negativePhrase", "negativeExact", "negativeBroad"]

    p = subparsers.add_parser(
        "fenix-me", help="Who the Fénix token acts as + its scopes (Fénix)")
    p.add_argument("--json", **json_kwargs)

    p = subparsers.add_parser(
        "fenix-credit", help="Credit of the authorized user in CZK (Fénix)")
    p.add_argument("--json", **json_kwargs)

    p = subparsers.add_parser(
        "fenix-accounts",
        help="Accounts the token can access: IDs for --user-id, access level (Fénix)")
    p.add_argument("--json", **json_kwargs)

    p = subparsers.add_parser(
        "fenix-campaigns", help="List campaigns (Fénix; --json = raw payload, money in haléře)")
    p.add_argument("--status", choices=["active", "suspend"], help="Filter by status")
    _add_fenix_stats_args(p)
    p.add_argument("--json", **json_kwargs)

    p = subparsers.add_parser(
        "fenix-groups", help="List a campaign's ad groups (Fénix; --json money in haléře)")
    p.add_argument("--campaign-id", type=int, required=True, help="Campaign ID")
    _add_fenix_stats_args(p)
    p.add_argument("--json", **json_kwargs)

    p = subparsers.add_parser("fenix-ads", help="List a group's ads (Fénix)")
    p.add_argument("--campaign-id", type=int, required=True, help="Campaign ID")
    p.add_argument("--group-id", type=int, required=True, help="Group ID")
    _add_fenix_stats_args(p)
    p.add_argument("--json", **json_kwargs)

    p = subparsers.add_parser(
        "fenix-sitelinks-account", help="Sitelinks and callouts of the whole account, which DRAK cannot read (Fénix)")
    p.add_argument("--json", **json_kwargs)

    p = subparsers.add_parser(
        "fenix-sitelinks-account-set",
        help="Set the account-level sitelinks / callouts; shows BEFORE and AFTER (Fénix)")
    p.add_argument("--ids", help="New complete set, comma-separated IDs (REPLACES the current one)")
    p.add_argument("--add", help="IDs to add to the current set")
    p.add_argument("--remove", help="IDs to remove from the current set")
    p.add_argument("--clear", action="store_true", help="Remove every account-level sitelink and callout")
    p.add_argument("--confirm", action="store_true", help="Required for the real write")
    p.add_argument("--dry-run", action="store_true", help="Local preview: reads the current set, sends nothing")
    p.add_argument("--json", **json_kwargs)

    p = subparsers.add_parser(
        "fenix-negatives",
        help="List negative keywords — CAMPAIGN level too, which DRAK cannot (Fénix)")
    p.add_argument("--campaign-id", type=int, required=True, help="Campaign ID")
    p.add_argument("--group-id", type=int,
                   help="Group ID (omit for the campaign-level negatives)")
    p.add_argument("--network", choices=["fulltext", "context"],
                   help="Only this network (fulltext = search, context = content); default both")
    p.add_argument("--json", **json_kwargs)

    p = subparsers.add_parser(
        "fenix-campaign-create",
        help="Create campaign, PAUSED by default; --dry-run validates only (Fénix)")
    p.add_argument("--name", required=True, help="Campaign name")
    p.add_argument("--day-budget", type=float, required=True, help="Day budget in CZK")
    p.add_argument("--type", default="fulltext", choices=["fulltext", "context", "product"],
                   help="Campaign type (default: fulltext)")
    p.add_argument("--status", choices=["active", "suspend"],
                   help="Initial status (default: suspend — the campaign starts paused)")
    p.add_argument("--ad-selection", dest="ad_selection",
                   choices=["weighted", "random", "cpa", "cos"], help="Ad rotation")
    p.add_argument("--dry-run", **dry_run_kwargs)
    p.add_argument("--json", **json_kwargs)

    p = subparsers.add_parser(
        "fenix-group-create",
        help="Create ad group; --dry-run validates only (Fénix)")
    p.add_argument("--campaign-id", type=int, required=True, help="Campaign ID")
    p.add_argument("--name", required=True, help="Group name")
    p.add_argument("--cpc", type=float, help="Max CPC in CZK (--cpc or --cpm is required)")
    p.add_argument("--cpm", type=float, help="Max CPM in CZK")
    p.add_argument("--status", choices=["active", "suspend"],
                   help="Initial status (API default: active)")
    p.add_argument("--dry-run", **dry_run_kwargs)
    p.add_argument("--json", **json_kwargs)

    p = subparsers.add_parser(
        "fenix-ad-create",
        help="Create ETA ad (always created active); --dry-run validates only (Fénix)")
    p.add_argument("--campaign-id", type=int, required=True, help="Campaign ID")
    p.add_argument("--group-id", type=int, required=True, help="Group ID")
    p.add_argument("--headline1", required=True, help="Headline 1 (max 30 chars)")
    p.add_argument("--headline2", required=True, help="Headline 2 (max 30 chars)")
    p.add_argument("--headline3", help="Headline 3 (max 30 chars)")
    p.add_argument("--description1", "--description", dest="description1", required=True,
                   help="Description 1 / description (max 90 chars)")
    p.add_argument("--description2", help="Description 2 (max 90 chars)")
    p.add_argument("--final-url", required=True, help="Final URL")
    p.add_argument("--path1", help="Display path 1 (max 15 chars)")
    p.add_argument("--path2", help="Display path 2 (max 15 chars; needs --path1)")
    p.add_argument("--mobile-final-url", help="Mobile final URL")
    p.add_argument("--tracking-template", help="Tracking template")
    p.add_argument("--dry-run", **dry_run_kwargs)
    p.add_argument("--json", **json_kwargs)

    p = subparsers.add_parser(
        "fenix-negative-add",
        help="Add negative keyword at campaign or group level (Fénix)")
    p.add_argument("--campaign-id", type=int, required=True, help="Campaign ID")
    p.add_argument("--group-id", type=int,
                   help="Group ID (omit for a campaign-level negative)")
    p.add_argument("--name", required=True, help="Negative keyword text")
    p.add_argument("--match-type", default="negative", choices=fenix_match_choices,
                   help="Match type (default: negative = broad; negativeBroad is "
                        "accepted as its DRAK spelling)")
    p.add_argument("--network", choices=["fulltext", "context"],
                   help="Network to add to; omitted = server default by campaign type")
    p.add_argument("--dry-run", **local_dry_run_kwargs)
    p.add_argument("--json", **json_kwargs)

    p = subparsers.add_parser(
        "fenix-negative-remove",
        help="Permanently delete a negative keyword by text + match type (Fénix)")
    p.add_argument("--campaign-id", type=int, required=True, help="Campaign ID")
    p.add_argument("--group-id", type=int,
                   help="Group ID (omit for a campaign-level negative)")
    p.add_argument("--name", required=True, help="Negative keyword text")
    p.add_argument("--match-type", required=True, choices=fenix_match_choices,
                   help="Match type of the keyword to delete (negative = broad)")
    p.add_argument("--network", choices=["fulltext", "context"],
                   help="Delete only from this network; omitted = from BOTH networks")
    p.add_argument("--confirm", action="store_true", help="Required for deletion")
    p.add_argument("--dry-run", **local_dry_run_kwargs)
    p.add_argument("--json", **json_kwargs)

    update_dry_run_kwargs: dict = {
        "dest": "dry_run", "action": "store_true",
        "help": "Validate only (API dryRun=true): nothing is changed",
    }
    date_help = "YYYY-MM-DD; 'none' clears it"

    p = subparsers.add_parser(
        "fenix-campaign-update",
        help="Update campaign: status, budgets, start/end date, frequency cap, "
             "excluded URLs; --dry-run validates only (Fénix)")
    p.add_argument("--campaign-id", type=int, required=True, help="Campaign ID")
    p.add_argument("--type", choices=["fulltext", "context", "product", "simple", "smart",
                                      "video", "zbozi", "social", "audio"],
                   help="Campaign type (looked up when omitted; it cannot be changed)")
    p.add_argument("--name", help="New name")
    p.add_argument("--status", choices=["active", "suspend"], help="New status")
    p.add_argument("--day-budget", type=float, help="Day budget in CZK")
    p.add_argument("--total-budget", help="Total budget in CZK; 'none' removes the limit")
    p.add_argument("--start-date", help=f"Campaign start, {date_help}")
    p.add_argument("--end-date", help=f"Campaign end, {date_help}")
    p.add_argument("--capping-max", type=int,
                   help="Frequency cap: max impressions per user per --capping-period")
    p.add_argument("--capping-period", choices=["daily", "weekly", "monthly", "whole"],
                   help="Frequency cap period (whole = the campaign's whole run)")
    p.add_argument("--capping-min-delay", type=int,
                   help="Frequency cap: minimum delay between impressions")
    p.add_argument("--capping-min-delay-period", choices=["minute", "hour"],
                   help="Unit of --capping-min-delay")
    p.add_argument("--no-capping", action="store_true",
                   help="Remove the campaign-level frequency cap")
    p.add_argument("--excluded-urls", nargs="+", metavar="URL",
                   help="Websites to exclude (REPLACES the whole list)")
    p.add_argument("--no-excluded-urls", action="store_true",
                   help="Clear the excluded-websites list")
    p.add_argument("--add-excluded-urls", nargs="+", metavar="URL",
                   help="Add websites to the CURRENT excluded list (read first, duplicates skipped)")
    p.add_argument("--remove-excluded-urls", nargs="+", metavar="URL",
                   help="Remove websites from the current excluded list")
    p.add_argument("--dry-run", **update_dry_run_kwargs)
    p.add_argument("--json", **json_kwargs)

    p = subparsers.add_parser(
        "fenix-group-update",
        help="Update an ad group: name, status, max CPC/CPM, frequency cap; --dry-run validates only (Fénix)")
    p.add_argument("--campaign-id", type=int, required=True, help="Campaign ID")
    p.add_argument("--group-id", type=int, required=True, help="Group ID")
    p.add_argument("--name", help="New group name")
    p.add_argument("--status", choices=["active", "suspend"], help="Group status")
    p.add_argument("--cpc", type=float, help="Max CPC in CZK")
    p.add_argument("--cpm", type=float, help="Max CPM in CZK")
    p.add_argument("--capping-max", type=int,
                   help="Frequency cap: max impressions per user per --capping-period")
    p.add_argument("--capping-period", choices=["daily", "weekly", "monthly", "whole"],
                   help="Period of --capping-max")
    p.add_argument("--capping-min-delay", type=int,
                   help="Minimum delay between two impressions to one user")
    p.add_argument("--capping-min-delay-period", choices=["minute", "hour"],
                   help="Unit of --capping-min-delay")
    p.add_argument("--dry-run", **update_dry_run_kwargs)
    p.add_argument("--json", **json_kwargs)

    p = subparsers.add_parser(
        "fenix-ad-update",
        help="Update ads of one group, banners too: status, start/end date, "
             "name; --dry-run validates only (Fénix)")
    p.add_argument("--campaign-id", type=int, required=True, help="Campaign ID")
    p.add_argument("--group-id", type=int, required=True, help="Group ID")
    p.add_argument("--ad-id", type=int, nargs="+", required=True, metavar="ID",
                   help="One or more ad IDs from that group")
    p.add_argument("--type", choices=["eta", "smart", "banner", "combined", "branding",
                                      "dynamic_banner"],
                   help="Ad type of ALL listed ads (looked up when omitted)")
    p.add_argument("--status", choices=["active", "suspend"], help="New status")
    p.add_argument("--start-date", help=f"Ad start, {date_help}")
    p.add_argument("--end-date", help=f"Ad end, {date_help}")
    p.add_argument("--name", help="New name (banner and branding ads only)")
    p.add_argument("--dry-run", **update_dry_run_kwargs)
    p.add_argument("--json", **json_kwargs)

    parser.epilog = _build_epilog(subparsers)
    args = parser.parse_args()
    api.set_json_output(getattr(args, "json", False))
    api.set_account(getattr(args, "account", api.DEFAULT_ACCOUNT))
    # Fénix is a separate API with its own token; DRAK's config check would
    # reject a Fénix-only setup (and vice versa).
    if args.command in _FENIX_COMMANDS:
        fenix.set_user_id(getattr(args, "user_id", None))
        fenix.check_config()
    else:
        api.check_config()

    commands = {
        "account": cmd_account,
        "api-limits": cmd_api_limits,
        "pulse": cmd_pulse,
        "campaigns": cmd_campaigns,
        "campaign-create": cmd_campaign_create,
        "campaign-update": cmd_campaign_update,
        "campaign-remove": cmd_campaign_remove,
        "campaign-stats": cmd_campaign_stats,
        "change-check": cmd_change_check,
        "campaign-targeting": cmd_campaign_targeting,
        "groups": cmd_groups,
        "group-create": cmd_group_create,
        "group-update": cmd_group_update,
        "group-remove": cmd_group_remove,
        "group-stats": cmd_group_stats,
        "keywords": cmd_keywords,
        "keyword-create": cmd_keyword_create,
        "keyword-create-batch": cmd_keyword_create_batch,
        "keyword-update": cmd_keyword_update,
        "keyword-remove": cmd_keyword_remove,
        "keyword-stats": cmd_keyword_stats,
        "ads": cmd_ads,
        "ad-create": cmd_ad_create,
        "combined-create": cmd_combined_create,
        "ad-update": cmd_ad_update,
        "ad-replace": cmd_ad_replace,
        "ad-remove": cmd_ad_remove,
        "ad-stats": cmd_ad_stats,
        "negatives": cmd_negatives,
        "negative-add": cmd_negative_add,
        "negative-add-batch": cmd_negative_add_batch,
        "negative-remove": cmd_negative_remove,
        "suggest": cmd_suggest,
        "suggest-stats": cmd_suggest_stats,
        "search-queries": cmd_search_queries,
        "sitelinks": cmd_sitelinks,
        "sitelink-create": cmd_sitelink_create,
        "sitelink-remove": cmd_sitelink_remove,
        "conversions": cmd_conversions,
        "conversion-types": cmd_conversion_types,
        "conversion-create": cmd_conversion_create,
        "conversion-update": cmd_conversion_update,
        "conversion-remove": cmd_conversion_remove,
        "sem-status": cmd_sem_status,
        "sem-conversions": cmd_sem_conversions,
        "sem-conversion-create": cmd_sem_conversion_create,
        "sem-conversion-update": cmd_sem_conversion_update,
        "sem-conversion-remove": cmd_sem_conversion_remove,
        "retargeting": cmd_retargeting,
        "lookalikes": cmd_lookalikes,
        "retargeting-create": cmd_retargeting_create,
        "lookalike-create": cmd_lookalike_create,
        "retargeting-update": cmd_retargeting_update,
        "retargeting-remove": cmd_retargeting_remove,
        "banner-formats": cmd_banner_formats,
        "banners": cmd_banners,
        "banner-create": cmd_banner_create,
        "banner-download": cmd_banner_download,
        "banner-remove": cmd_banner_remove,
        "placements": cmd_placements,
        "placement-stats": cmd_placement_stats,
        "placement-create": cmd_placement_create,
        "placement-remove": cmd_placement_remove,
        "placement-update": cmd_placement_update,
        "campaign-restore": cmd_campaign_restore,
        "group-restore": cmd_group_restore,
        "keyword-restore": cmd_keyword_restore,
        "keyword-set": cmd_keyword_set,
        "ad-restore": cmd_ad_restore,
        "sitelink-update": cmd_sitelink_update,
        "sitelink-assign": cmd_sitelink_assign,
        "sitelinks-assigned": cmd_sitelinks_assigned,
        "callouts": cmd_callouts,
        "callout-create": cmd_callout_create,
        "callout-remove": cmd_callout_remove,
        "callout-assign": cmd_callout_assign,
        "callouts-assigned": cmd_callouts_assigned,
        "retargeting-attach": cmd_retargeting_attach,
        "retargeting-detach": cmd_retargeting_detach,
        "retargeting-emails": cmd_retargeting_emails,
        "retargeting-email-create": cmd_retargeting_email_create,
        "retargeting-email-update": cmd_retargeting_email_update,
        "retargeting-email-add": cmd_retargeting_email_add,
        "retargeting-email-remove-emails": cmd_retargeting_email_remove_emails,
        "retargeting-email-clear": cmd_retargeting_email_clear,
        "retargeting-email-terms": cmd_retargeting_email_terms,
        "lookalike-update": cmd_lookalike_update,
        "lookalike-remove": cmd_lookalike_remove,
        "lookalike-restore": cmd_lookalike_restore,
        "retargeting-attached-update": cmd_retargeting_attached_update,
        "retargeting-attached": cmd_retargeting_attached,
        "retargeting-exclude": cmd_retargeting_exclude,
        "retargeting-exclude-remove": cmd_retargeting_exclude_remove,
        "retargeting-excluded": cmd_retargeting_excluded,
        "retargeting-combinations": cmd_retargeting_combinations,
        "retargeting-combination-create": cmd_retargeting_combination_create,
        "retargeting-combination-update": cmd_retargeting_combination_update,
        "retargeting-combination-remove": cmd_retargeting_combination_remove,
        "retargeting-combination-attach": cmd_retargeting_combination_attach,
        "retargeting-combination-detach": cmd_retargeting_combination_detach,
        "retargeting-combinations-attached": cmd_retargeting_combinations_attached,
        "banner-update": cmd_banner_update,
        "banner-restore": cmd_banner_restore,
        "placements-excluded": cmd_placements_excluded,
        "placement-exclude": cmd_placement_exclude,
        "placement-exclude-remove": cmd_placement_exclude_remove,
        "placement-exclude-restore": cmd_placement_exclude_restore,
        "targeting-categories": cmd_targeting_categories,
        "targeting": cmd_targeting,
        "targeting-add": cmd_targeting_add,
        "targeting-exclude": cmd_targeting_exclude,
        "targeting-remove": cmd_targeting_remove,
        "targeting-restore": cmd_targeting_restore,
        "targeting-update": cmd_targeting_update,
        "budgets": cmd_budgets,
        "budget-create": cmd_budget_create,
        "budget-update": cmd_budget_update,
        "budget-remove": cmd_budget_remove,
        "budget-check": cmd_budget_check,
        "credit": cmd_credit,
        "regions": cmd_regions,
        "account-stats": cmd_account_stats,
        "retargeting-stats": cmd_retargeting_stats,
        "sitelink-stats": cmd_sitelink_stats,
        "autotagging": cmd_autotagging,
        "autotagging-update": cmd_autotagging_update,
        "feed-status": cmd_feed_status,
        "feed-diagnostics": cmd_feed_diagnostics,
        "nakupy-campaigns": cmd_nakupy_campaigns,
        "nakupy-stats": cmd_nakupy_stats,
        "shop-items": cmd_shop_items,
        "nakupy-item-stats": cmd_nakupy_item_stats,
        "fenix-me": cmd_fenix_me,
        "fenix-credit": cmd_fenix_credit,
        "fenix-accounts": cmd_fenix_accounts,
        "fenix-campaigns": cmd_fenix_campaigns,
        "fenix-groups": cmd_fenix_groups,
        "fenix-ads": cmd_fenix_ads,
        "fenix-negatives": cmd_fenix_negatives,
        "fenix-sitelinks-account": cmd_fenix_sitelinks_account,
        "fenix-sitelinks-account-set": cmd_fenix_sitelinks_account_set,
        "fenix-campaign-create": cmd_fenix_campaign_create,
        "fenix-group-create": cmd_fenix_group_create,
        "fenix-ad-create": cmd_fenix_ad_create,
        "fenix-negative-add": cmd_fenix_negative_add,
        "fenix-negative-remove": cmd_fenix_negative_remove,
        "fenix-campaign-update": cmd_fenix_campaign_update,
        "fenix-ad-update": cmd_fenix_ad_update,
        "fenix-group-update": cmd_fenix_group_update,
    }

    commands[args.command](args)
