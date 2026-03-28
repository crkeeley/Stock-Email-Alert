"""
analyzer.py
Sends all market data to Claude Opus 4.6 and returns a structured analysis
that the email builder can render directly.
"""
from __future__ import annotations

import json
from typing import Any

import anthropic
from pydantic import BaseModel, Field

from config import ANTHROPIC_API_KEY


# ── Pydantic response models ──────────────────────────────────────────────────

class StockRec(BaseModel):
    ticker: str
    company: str
    current_price: str
    direction: str          # "BUY" | "SHORT"
    confidence: str         # "High" | "Medium" | "Low"
    reasoning: str          # 2-4 sentence explanation
    catalyst: str           # What specific event or data point is the trigger
    risk: str               # Key risk to this thesis
    price_target: str       # e.g. "$185 in 2–4 weeks"


class CryptoRec(BaseModel):
    coin: str
    symbol: str
    current_price: str
    direction: str          # "BULLISH" | "BEARISH" | "NEUTRAL"
    confidence: str
    reasoning: str
    catalyst: str
    risk: str


class PoliticalImpact(BaseModel):
    legislation_or_event: str
    stocks_affected: list[str]
    sectors_affected: list[str]
    impact_direction: str   # "POSITIVE" | "NEGATIVE" | "MIXED"
    reasoning: str


class NewsStory(BaseModel):
    headline: str
    summary: str            # 2 neutral sentences max
    region: str             # "US" | "World"
    category: str           # "Economy" | "Politics" | "Markets" | "Geopolitics" | "Technology" etc.


class MarketAnalysis(BaseModel):
    market_summary: str = Field(description="2–3 sentence overall market tone for today")
    market_outlook: str = Field(description="What to watch for in the next few days")
    vix_commentary: str = Field(description="1 sentence on fear/greed given VIX level")
    buy_recommendations: list[StockRec]
    short_recommendations: list[StockRec]
    hot_sectors: list[dict]   # [{"sector": ..., "reasoning": ...}]
    crypto_analysis: list[CryptoRec]
    political_impacts: list[PoliticalImpact]
    news_stories: list[NewsStory]


# ── Prompt builder ────────────────────────────────────────────────────────────

def _build_prompt(data: dict[str, Any]) -> str:
    indices_block = "\n".join(
        f"  {v['name']}: {v['value']:,} ({v['change_pct']:+.2f}%)"
        for v in data["market_indices"].values()
    )

    stocks_block = ""
    for tk, s in data["stocks"].items():
        stocks_block += (
            f"\n  {tk} ({s['name']}): ${s['price']} | {s['change_pct']:+.2f}% | "
            f"RSI {s['rsi']} | Vol ratio {s['volume_ratio']}x | "
            f"52wk H/L ${s['week_52_high']}/{s['week_52_low']} | "
            f"Analyst target ${s['analyst_target']} ({s['recommendation']}) | "
            f"Sector: {s['sector']} | Short float: {s['short_float_pct']}"
        )

    crypto_block = ""
    for cid, c in data["crypto"].items():
        crypto_block += (
            f"\n  {c['name']} ({c['symbol']}): ${c['price']:,} | "
            f"24h {c['change_24h']:+.2f}% | 7d {c['change_7d']:+.2f}% | "
            f"MCap {c['market_cap']} | Vol {c['volume_24h']} | "
            f"ATH change: {c['ath_change_pct']}%"
        )

    def _news_list(articles: list[dict], limit: int = 12) -> str:
        lines = []
        for a in articles[:limit]:
            lines.append(f"  [{a.get('source','')}] {a['title']} — {a['description'] or ''}")
        return "\n".join(lines) or "  No articles available."

    fin_block = _news_list(data["financial_news"])
    pol_block = _news_list(data["political_news"])
    world_block = _news_list(data["world_news"])

    # ── New data blocks ────────────────────────────────────────────────────────
    earnings_items = data.get("earnings_calendar", [])
    if earnings_items:
        earnings_block = "\n".join(
            f"  {e['ticker']} ({e['company']}): {e['earnings_date']} ({e['days_until']} days) "
            f"| EPS est: {e['eps_estimate']} | Rev est: {e['revenue_estimate']}"
            for e in earnings_items
        )
    else:
        earnings_block = "  No earnings reports found in the next 21 days for watchlist stocks."

    premarket_items = data.get("premarket_movers", [])
    if premarket_items:
        premarket_block = "\n".join(
            f"  {p['ticker']}: {p['change_pct']:+.2f}% | "
            f"{p['regular_close']} → {p['premarket_price']}"
            for p in premarket_items
        )
    else:
        premarket_block = "  No significant pre-market moves (>1%) detected."

    econ_items = data.get("economic_calendar", [])
    if econ_items:
        econ_block = "\n".join(
            f"  {e['event']}: {e['date']} ({e['days_until']} days) [{e['importance']}]"
            for e in econ_items
        )
    else:
        econ_block = "  No major economic events in the next 14 days."

    insider_items = data.get("insider_trades", [])
    if insider_items:
        insider_block = "\n".join(
            f"  {t['insider_name']} ({t['title']}) bought {t['ticker']}: "
            f"{t['shares']:,} shares @ ${t['price_per_share']} = {t['total_value_fmt']}"
            for t in insider_items
        )
    else:
        insider_block = "  No significant corporate insider purchases detected in the past 14 days."

    podcast_items = data.get("podcast_episodes", [])
    if podcast_items:
        podcast_block = "\n".join(
            f"  [{ep.get('published', '')}] {ep['title']}\n  {ep.get('description', '')}"
            for ep in podcast_items
        )
    else:
        podcast_block = "  No podcast episodes available."

    return f"""Today is {data['date']}. You are a senior equity and crypto analyst writing a morning briefing email.

═══════════════════════════════════════
MARKET INDICES (today's open/close)
═══════════════════════════════════════
{indices_block}

═══════════════════════════════════════
STOCK WATCHLIST — TECHNICAL SNAPSHOT
═══════════════════════════════════════
(RSI > 70 = overbought, < 30 = oversold. Vol ratio > 1.5 = unusual volume.)
{stocks_block}

═══════════════════════════════════════
CRYPTO MARKET
═══════════════════════════════════════
{crypto_block}

═══════════════════════════════════════
FINANCIAL & MARKET NEWS (last 24h)
═══════════════════════════════════════
{fin_block}

═══════════════════════════════════════
POLITICAL / LEGISLATIVE NEWS (last 48h)
═══════════════════════════════════════
{pol_block}

═══════════════════════════════════════
US & WORLD NEWS (last 24h)
═══════════════════════════════════════
{world_block}

═══════════════════════════════════════
UPCOMING EARNINGS (next 21 days)
═══════════════════════════════════════
{earnings_block}

═══════════════════════════════════════
PRE-MARKET MOVERS (today)
═══════════════════════════════════════
{premarket_block}

═══════════════════════════════════════
ECONOMIC CALENDAR (next 14 days)
═══════════════════════════════════════
{econ_block}

═══════════════════════════════════════
CORPORATE INSIDER PURCHASES (last 14 days)
═══════════════════════════════════════
{insider_block}

═══════════════════════════════════════
PODCAST BRIEFING — "The President's Daily Brief" by Mike Baker
(Former CIA Officer / Intelligence Analysis)
═══════════════════════════════════════
{podcast_block}

═══════════════════════════════════════
YOUR TASK
═══════════════════════════════════════
Produce a comprehensive morning briefing JSON. Follow these rules exactly:

BUY RECOMMENDATIONS (3–5 stocks):
- Find stocks from the watchlist that are likely to rise soon based on:
  technicals (RSI, volume spike, proximity to 52-wk low), news catalysts,
  earnings upcoming, political tailwinds, or sector momentum.
- Factor upcoming earnings dates into buy/short recommendations: if a beat is
  likely (strong guidance, analyst upgrades, bullish pre-market), consider
  a pre-earnings buy. If a miss is likely (weak guidance, negative news,
  margin pressure), flag as a short or avoid candidate.
- Pre-market movers are already moving — note if any watchlist stocks are
  making significant pre-market moves and factor that momentum into recommendations.

SHORT RECOMMENDATIONS (2–3 stocks):
- Find stocks that may drop based on:
  overbought RSI, high short float, negative news, political headwinds,
  or being near 52-wk high with weak fundamentals.
- Include the risk (i.e. what could cause the short to fail).

HOT SECTORS (2–3):
- Which sectors are heating up right now and why?

CRYPTO ANALYSIS (cover all provided coins):
- Bullish / Bearish / Neutral with specific reasoning from price action + news.

POLITICAL IMPACTS (2–4 items):
- From the legislative news, identify which specific stocks or sectors are
  directly affected by bills, votes, or executive actions. Be specific.
- Flag which stocks are most sensitive to upcoming CPI, Fed (FOMC), or Jobs
  data from the economic calendar. Note the expected impact direction.
- If any corporate insider purchases appear in the insider trades data,
  incorporate that signal into the relevant stock's reasoning or add a note
  in political_impacts (e.g. "Insider buying in TICKER suggests management
  confidence ahead of upcoming earnings/event").
- If the podcast briefing contains geopolitical, intelligence, or policy
  developments with market implications, incorporate those themes into the
  relevant political_impacts entries or buy/short reasoning.

NEWS STORIES (8 total: 4 US + 4 World):
- Write SHORT, STRICTLY NEUTRAL, UNBIASED 2-sentence summaries. Facts only.
- ZERO political opinion, framing, or editorial slant of any kind.
- Do NOT use loaded language, charged adjectives, or words that favor or
  criticize any political party, politician, policy position, or ideology.
- Report WHAT happened and WHO was involved — not whether it was good or bad.
- If the source article has clear political bias, strip it out entirely and
  report only the verifiable facts (dates, numbers, names, official statements).
- Do NOT editorialize on immigration, abortion, guns, elections, or any other
  politically divisive topic — just the factual event.
- Label each as US or World and pick an appropriate category.
- You may draw on any of the provided news sources above, including the podcast
  briefing content, if it contains a relevant and newsworthy story.

Return ONLY valid JSON matching this exact schema. No markdown fences, no extra text:

{{
  "market_summary": "string",
  "market_outlook": "string",
  "vix_commentary": "string",
  "buy_recommendations": [
    {{
      "ticker": "AAPL",
      "company": "Apple Inc.",
      "current_price": "$182.50",
      "direction": "BUY",
      "confidence": "High",
      "reasoning": "string",
      "catalyst": "string",
      "risk": "string",
      "price_target": "$200 in 3–4 weeks"
    }}
  ],
  "short_recommendations": [
    {{
      "ticker": "XYZ",
      "company": "XYZ Corp.",
      "current_price": "$45.00",
      "direction": "SHORT",
      "confidence": "Medium",
      "reasoning": "string",
      "catalyst": "string",
      "risk": "string",
      "price_target": "$35 in 2–3 weeks"
    }}
  ],
  "hot_sectors": [
    {{"sector": "Semiconductors", "reasoning": "string"}}
  ],
  "crypto_analysis": [
    {{
      "coin": "Bitcoin",
      "symbol": "BTC",
      "current_price": "$67,000",
      "direction": "BULLISH",
      "confidence": "High",
      "reasoning": "string",
      "catalyst": "string",
      "risk": "string"
    }}
  ],
  "political_impacts": [
    {{
      "legislation_or_event": "string",
      "stocks_affected": ["TICKER1", "TICKER2"],
      "sectors_affected": ["Energy", "Pharma"],
      "impact_direction": "POSITIVE",
      "reasoning": "string"
    }}
  ],
  "news_stories": [
    {{
      "headline": "string",
      "summary": "string",
      "region": "US",
      "category": "Economy"
    }}
  ]
}}"""


# ── Claude call ───────────────────────────────────────────────────────────────

def analyze(data: dict[str, Any]) -> MarketAnalysis:
    """Call Claude Opus 4.6 with all market data and return parsed analysis."""
    client = anthropic.Anthropic(api_key=ANTHROPIC_API_KEY)
    prompt = _build_prompt(data)

    print("Sending data to Claude Opus 4.6 for analysis...")

    # Use streaming + adaptive thinking for deep analysis
    raw_text = ""
    with client.messages.stream(
        model="claude-opus-4-6",
        max_tokens=16000,
        thinking={"type": "adaptive"},
        messages=[{"role": "user", "content": prompt}],
        system=(
            "You are a senior financial analyst and wire-service reporter. "
            "You produce precise, data-driven investment insights. "
            "You always respond with valid JSON and nothing else. "
            "For all news summaries you are strictly neutral — the style of the Associated Press: "
            "facts, dates, names, and official statements only. "
            "You never editorialize, never use politically loaded language, and never "
            "favor or criticize any political party, politician, or ideology. "
            "If a source article has political bias, you strip it and report only verified facts."
        ),
    ) as stream:
        for text in stream.text_stream:
            raw_text += text

    # Strip any accidental markdown fences
    cleaned = raw_text.strip()
    if cleaned.startswith("```"):
        cleaned = cleaned.split("```")[1]
        if cleaned.startswith("json"):
            cleaned = cleaned[4:]
    cleaned = cleaned.strip()

    parsed = json.loads(cleaned)
    return MarketAnalysis(**parsed)
