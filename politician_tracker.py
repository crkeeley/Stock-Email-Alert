"""
politician_tracker.py
Monitors Congressional stock trade disclosures (STOCK Act) via free public APIs:
  - House: housestockwatcher.com
  - Senate: senatestockwatcher.com

Trades are disclosed within 45 days of the transaction date.
This module checks for NEW large purchases since the last run and returns them.
"""
from __future__ import annotations

import json
import os
from datetime import datetime, timedelta
from typing import Any

import requests

from config import POLITICIAN_CHECK_DAYS, POLITICIAN_MIN_AMOUNT_KEY

# ── APIs (no key needed) ──────────────────────────────────────────────────────
HOUSE_URL = "https://house-stock-watcher-data.s3-us-west-2.amazonaws.com/data/all_transactions.json"
SENATE_URL = "https://senate-stock-watcher-data.s3-us-west-2.amazonaws.com/aggregate/all_transactions.json"

# File that persists trade IDs we've already alerted on
SEEN_FILE = os.path.join(os.path.dirname(__file__), "seen_trades.json")

# Disclosure amount range → minimum dollar value of that range
AMOUNT_MINIMUMS: dict[str, int] = {
    "$1,001 - $15,000":       1_001,
    "$15,001 - $50,000":     15_001,
    "$50,001 - $100,000":    50_001,
    "$100,001 - $250,000":  100_001,
    "$250,001 - $500,000":  250_001,
    "$500,001 - $1,000,000": 500_001,
    "over $1,000,000":     1_000_001,
    "Over $1,000,000":     1_000_001,
}

# Pretty labels for the email
AMOUNT_LABELS: dict[str, str] = {
    "$1,001 - $15,000":      "$1K – $15K",
    "$15,001 - $50,000":     "$15K – $50K",
    "$50,001 - $100,000":    "$50K – $100K",
    "$100,001 - $250,000":   "$100K – $250K",
    "$250,001 - $500,000":   "$250K – $500K",
    "$500,001 - $1,000,000": "$500K – $1M",
    "over $1,000,000":       "Over $1M",
    "Over $1,000,000":       "Over $1M",
}


# ── Seen-trades persistence ───────────────────────────────────────────────────

def _load_seen() -> set[str]:
    if not os.path.exists(SEEN_FILE):
        return set()
    try:
        with open(SEEN_FILE, "r") as f:
            return set(json.load(f))
    except Exception:
        return set()


def _save_seen(ids: set[str]) -> None:
    with open(SEEN_FILE, "w") as f:
        json.dump(list(ids), f, indent=2)


def _trade_id(trade: dict) -> str:
    """Create a stable unique ID for a trade to detect duplicates."""
    return "|".join([
        trade.get("politician", ""),
        trade.get("ticker", ""),
        trade.get("transaction_date", ""),
        trade.get("amount_raw", ""),
        trade.get("chamber", ""),
    ])


# ── Fetch & parse ─────────────────────────────────────────────────────────────

def _parse_date(date_str: str) -> datetime | None:
    for fmt in ("%Y-%m-%d", "%m/%d/%Y", "%Y/%m/%d"):
        try:
            return datetime.strptime(date_str.strip(), fmt)
        except ValueError:
            pass
    return None


def _fetch_house() -> list[dict]:
    try:
        r = requests.get(HOUSE_URL, timeout=20)
        r.raise_for_status()
        return r.json()
    except Exception as exc:
        print(f"  [WARN] House trades fetch: {exc}")
        return []


def _fetch_senate() -> list[dict]:
    try:
        r = requests.get(SENATE_URL, timeout=20)
        r.raise_for_status()
        return r.json()
    except Exception as exc:
        print(f"  [WARN] Senate trades fetch: {exc}")
        return []


def _normalize_house(raw: dict) -> dict | None:
    """Normalize a House disclosure record into a standard trade dict."""
    tx_type = (raw.get("type") or "").lower()
    if "purchase" not in tx_type:
        return None

    ticker = (raw.get("ticker") or "").strip().upper()
    # Skip non-equity entries (options, funds with no ticker, etc.)
    if not ticker or ticker in ("--", "N/A", ""):
        return None

    amount_raw = raw.get("amount", "")
    min_val = AMOUNT_MINIMUMS.get(amount_raw, 0)

    return {
        "chamber": "House",
        "politician": raw.get("representative", "Unknown"),
        "party": raw.get("party", ""),
        "state": raw.get("district", "")[:2] if raw.get("district") else "",
        "ticker": ticker,
        "asset_description": raw.get("asset_description", ""),
        "transaction_date": raw.get("transaction_date", ""),
        "disclosure_date": raw.get("disclosure_date", ""),
        "amount_raw": amount_raw,
        "amount_label": AMOUNT_LABELS.get(amount_raw, amount_raw),
        "amount_min": min_val,
        "tx_type": "Purchase",
        "link": raw.get("link", ""),
    }


def _normalize_senate(raw: dict) -> dict | None:
    """Normalize a Senate disclosure record."""
    tx_type = (raw.get("type") or "").lower()
    if "purchase" not in tx_type:
        return None

    ticker = (raw.get("ticker") or "").strip().upper()
    if not ticker or ticker in ("--", "N/A", ""):
        return None

    amount_raw = raw.get("amount", "")
    min_val = AMOUNT_MINIMUMS.get(amount_raw, 0)

    return {
        "chamber": "Senate",
        "politician": raw.get("senator", raw.get("name", "Unknown")),
        "party": raw.get("party", ""),
        "state": raw.get("state", ""),
        "ticker": ticker,
        "asset_description": raw.get("asset_description", raw.get("asset_name", "")),
        "transaction_date": raw.get("transaction_date", raw.get("date", "")),
        "disclosure_date": raw.get("disclosure_date", ""),
        "amount_raw": amount_raw,
        "amount_label": AMOUNT_LABELS.get(amount_raw, amount_raw),
        "amount_min": min_val,
        "tx_type": "Purchase",
        "link": raw.get("link", ""),
    }


# ── Main public function ──────────────────────────────────────────────────────

def get_new_significant_purchases() -> list[dict[str, Any]]:
    """
    Returns a list of NEW significant politician stock purchases not yet alerted on.
    'Significant' = amount_min >= POLITICIAN_MIN_AMOUNT_KEY (from config).
    'New' = trade_id not in seen_trades.json AND transaction within POLITICIAN_CHECK_DAYS days.
    """
    from config import POLITICIAN_MIN_AMOUNT, POLITICIAN_CHECK_DAYS  # avoid circular import at module level

    seen = _load_seen()
    cutoff = datetime.now() - timedelta(days=POLITICIAN_CHECK_DAYS)

    print("  Fetching House disclosures...")
    house_raw = _fetch_house()
    print("  Fetching Senate disclosures...")
    senate_raw = _fetch_senate()

    all_trades: list[dict] = []

    for raw in house_raw:
        trade = _normalize_house(raw)
        if trade:
            all_trades.append(trade)

    for raw in senate_raw:
        trade = _normalize_senate(raw)
        if trade:
            all_trades.append(trade)

    # Filter: significant amount + recent date + not yet seen
    new_significant: list[dict] = []
    new_ids: set[str] = set()

    for trade in all_trades:
        if trade["amount_min"] < POLITICIAN_MIN_AMOUNT:
            continue

        tx_date = _parse_date(trade["transaction_date"])
        if tx_date and tx_date < cutoff:
            continue

        tid = _trade_id(trade)
        if tid in seen:
            continue

        new_significant.append(trade)
        new_ids.add(tid)

    # Sort by amount descending, then by date descending
    new_significant.sort(key=lambda t: (-t["amount_min"], t["transaction_date"]), reverse=False)

    # Persist so we don't re-alert
    if new_ids:
        _save_seen(seen | new_ids)

    print(f"  Found {len(new_significant)} new significant purchase(s) "
          f"(threshold: ${POLITICIAN_MIN_AMOUNT:,})")
    return new_significant


def check_for_alerts() -> list[dict[str, Any]]:
    """Convenience wrapper — returns new trades or empty list."""
    try:
        return get_new_significant_purchases()
    except Exception as exc:
        print(f"  [ERROR] Politician tracker: {exc}")
        return []
