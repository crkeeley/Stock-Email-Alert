"""
insider_tracker.py
Fetches SEC Form 4 filings (corporate insider trades) for watchlist stocks.
Uses the free SEC EDGAR APIs — no API key required.
"""
from __future__ import annotations

import json
import os
import time
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta
from typing import Any

import requests

HEADERS = {
    "User-Agent": "StockEmailAlert research@example.com",
    "Accept-Encoding": "gzip, deflate",
}

CIK_CACHE_FILE = os.path.join(os.path.dirname(__file__), "cik_cache.json")
_CIK_CACHE_MAX_AGE_DAYS = 7


# ── CIK map helpers ───────────────────────────────────────────────────────────

def _load_cik_map() -> dict[str, int]:
    """
    Return a dict of {TICKER: cik_int}.
    Loads from local cache if it exists and is < 7 days old;
    otherwise fetches from SEC EDGAR and saves the cache.
    """
    # Try cache first
    if os.path.exists(CIK_CACHE_FILE):
        try:
            mtime = datetime.fromtimestamp(os.path.getmtime(CIK_CACHE_FILE))
            if (datetime.now() - mtime).days < _CIK_CACHE_MAX_AGE_DAYS:
                with open(CIK_CACHE_FILE, "r", encoding="utf-8") as f:
                    return json.load(f)
        except Exception as exc:
            print(f"  [WARN] CIK cache read failed: {exc}")

    # Fetch from SEC
    try:
        r = requests.get(
            "https://www.sec.gov/files/company_tickers.json",
            headers=HEADERS,
            timeout=20,
        )
        r.raise_for_status()
        raw = r.json()
        # Format: {"0": {"cik_str": 320193, "ticker": "AAPL", "title": "..."}, ...}
        cik_map: dict[str, int] = {}
        for entry in raw.values():
            ticker = entry.get("ticker", "").upper()
            cik_int = entry.get("cik_str")
            if ticker and cik_int is not None:
                cik_map[ticker] = int(cik_int)

        # Save to cache
        try:
            with open(CIK_CACHE_FILE, "w", encoding="utf-8") as f:
                json.dump(cik_map, f)
        except Exception as exc:
            print(f"  [WARN] CIK cache write failed: {exc}")

        return cik_map

    except Exception as exc:
        print(f"  [WARN] CIK map fetch failed: {exc}")
        return {}


# ── Form 4 filing fetcher ─────────────────────────────────────────────────────

def _get_recent_form4_filings(cik: int, days: int = 14) -> list[dict]:
    """
    Fetch the submissions JSON for a company and return recent Form 4 filings
    within the last `days` days.
    Returns list of {accessionNumber, filingDate, primaryDocument}.
    """
    cutoff = (datetime.now() - timedelta(days=days)).date()
    try:
        url = f"https://data.sec.gov/submissions/CIK{cik:010d}.json"
        r = requests.get(url, headers=HEADERS, timeout=20)
        r.raise_for_status()
        data = r.json()
    except Exception as exc:
        print(f"  [WARN] Submissions fetch CIK {cik}: {exc}")
        return []

    try:
        recent = data.get("filings", {}).get("recent", {})
        forms = recent.get("form", [])
        dates = recent.get("filingDate", [])
        accessions = recent.get("accessionNumber", [])
        primary_docs = recent.get("primaryDocument", [])

        results: list[dict] = []
        for i, form in enumerate(forms):
            if form != "4":
                continue
            filing_date_str = dates[i] if i < len(dates) else ""
            try:
                filing_date = datetime.strptime(filing_date_str, "%Y-%m-%d").date()
            except ValueError:
                continue
            if filing_date < cutoff:
                continue

            accession_no = accessions[i] if i < len(accessions) else ""
            primary_doc = primary_docs[i] if i < len(primary_docs) else ""
            results.append({
                "accessionNumber": accession_no,
                "filingDate": filing_date_str,
                "primaryDocument": primary_doc,
            })

        return results

    except Exception as exc:
        print(f"  [WARN] Parsing submissions CIK {cik}: {exc}")
        return []


# ── Form 4 XML parser ─────────────────────────────────────────────────────────

def _parse_form4_xml(cik: int, accession_no: str, primary_doc: str) -> list[dict]:
    """
    Fetch and parse the Form 4 XML for a given filing.
    Returns list of individual transactions from the filing.
    """
    # Build the no-dashes version of the accession number for URL path
    accession_no_dashes = accession_no.replace("-", "")

    # Fetch the filing index page to find the actual XML file
    index_url = (
        f"https://www.sec.gov/Archives/edgar/data/{cik}/{accession_no_dashes}/"
    )
    xml_filename: str | None = None

    try:
        r = requests.get(index_url, headers=HEADERS, timeout=15)
        r.raise_for_status()
        # Look for a .xml file in the index — prefer files not named "full-submission"
        content = r.text
        import re
        xml_files = re.findall(r'href="([^"]+\.xml)"', content, re.IGNORECASE)
        for fname in xml_files:
            # Skip the full submission file
            if "full-submission" not in fname.lower() and "primary_doc" not in fname.lower():
                xml_filename = fname.split("/")[-1]
                break
        if not xml_filename and xml_files:
            xml_filename = xml_files[0].split("/")[-1]
    except Exception as exc:
        print(f"  [WARN] Filing index {accession_no}: {exc}")

    # Fall back to primary document if no XML found via index
    if not xml_filename:
        if primary_doc and primary_doc.endswith(".xml"):
            xml_filename = primary_doc
        else:
            # Try common default filename
            xml_filename = f"{accession_no_dashes}.xml"

    xml_url = (
        f"https://www.sec.gov/Archives/edgar/data/{cik}/{accession_no_dashes}/{xml_filename}"
    )

    try:
        r = requests.get(xml_url, headers=HEADERS, timeout=15)
        r.raise_for_status()
        root = ET.fromstring(r.content)
    except Exception as exc:
        print(f"  [WARN] Form4 XML fetch {xml_url}: {exc}")
        return []

    def _find_text(node: ET.Element, *tags: str) -> str:
        """Walk a chain of child tags and return the text of the last one, or ''."""
        current = node
        for tag in tags:
            found = current.find(tag)
            if found is None:
                return ""
            current = found
        return (current.text or "").strip()

    # ── Extract issuer / owner info ───────────────────────────────────────────
    issuer_symbol = _find_text(root, "issuer", "issuerTradingSymbol")
    owner_name = _find_text(root, "reportingOwner", "reportingOwnerId", "rptOwnerName")
    officer_title = _find_text(
        root, "reportingOwner", "reportingOwnerRelationship", "officerTitle"
    )
    is_director = _find_text(
        root, "reportingOwner", "reportingOwnerRelationship", "isDirector"
    )
    is_officer = _find_text(
        root, "reportingOwner", "reportingOwnerRelationship", "isOfficer"
    )

    title = officer_title or ("Director" if is_director == "1" else "Insider")

    transactions: list[dict] = []

    # ── Non-derivative transactions ───────────────────────────────────────────
    for tx_node in root.findall(".//nonDerivativeTransaction"):
        tx_code = _find_text(tx_node, "transactionCoding", "transactionCode")
        acquired_disposed = _find_text(
            tx_node, "transactionAmounts", "transactionAcquiredDisposedCode", "value"
        ) or _find_text(
            tx_node, "transactionAmounts", "transactionAcquiredDisposedCode"
        )

        # We only want open-market purchases (code P)
        if tx_code != "P":
            continue

        tx_date = _find_text(tx_node, "transactionDate", "value") or _find_text(
            tx_node, "transactionDate"
        )
        shares_str = _find_text(
            tx_node, "transactionAmounts", "transactionShares", "value"
        ) or _find_text(tx_node, "transactionAmounts", "transactionShares")
        price_str = _find_text(
            tx_node, "transactionAmounts", "transactionPricePerShare", "value"
        ) or _find_text(tx_node, "transactionAmounts", "transactionPricePerShare")

        try:
            shares = float(shares_str) if shares_str else 0.0
            price = float(price_str) if price_str else 0.0
        except ValueError:
            continue

        transactions.append({
            "issuer_symbol": issuer_symbol,
            "owner_name": owner_name,
            "officer_title": title,
            "transaction_date": tx_date,
            "transaction_code": tx_code,
            "shares": shares,
            "price_per_share": price,
        })

    return transactions


# ── Public API ────────────────────────────────────────────────────────────────

def get_corporate_insider_purchases(
    tickers: list[str],
    days: int = 14,
    min_value: float = 25000,
) -> list[dict]:
    """
    Fetch SEC Form 4 filings for watchlist tickers and return open-market
    purchases by corporate insiders worth at least `min_value` dollars,
    filed within the past `days` days.

    Returns list of dicts sorted by total_value descending.
    """
    try:
        cik_map = _load_cik_map()
    except Exception as exc:
        print(f"  [WARN] Could not load CIK map: {exc}")
        return []

    all_purchases: list[dict] = []

    for ticker in tickers:
        cik = cik_map.get(ticker.upper())
        if not cik:
            continue

        try:
            filings = _get_recent_form4_filings(cik, days=days)
        except Exception as exc:
            print(f"  [WARN] Form4 filings {ticker}: {exc}")
            time.sleep(0.5)
            continue

        for filing in filings:
            try:
                txs = _parse_form4_xml(
                    cik,
                    filing["accessionNumber"],
                    filing["primaryDocument"],
                )
            except Exception as exc:
                print(f"  [WARN] Parse Form4 {ticker} {filing['accessionNumber']}: {exc}")
                time.sleep(0.5)
                continue

            for tx in txs:
                if tx.get("transaction_code") != "P":
                    continue

                shares = tx.get("shares", 0.0)
                price = tx.get("price_per_share", 0.0)
                total_value = shares * price

                if total_value < min_value:
                    continue

                # Format total value as human-readable string
                if total_value >= 1e6:
                    total_value_fmt = f"${total_value/1e6:.1f}M"
                elif total_value >= 1e3:
                    total_value_fmt = f"${total_value/1e3:.0f}K"
                else:
                    total_value_fmt = f"${total_value:,.0f}"

                # Use issuer symbol from XML if available; else fall back to watchlist ticker
                symbol = tx.get("issuer_symbol") or ticker

                all_purchases.append({
                    "ticker": symbol.upper() if symbol else ticker,
                    "company": ticker,  # we don't fetch company name here to avoid extra API calls
                    "insider_name": tx.get("owner_name", "Unknown"),
                    "title": tx.get("officer_title", "Insider"),
                    "transaction_date": tx.get("transaction_date", filing["filingDate"]),
                    "shares": int(shares),
                    "price_per_share": round(price, 2),
                    "total_value": round(total_value, 2),
                    "total_value_fmt": total_value_fmt,
                })

            time.sleep(0.5)

    all_purchases.sort(key=lambda x: x["total_value"], reverse=True)
    return all_purchases
