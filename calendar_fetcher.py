"""
calendar_fetcher.py
Fetches earnings calendars, pre-market movers, and economic calendar events.
"""
from __future__ import annotations

import time
from datetime import datetime, timedelta
from typing import Any

import yfinance as yf


# ── Earnings Calendar ─────────────────────────────────────────────────────────

def get_earnings_calendar(tickers: list[str]) -> list[dict]:
    """
    For each ticker in the watchlist, fetch upcoming earnings dates from yfinance.
    Returns list of dicts for earnings happening in the next 21 days, sorted by days_until.
    """
    results: list[dict] = []
    now = datetime.now()
    cutoff = now + timedelta(days=21)

    for ticker in tickers:
        try:
            t = yf.Ticker(ticker)
            info = t.info or {}
            company = info.get("longName") or ticker

            calendar = t.calendar
            if not calendar:
                time.sleep(0.2)
                continue

            # yfinance can return a dict or a DataFrame depending on version
            if hasattr(calendar, "to_dict"):
                # It's a DataFrame — transpose so columns become keys
                cal_dict = calendar.T.to_dict().get(0, {}) if not calendar.empty else {}
            elif isinstance(calendar, dict):
                cal_dict = calendar
            else:
                time.sleep(0.2)
                continue

            earnings_date_raw = cal_dict.get("Earnings Date")
            if earnings_date_raw is None:
                time.sleep(0.2)
                continue

            # May be a list (range) or a single value
            if isinstance(earnings_date_raw, list):
                earnings_date_raw = earnings_date_raw[0] if earnings_date_raw else None

            if earnings_date_raw is None:
                time.sleep(0.2)
                continue

            # Normalise to a datetime
            if isinstance(earnings_date_raw, datetime):
                earnings_dt = earnings_date_raw
            else:
                try:
                    # pandas Timestamp or similar
                    earnings_dt = earnings_date_raw.to_pydatetime()
                except AttributeError:
                    try:
                        earnings_dt = datetime.fromisoformat(str(earnings_date_raw))
                    except Exception:
                        time.sleep(0.2)
                        continue

            # Remove timezone info for comparison
            if earnings_dt.tzinfo is not None:
                earnings_dt = earnings_dt.replace(tzinfo=None)

            if earnings_dt < now or earnings_dt > cutoff:
                time.sleep(0.2)
                continue

            days_until = (earnings_dt - now).days

            eps_estimate = cal_dict.get("Earnings Average")
            revenue_estimate = cal_dict.get("Revenue Average")

            # Format revenue estimate
            if revenue_estimate is not None:
                try:
                    rev_val = float(revenue_estimate)
                    if rev_val >= 1e9:
                        revenue_fmt = f"${rev_val/1e9:.2f}B"
                    elif rev_val >= 1e6:
                        revenue_fmt = f"${rev_val/1e6:.2f}M"
                    else:
                        revenue_fmt = f"${rev_val:,.0f}"
                except (TypeError, ValueError):
                    revenue_fmt = str(revenue_estimate)
            else:
                revenue_fmt = "N/A"

            # Format EPS estimate
            if eps_estimate is not None:
                try:
                    eps_fmt = f"${float(eps_estimate):.2f}"
                except (TypeError, ValueError):
                    eps_fmt = str(eps_estimate)
            else:
                eps_fmt = "N/A"

            results.append({
                "ticker": ticker,
                "company": company,
                "earnings_date": earnings_dt.strftime("%b %d, %Y"),
                "eps_estimate": eps_fmt,
                "revenue_estimate": revenue_fmt,
                "days_until": days_until,
            })

        except Exception as exc:
            print(f"  [WARN] Earnings calendar {ticker}: {exc}")

        time.sleep(0.2)

    results.sort(key=lambda x: x["days_until"])
    return results


# ── Pre-market Movers ─────────────────────────────────────────────────────────

def get_premarket_movers(tickers: list[str]) -> list[dict]:
    """
    For each ticker, fetch pre-market price/change data from yfinance.info.
    Returns stocks with abs(preMarketChangePercent) >= 1.0, sorted by abs(change_pct) descending.
    If pre-market data is unavailable, returns an empty list gracefully.
    """
    results: list[dict] = []

    for ticker in tickers:
        try:
            t = yf.Ticker(ticker)
            info = t.info or {}

            pre_price = info.get("preMarketPrice")
            pre_change = info.get("preMarketChange")
            pre_change_pct = info.get("preMarketChangePercent")

            if pre_price is None or pre_change_pct is None:
                time.sleep(0.2)
                continue

            try:
                pct = float(pre_change_pct)
                # yfinance sometimes returns decimal (0.015) instead of percentage (1.5)
                # If the absolute value is very small (<0.10), assume it's decimal form
                if abs(pct) < 0.10:
                    pct = pct * 100
            except (TypeError, ValueError):
                time.sleep(0.2)
                continue

            if abs(pct) < 1.0:
                time.sleep(0.2)
                continue

            regular_close = info.get("regularMarketPreviousClose") or info.get("previousClose")
            company = info.get("longName") or ticker

            try:
                change_abs = float(pre_change) if pre_change is not None else 0.0
            except (TypeError, ValueError):
                change_abs = 0.0

            results.append({
                "ticker": ticker,
                "company": company,
                "regular_close": round(float(regular_close), 2) if regular_close else None,
                "premarket_price": round(float(pre_price), 2),
                "change_pct": round(pct, 2),
                "change_abs": round(change_abs, 2),
            })

        except Exception as exc:
            print(f"  [WARN] Pre-market {ticker}: {exc}")

        time.sleep(0.2)

    results.sort(key=lambda x: abs(x["change_pct"]), reverse=True)
    return results


# ── Economic Calendar ─────────────────────────────────────────────────────────

def _first_friday_of_month(year: int, month: int) -> datetime:
    """Return the first Friday of the given month/year."""
    d = datetime(year, month, 1)
    # weekday(): Monday=0 ... Friday=4
    days_until_friday = (4 - d.weekday()) % 7
    return d + timedelta(days=days_until_friday)


def _nth_weekday_of_month(year: int, month: int, weekday: int, n: int) -> datetime:
    """Return the nth occurrence of weekday (Mon=0...Sun=6) in the given month/year."""
    d = datetime(year, month, 1)
    days_until = (weekday - d.weekday()) % 7
    first_occurrence = d + timedelta(days=days_until)
    return first_occurrence + timedelta(weeks=n - 1)


def _last_friday_of_month(year: int, month: int) -> datetime:
    """Return the last Friday of the given month/year."""
    # Start from the first day of the next month and go back
    if month == 12:
        next_month = datetime(year + 1, 1, 1)
    else:
        next_month = datetime(year, month + 1, 1)
    d = next_month - timedelta(days=1)
    # Go back to most recent Friday
    days_back = (d.weekday() - 4) % 7
    return d - timedelta(days=days_back)


def get_economic_calendar() -> list[dict]:
    """
    Returns hardcoded 2025/2026 FOMC meeting dates and key monthly economic events
    that fall within the next 14 days from today.
    """
    now = datetime.now()
    cutoff = now + timedelta(days=14)
    results: list[dict] = []

    # ── FOMC meeting end dates (2025) ─────────────────────────────────────────
    fomc_dates_2025 = [
        (2025, 1, 29),
        (2025, 3, 19),
        (2025, 5, 7),
        (2025, 6, 18),
        (2025, 7, 30),
        (2025, 9, 17),
        (2025, 10, 29),
        (2025, 12, 10),
    ]

    # ── FOMC meeting end dates (2026 — approximate, based on typical schedule) ─
    fomc_dates_2026 = [
        (2026, 1, 28),
        (2026, 3, 18),
        (2026, 5, 6),
        (2026, 6, 17),
        (2026, 7, 29),
        (2026, 9, 16),
        (2026, 10, 28),
        (2026, 12, 9),
    ]

    all_fomc_dates = fomc_dates_2025 + fomc_dates_2026

    for yr, mo, day in all_fomc_dates:
        try:
            event_dt = datetime(yr, mo, day)
            days_until = (event_dt - now).days
            if 0 <= days_until <= 14:
                results.append({
                    "event": "FOMC Meeting Decision",
                    "date": event_dt.strftime("%b %d, %Y"),
                    "days_until": days_until,
                    "importance": "HIGH",
                    "description": "Federal Reserve interest rate decision and policy statement.",
                })
        except Exception:
            pass

    # ── Monthly recurring events ───────────────────────────────────────────────
    # Check the current month and the next two months to catch events near the window boundary
    months_to_check: list[tuple[int, int]] = []
    for offset in range(3):
        mo = now.month + offset
        yr = now.year
        while mo > 12:
            mo -= 12
            yr += 1
        months_to_check.append((yr, mo))

    for yr, mo in months_to_check:
        try:
            # Jobs Report (NFP) — first Friday of month
            nfp_dt = _first_friday_of_month(yr, mo)
            days_until = (nfp_dt - now).days
            if 0 <= days_until <= 14:
                results.append({
                    "event": "Jobs Report (NFP)",
                    "date": nfp_dt.strftime("%b %d, %Y"),
                    "days_until": days_until,
                    "importance": "HIGH",
                    "description": "Bureau of Labor Statistics nonfarm payrolls and unemployment rate.",
                })
        except Exception:
            pass

        try:
            # CPI Release — typically 2nd week, Wednesday of 2nd full week
            # Approximate: 2nd Wednesday of month
            cpi_dt = _nth_weekday_of_month(yr, mo, 2, 2)  # 2nd Wednesday
            days_until = (cpi_dt - now).days
            if 0 <= days_until <= 14:
                results.append({
                    "event": "CPI Inflation Release",
                    "date": cpi_dt.strftime("%b %d, %Y"),
                    "days_until": days_until,
                    "importance": "HIGH",
                    "description": "Bureau of Labor Statistics Consumer Price Index — key inflation gauge.",
                })
        except Exception:
            pass

        try:
            # Retail Sales — typically 2nd week, Wednesday or Thursday
            # Approximate: 3rd Wednesday of month (often released mid-month)
            retail_dt = _nth_weekday_of_month(yr, mo, 2, 3)  # 3rd Wednesday
            days_until = (retail_dt - now).days
            if 0 <= days_until <= 14:
                results.append({
                    "event": "Retail Sales Report",
                    "date": retail_dt.strftime("%b %d, %Y"),
                    "days_until": days_until,
                    "importance": "MEDIUM",
                    "description": "Monthly retail and food services sales — key consumer spending indicator.",
                })
        except Exception:
            pass

        try:
            # PCE Inflation — last Friday of month
            pce_dt = _last_friday_of_month(yr, mo)
            days_until = (pce_dt - now).days
            if 0 <= days_until <= 14:
                results.append({
                    "event": "PCE Inflation Report",
                    "date": pce_dt.strftime("%b %d, %Y"),
                    "days_until": days_until,
                    "importance": "HIGH",
                    "description": "Personal Consumption Expenditures price index — the Fed's preferred inflation measure.",
                })
        except Exception:
            pass

    # Deduplicate by event name + date (in case month boundaries overlap)
    seen: set[str] = set()
    unique_results: list[dict] = []
    for item in results:
        key = f"{item['event']}|{item['date']}"
        if key not in seen:
            seen.add(key)
            unique_results.append(item)

    unique_results.sort(key=lambda x: x["days_until"])
    return unique_results
