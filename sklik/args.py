"""Parsing of flags shared by several commands."""
from __future__ import annotations

import argparse

from sklik.api import _fail_msg
from sklik.formatting import _czk_to_halere


def _parse_ids(value: str | None, flag: str) -> list[int]:
    """`"1,2"` → `[1, 2]`; an empty or non-numeric value fails, an absent flag is `[]`."""
    if value is None:
        return []
    try:
        ids = [int(x) for x in value.split(",") if x.strip()]
    except ValueError:
        _fail_msg(f"{flag} must be comma-separated IDs, got '{value}'.")
    if not ids:
        _fail_msg(f"{flag} is empty.")
    return ids


def _add_bid_args(p: argparse.ArgumentParser) -> None:
    """CPC / CPM / status flags of the `*-update` commands read by `_bid_fields`."""
    p.add_argument("--cpc", type=float, help="Max CPC in CZK")
    p.add_argument("--default-cpc", action="store_true", help="Use the group's default CPC")
    p.add_argument("--cpm", type=float, help="Max CPM in CZK")
    p.add_argument("--default-cpm", action="store_true", help="Use the group's default CPM")
    p.add_argument("--status", choices=["active", "suspend"], help="Status")


def _bid_fields(args: argparse.Namespace) -> dict:
    """cpc / cpt / status of a DRAK `*.update` item.

    CZK → haléře; `--default-cpc` / `--default-cpm` send null, which the API
    documents as "use the group default"."""
    item: dict = {}
    for flag, field in (("cpc", "cpc"), ("cpm", "cpt")):
        value, default = getattr(args, flag, None), getattr(args, f"default_{flag}", False)
        if value is not None and default:
            _fail_msg(f"--{flag} and --default-{flag} exclude each other.")
        if value is not None:
            item[field] = _czk_to_halere(value)
        elif default:
            item[field] = None
    if getattr(args, "status", None):
        item["status"] = args.status
    if not item:
        _fail_msg("Nothing to change — give --cpc / --default-cpc, --cpm / --default-cpm or --status.")
    return item
