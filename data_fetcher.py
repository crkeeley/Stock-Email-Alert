"""
data_fetcher.py
Pulls market data from yfinance (free), CoinGecko (free), and NewsAPI.
"""
from __future__ import annotations

import time
from datetime import datetime, timedelta
from typing import Any

import pandas as pd
import requests
import yfinance as yf

from config import CRYPTO_LIST, MARKET_INDICES, NEWS_API_KEY, WATCHLIST_STOCKS
from calendar_fetcher import get_earnings_calendar, get_premarket_movers, get_economic_calendar
from insider_tracker import get_corporate_insider_purchases
from podcast_fetcher import get_latest_podcast_episodes


# ── Helpers ───────────────────────────────────────────────────────────────────

def _rsi(prices: pd.Series, period: int = 14) -> float | None:
    """Calculate the 14-period RSI for a price series."""
    if len(prices) < period + 1:
        return None
    delta = prices.diff().dropna()
    gain = delta.clip(lower=0).rolling(period).mean()
    loss = (-delta.clip(upper=0)).rolling(period).mean()
    rs = gain / loss.replace(0, float("nan"))
    rsi = 100 - (100 / (1 + rs))
    return round(float(rsi.iloc[-1]), 1)


def _fmt_mcap(val: int | None) -> str:
    if val is None:
        return "N/A"
    if val >= 1e12:
        return f"${val/1e12:.2f}T"
    if val >= 1e9:
        return f"${val/1e9:.2f}B"
    if val >= 1e6:
        return f"${val/1e6:.2f}M"
    return f"${val:,}"


# ── Stocks ────────────────────────────────────────────────────────────────────

def get_stock_data(tickers: list[str] | None = None) -> dict[str, Any]:
    """Return a dict of ticker → metrics for the watchlist."""
    tickers = tickers or WATCHLIST_STOCKS
    stocks: dict[str, Any] = {}

    for ticker in tickers:
        try:
            t = yf.Ticker(ticker)
            info = t.info or {}

            hist_5d = t.history(period="5d")
            if hist_5d.empty:
                continue

            hist_1y = t.history(period="1y")

            current = float(hist_5d["Close"].iloc[-1])
            prev = float(hist_5d["Close"].iloc[-2]) if len(hist_5d) > 1 else current
            change_pct = round((current - prev) / prev * 100, 2)
            change_abs = round(current - prev, 2)

            avg_vol = info.get("averageVolume") or 1
            today_vol = int(hist_5d["Volume"].iloc[-1])
            vol_ratio = round(today_vol / avg_vol, 2) if avg_vol else None

            stocks[ticker] = {
                "name": info.get("longName") or ticker,
                "ticker": ticker,
                "price": round(current, 2),
                "change_pct": change_pct,
                "change_abs": change_abs,
                "volume": today_vol,
                "volume_ratio": vol_ratio,  # >1.5 = unusual volume
                "market_cap": _fmt_mcap(info.get("marketCap")),
                "pe_ratio": info.get("trailingPE"),
                "forward_pe": info.get("forwardPE"),
                "week_52_high": info.get("fiftyTwoWeekHigh"),
                "week_52_low": info.get("fiftyTwoWeekLow"),
                "rsi": _rsi(hist_1y["Close"]) if not hist_1y.empty else None,
                "sector": info.get("sector", "Unknown"),
                "industry": info.get("industry", "Unknown"),
                "short_float_pct": info.get("shortPercentOfFloat"),
                "analyst_target": info.get("targetMeanPrice"),
                "recommendation": info.get("recommendationKey", "").replace("_", " ").title(),
                "description": (info.get("longBusinessSummary") or "")[:200],
            }

            time.sleep(0.3)  # be polite to yfinance

        except Exception as exc:
            print(f"  [WARN] Stock {ticker}: {exc}")

    return stocks


def get_market_indices() -> dict[str, Any]:
    """Return current values and daily change for major indices."""
    indices: dict[str, Any] = {}

    for symbol, name in MARKET_INDICES.items():
        try:
            t = yf.Ticker(symbol)
            hist = t.history(period="5d")
            if hist.empty:
                continue
            current = float(hist["Close"].iloc[-1])
            prev = float(hist["Close"].iloc[-2]) if len(hist) > 1 else current
            indices[symbol] = {
                "name": name,
                "value": round(current, 2),
                "change_pct": round((current - prev) / prev * 100, 2),
                "change_abs": round(current - prev, 2),
            }
            time.sleep(0.2)
        except Exception as exc:
            print(f"  [WARN] Index {symbol}: {exc}")

    return indices


# ── Crypto ────────────────────────────────────────────────────────────────────

def get_crypto_data(coins: list[str] | None = None) -> dict[str, Any]:
    """Fetch crypto data from CoinGecko public API (no key required)."""
    coins = coins or CRYPTO_LIST
    try:
        url = "https://api.coingecko.com/api/v3/coins/markets"
        params = {
            "vs_currency": "usd",
            "ids": ",".join(coins),
            "order": "market_cap_desc",
            "sparkline": "false",
            "price_change_percentage": "24h,7d",
        }
        r = requests.get(url, params=params, timeout=15)
        r.raise_for_status()
        data = r.json()

        crypto: dict[str, Any] = {}
        for coin in data:
            crypto[coin["id"]] = {
                "name": coin["name"],
                "symbol": coin["symbol"].upper(),
                "price": coin["current_price"],
                "change_24h": round(coin.get("price_change_percentage_24h") or 0, 2),
                "change_7d": round(
                    (coin.get("price_change_percentage_7d_in_currency") or 0), 2
                ),
                "market_cap": _fmt_mcap(coin.get("market_cap")),
                "volume_24h": _fmt_mcap(coin.get("total_volume")),
                "high_24h": coin.get("high_24h"),
                "low_24h": coin.get("low_24h"),
                "ath": coin.get("ath"),
                "ath_change_pct": round(coin.get("ath_change_percentage") or 0, 1),
            }
        return crypto
    except Exception as exc:
        print(f"  [WARN] Crypto fetch: {exc}")
        return {}


# ── News ──────────────────────────────────────────────────────────────────────

def _fetch_news(params: dict) -> list[dict]:
    """Generic NewsAPI fetch. Returns list of article dicts."""
    if not NEWS_API_KEY:
        return []
    try:
        r = requests.get("https://newsapi.org/v2/everything", params={**params, "apiKey": NEWS_API_KEY}, timeout=12)
        r.raise_for_status()
        return r.json().get("articles", [])
    except Exception as exc:
        print(f"  [WARN] News fetch: {exc}")
        return []


def _fetch_headlines(params: dict) -> list[dict]:
    if not NEWS_API_KEY:
        return []
    try:
        r = requests.get("https://newsapi.org/v2/top-headlines", params={**params, "apiKey": NEWS_API_KEY}, timeout=12)
        r.raise_for_status()
        return r.json().get("articles", [])
    except Exception as exc:
        print(f"  [WARN] Headlines fetch: {exc}")
        return []


def _strip_article(a: dict) -> dict:
    return {
        "title": a.get("title", ""),
        "description": a.get("description", ""),
        "source": a.get("source", {}).get("name", ""),
        "published_at": a.get("publishedAt", ""),
        "url": a.get("url", ""),
    }


def get_financial_news() -> list[dict]:
    # Use top-headlines (business category) — works reliably on free NewsAPI plan
    business = _fetch_headlines({
        "category": "business",
        "country": "us",
        "pageSize": 15,
    })
    # Also search for market-specific stories
    market = _fetch_headlines({
        "q": "stocks earnings Fed interest rates economy",
        "language": "en",
        "pageSize": 10,
    })
    seen, results = set(), []
    for a in business + market:
        t = a.get("title", "")
        if t and t not in seen:
            seen.add(t)
            results.append(_strip_article(a))
    return results[:20]


def get_political_news() -> list[dict]:
    # Use top-headlines with a focused query — works on free plan
    articles = _fetch_headlines({
        "q": "congress senate legislation tariff trade policy regulation",
        "language": "en",
        "pageSize": 15,
    })
    return [_strip_article(a) for a in articles[:15]]


def get_world_news() -> list[dict]:
    us = _fetch_headlines({"country": "us", "pageSize": 10})
    world = _fetch_news({
        "q": "geopolitical war conflict international economy global",
        "language": "en",
        "sortBy": "publishedAt",
        "pageSize": 10,
        "from": (datetime.now() - timedelta(days=1)).strftime("%Y-%m-%d"),
    })
    us_stripped = [{"region": "US", **_strip_article(a)} for a in us[:6]]
    world_stripped = [{"region": "World", **_strip_article(a)} for a in world[:6]]
    return us_stripped + world_stripped


# ── Main fetch orchestrator ───────────────────────────────────────────────────

def fetch_all() -> dict[str, Any]:
    """Fetch all data sources and return a combined payload."""
    print("Fetching market indices...")
    indices = get_market_indices()

    print(f"Fetching stock data for {len(WATCHLIST_STOCKS)} tickers...")
    stocks = get_stock_data()

    print("Fetching crypto data...")
    crypto = get_crypto_data()

    print("Fetching financial news...")
    fin_news = get_financial_news()

    print("Fetching political/legislative news...")
    pol_news = get_political_news()

    print("Fetching world news...")
    world_news = get_world_news()

    print("Fetching earnings calendar...")
    earnings = get_earnings_calendar(WATCHLIST_STOCKS)

    print("Fetching pre-market movers...")
    premarket = get_premarket_movers(WATCHLIST_STOCKS)

    print("Fetching economic calendar...")
    econ_calendar = get_economic_calendar()

    print("Fetching corporate insider trades...")
    insider_trades = get_corporate_insider_purchases(WATCHLIST_STOCKS)

    print("Fetching podcast content...")
    podcast_episodes = get_latest_podcast_episodes()

    return {
        "date": datetime.now().strftime("%A, %B %d, %Y"),
        "market_indices": indices,
        "stocks": stocks,
        "crypto": crypto,
        "financial_news": fin_news,
        "political_news": pol_news,
        "world_news": world_news,
        "earnings_calendar": earnings,
        "premarket_movers": premarket,
        "economic_calendar": econ_calendar,
        "insider_trades": insider_trades,
        "podcast_episodes": podcast_episodes,
    }
