"""Pure formatting helpers: CZK/haléře conversion and JSON output."""
from __future__ import annotations

import argparse
import json

# ---------------------------------------------------------------------------
# Price conversion helpers
# ---------------------------------------------------------------------------


def _czk_to_halere(czk: float) -> int:
    """Convert CZK to halere."""
    return int(round(czk * 100))


def _halere_to_czk(halere: int | None) -> float | None:
    """Convert halere to CZK."""
    if halere is None:
        return None
    return halere / 100.0


def _format_money(halere: int | None) -> str:
    """Format halere as CZK string."""
    if halere is None:
        return "—"
    return f"{halere / 100:.2f} Kč"


def _output_json(data: object) -> None:
    print(json.dumps(data, indent=2, ensure_ascii=False, default=str))


def _convert_stats_to_czk(stats: list[dict]) -> list[dict]:
    """Convert money fields in stats from halere to CZK.

    conversionValue is NOT here: the API returns it in plain CZK (it's the
    value the conversion code sends), unlike the other money columns —
    verified live against the API's own pno column, see docs/api-notes.md.
    """
    money_fields = ["avgCpc", "totalMoney", "clickMoney", "impressionMoney", "avgCpt"]
    result = []
    for s in stats:
        s2 = dict(s)
        for f in money_fields:
            if f in s2 and s2[f] is not None:
                s2[f] = round(s2[f] / 100, 2)
        result.append(s2)
    return result


def _format_stat_date(stat: dict, granularity: str = "total") -> str:
    """Row prefix with the period start date; empty for `total` granularity.

    Every stats row carries a `date` (API format `20260810`), but on `total`
    it's just the window's first day while the numbers are the whole-window
    sum — printing it there would label an aggregate as a single day. Only
    split granularities get the prefix, where it's what tells rows apart.
    """
    if granularity == "total":
        return ""
    raw = stat.get("date")
    if raw is None:
        return ""
    d = str(raw)[:8]
    return f"{d[:4]}-{d[4:6]}-{d[6:8]}  " if len(d) == 8 else f"{d}  "


def _format_share(value: float | None) -> str:
    """Format an API ratio (0–1) as a percentage string.

    The API returns ctr / winRate / exhaustedBudgetShare as fractions, not
    percentages — printing them raw understates them 100×.
    """
    if value is None:
        return "—"
    return f"{value * 100:.2f}%"


def _report_stats_to_czk(report: list[dict]) -> list[dict]:
    """Report rows for `--json`: money in `stats` in CZK."""
    return [{**r, "stats": _convert_stats_to_czk(r["stats"])} if "stats" in r else r for r in report]


def _stats_line(s: dict, granularity: str = "total") -> str:
    """One human-readable stats row (raw report values), the same for every `*-stats` command.

    Columns the entity's report does not have are left out."""
    parts = [f"Clicks: {s.get('clicks', 0)}", f"Impr: {s.get('impressions', 0)}",
             f"CTR: {_format_share(s.get('ctr'))}"]
    if "avgCpc" in s:
        parts.append(f"Avg CPC: {_format_money(s['avgCpc'])}")
    parts += [f"Cost: {_format_money(s.get('totalMoney'))}", f"Conv: {s.get('conversions', 0)}"]
    if "conversionValue" in s:
        parts.append(f"Value: {s['conversionValue'] or 0:.2f} Kč")  # already CZK, unlike the cost
    if s.get("winRate") is not None:
        parts.append(f"Win rate: {_format_share(s['winRate'])}")
    return _format_stat_date(s, granularity) + "  ".join(parts)


def _report_bid_update(args: argparse.Namespace, label: str, item: dict, data: dict) -> None:
    """Shared output of the CPC / CPM / status updates (`sklik.args._bid_fields`)."""
    if args.json:
        _output_json({"updated": True, "count": data.get("count"), "sent": item})
        return
    shown = {k: (_halere_to_czk(v) if k in ("cpc", "cpt") and v is not None else v)
             for k, v in item.items() if k not in ("id", "listId", "groupId")
             and not k.endswith("Id")}
    print(f"{label} updated: " + ", ".join(
        f"{'cpm' if k == 'cpt' else k}={'group default' if v is None else v}" for k, v in shown.items()))
