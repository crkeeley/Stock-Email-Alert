"""
email_sender.py
Builds a rich HTML email from the MarketAnalysis and sends it via SMTP.
"""
from __future__ import annotations

import smtplib
from datetime import datetime
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from typing import Any

from analyzer import MarketAnalysis
from config import (EMAIL_PASSWORD, EMAIL_RECIPIENTS, EMAIL_SENDER, SMTP_HOST,
                    SMTP_PORT)


# ── Helpers ───────────────────────────────────────────────────────────────────

def _color(change: float) -> str:
    return "#00c853" if change >= 0 else "#ff1744"


def _arrow(change: float) -> str:
    return "▲" if change >= 0 else "▼"


def _badge(direction: str) -> str:
    if direction in ("BUY", "BULLISH"):
        return f'<span style="background:#00c853;color:#fff;padding:3px 10px;border-radius:20px;font-size:12px;font-weight:700;">{direction}</span>'
    if direction in ("SHORT", "BEARISH"):
        return f'<span style="background:#ff1744;color:#fff;padding:3px 10px;border-radius:20px;font-size:12px;font-weight:700;">{direction}</span>'
    return f'<span style="background:#ff9800;color:#fff;padding:3px 10px;border-radius:20px;font-size:12px;font-weight:700;">{direction}</span>'


def _conf_badge(conf: str) -> str:
    colors = {"High": "#00c853", "Medium": "#ff9800", "Low": "#9e9e9e"}
    color = colors.get(conf, "#9e9e9e")
    return f'<span style="color:{color};font-size:12px;font-weight:700;">● {conf} Confidence</span>'


# ── Section builders ──────────────────────────────────────────────────────────

def _indices_html(indices: dict[str, Any]) -> str:
    cells = ""
    for _, v in indices.items():
        c = _color(v["change_pct"])
        cells += f"""
        <td style="padding:12px 16px;text-align:center;border-right:1px solid #1e2836;">
          <div style="font-size:11px;color:#8899aa;margin-bottom:4px;">{v['name']}</div>
          <div style="font-size:16px;font-weight:700;color:#e0e7ef;">{v['value']:,}</div>
          <div style="font-size:13px;color:{c};font-weight:600;">
            {_arrow(v['change_pct'])} {abs(v['change_pct']):.2f}%
          </div>
        </td>"""
    return f'<table width="100%" style="border-collapse:collapse;background:#111827;border-radius:8px;overflow:hidden;"><tr>{cells}</tr></table>'


def _stock_card(rec, bg: str = "#0d1f0d") -> str:
    return f"""
    <div style="background:{bg};border-radius:10px;padding:18px 20px;margin-bottom:14px;border-left:4px solid {'#00c853' if rec.direction=='BUY' else '#ff1744'};">
      <table width="100%" style="border-collapse:collapse;">
        <tr>
          <td>
            <span style="font-size:22px;font-weight:800;color:#e0e7ef;">{rec.ticker}</span>
            <span style="font-size:13px;color:#8899aa;margin-left:8px;">{rec.company}</span>
          </td>
          <td style="text-align:right;">
            {_badge(rec.direction)}&nbsp;&nbsp;{_conf_badge(rec.confidence)}
          </td>
        </tr>
      </table>
      <table width="100%" style="border-collapse:collapse;margin-top:10px;">
        <tr>
          <td style="padding:4px 0;font-size:13px;color:#8899aa;width:30%;">Current Price</td>
          <td style="font-size:13px;color:#e0e7ef;font-weight:600;">{rec.current_price}</td>
          <td style="padding:4px 0;font-size:13px;color:#8899aa;width:30%;">Target</td>
          <td style="font-size:13px;color:#00c853;font-weight:600;">{rec.price_target}</td>
        </tr>
      </table>
      <p style="font-size:13px;color:#c0cfe0;margin:10px 0 6px;line-height:1.6;"><strong style="color:#e0e7ef;">Analysis:</strong> {rec.reasoning}</p>
      <p style="font-size:12px;color:#8899aa;margin:4px 0;"><strong style="color:#ffb300;">⚡ Catalyst:</strong> {rec.catalyst}</p>
      <p style="font-size:12px;color:#8899aa;margin:4px 0;"><strong style="color:#ff6b6b;">⚠ Risk:</strong> {rec.risk}</p>
    </div>"""


def _crypto_card(rec) -> str:
    dir_color = {"BULLISH": "#00c853", "BEARISH": "#ff1744", "NEUTRAL": "#ff9800"}.get(rec.direction, "#ff9800")
    return f"""
    <div style="background:#0d1526;border-radius:10px;padding:18px 20px;margin-bottom:14px;border-left:4px solid {dir_color};">
      <table width="100%" style="border-collapse:collapse;">
        <tr>
          <td>
            <span style="font-size:20px;font-weight:800;color:#e0e7ef;">{rec.symbol}</span>
            <span style="font-size:13px;color:#8899aa;margin-left:8px;">{rec.coin}</span>
          </td>
          <td style="text-align:right;">
            {_badge(rec.direction)}&nbsp;&nbsp;{_conf_badge(rec.confidence)}
          </td>
        </tr>
      </table>
      <p style="font-size:15px;font-weight:700;color:#e0e7ef;margin:8px 0;">{rec.current_price}</p>
      <p style="font-size:13px;color:#c0cfe0;margin:8px 0 4px;line-height:1.6;">{rec.reasoning}</p>
      <p style="font-size:12px;color:#8899aa;margin:4px 0;"><strong style="color:#ffb300;">⚡ Catalyst:</strong> {rec.catalyst}</p>
      <p style="font-size:12px;color:#8899aa;margin:4px 0;"><strong style="color:#ff6b6b;">⚠ Risk:</strong> {rec.risk}</p>
    </div>"""


def _political_card(impact) -> str:
    dir_color = {"POSITIVE": "#00c853", "NEGATIVE": "#ff1744", "MIXED": "#ff9800"}.get(
        impact.impact_direction, "#ff9800"
    )
    tickers_html = " ".join(
        f'<span style="background:#1a2535;color:#7eb3ff;padding:2px 8px;border-radius:4px;font-size:12px;font-weight:700;">{t}</span>'
        for t in impact.stocks_affected
    )
    sectors_html = " ".join(
        f'<span style="background:#1a2535;color:#aaa;padding:2px 8px;border-radius:4px;font-size:11px;">{s}</span>'
        for s in impact.sectors_affected
    )
    return f"""
    <div style="background:#131b28;border-radius:10px;padding:16px 18px;margin-bottom:12px;border-left:4px solid {dir_color};">
      <p style="font-size:14px;font-weight:700;color:#e0e7ef;margin:0 0 8px;">📜 {impact.legislation_or_event}</p>
      <p style="margin:4px 0;font-size:12px;">
        <strong style="color:#8899aa;">Stocks: </strong>{tickers_html or '<span style="color:#666;">—</span>'}
      </p>
      <p style="margin:4px 0 8px;font-size:12px;">
        <strong style="color:#8899aa;">Sectors: </strong>{sectors_html or '<span style="color:#666;">—</span>'}
      </p>
      <p style="font-size:13px;color:#c0cfe0;margin:6px 0;line-height:1.6;">{impact.reasoning}</p>
      <span style="background:{dir_color}22;color:{dir_color};padding:2px 10px;border-radius:12px;font-size:11px;font-weight:700;">{impact.impact_direction}</span>
    </div>"""


def _news_card(story) -> str:
    cat_colors = {
        "Economy": "#2196f3", "Markets": "#00bcd4", "Politics": "#ff9800",
        "Geopolitics": "#9c27b0", "Technology": "#4caf50", "Energy": "#ff5722",
    }
    cat_color = cat_colors.get(story.category, "#607d8b")
    return f"""
    <div style="background:#111827;border-radius:8px;padding:14px 16px;margin-bottom:10px;border-bottom:1px solid #1e2836;">
      <table width="100%" style="border-collapse:collapse;">
        <tr>
          <td>
            <span style="background:{cat_color}22;color:{cat_color};padding:2px 8px;border-radius:10px;font-size:11px;font-weight:700;">{story.category}</span>
            &nbsp;
            <span style="background:#1e2836;color:#8899aa;padding:2px 8px;border-radius:10px;font-size:11px;">{story.region}</span>
          </td>
        </tr>
      </table>
      <p style="font-size:14px;font-weight:600;color:#d0dae8;margin:8px 0 4px;">{story.headline}</p>
      <p style="font-size:13px;color:#8899aa;margin:0;line-height:1.5;">{story.summary}</p>
    </div>"""


def _section_header(title: str, emoji: str, color: str) -> str:
    return f"""
    <div style="margin:32px 0 16px;">
      <h2 style="font-size:18px;font-weight:800;color:{color};margin:0;letter-spacing:0.5px;
                 border-bottom:2px solid {color}33;padding-bottom:8px;">
        {emoji} {title}
      </h2>
    </div>"""


# ── New section builders ──────────────────────────────────────────────────────

def _earnings_card_html(earnings_list: list[dict]) -> str:
    """Build a table-style card showing upcoming earnings (max 8 items)."""
    if not earnings_list:
        return '<p style="font-size:13px;color:#666;font-style:italic;margin:0;">No earnings reports found in the next 21 days for watchlist stocks.</p>'

    items = sorted(earnings_list, key=lambda x: x.get("days_until", 99))[:8]
    rows = ""
    for item in items:
        days = item.get("days_until", 0)
        if days <= 2:
            badge_color = "#ff1744"
        elif days <= 7:
            badge_color = "#ff9800"
        else:
            badge_color = "#00c853"

        countdown_badge = (
            f'<span style="background:{badge_color}22;color:{badge_color};'
            f'padding:2px 8px;border-radius:12px;font-size:11px;font-weight:700;">'
            f'in {days}d</span>'
        )
        rows += f"""
        <div style="background:#0d1117;border-radius:8px;padding:14px 16px;margin-bottom:10px;
                    border-left:4px solid #ffb300;">
          <table width="100%" style="border-collapse:collapse;">
            <tr>
              <td style="vertical-align:middle;">
                <span style="font-size:20px;font-weight:800;color:#ffb300;">{item['ticker']}</span>
                <span style="font-size:12px;color:#8899aa;margin-left:8px;">{item['company']}</span>
              </td>
              <td style="text-align:right;vertical-align:middle;">
                {countdown_badge}
              </td>
            </tr>
          </table>
          <table width="100%" style="border-collapse:collapse;margin-top:8px;">
            <tr>
              <td style="font-size:12px;color:#8899aa;width:33%;padding:2px 0;">
                <strong style="color:#c0cfe0;">Date:</strong> {item['earnings_date']}
              </td>
              <td style="font-size:12px;color:#8899aa;width:33%;padding:2px 0;">
                <strong style="color:#c0cfe0;">EPS est:</strong> {item['eps_estimate']}
              </td>
              <td style="font-size:12px;color:#8899aa;width:33%;padding:2px 0;">
                <strong style="color:#c0cfe0;">Rev est:</strong> {item['revenue_estimate']}
              </td>
            </tr>
          </table>
        </div>"""
    return rows


def _premarket_cards_html(movers: list[dict]) -> str:
    """Build horizontal cards for pre-market movers."""
    if not movers:
        return '<p style="font-size:13px;color:#666;font-style:italic;margin:0;">No significant pre-market moves (&gt;1%) detected yet.</p>'

    cards = ""
    for m in movers:
        pct = m.get("change_pct", 0.0)
        pct_color = "#00c853" if pct >= 0 else "#ff1744"
        arrow = "▲" if pct >= 0 else "▼"
        regular = m.get("regular_close")
        pre = m.get("premarket_price", "N/A")
        price_line = f"{regular} → {pre}" if regular is not None else f"Pre: {pre}"
        cards += f"""
        <div style="background:#0d1117;border-radius:8px;padding:12px 16px;margin-bottom:10px;
                    border-left:4px solid {pct_color};">
          <table width="100%" style="border-collapse:collapse;">
            <tr>
              <td>
                <span style="font-size:18px;font-weight:800;color:#e0e7ef;">{m['ticker']}</span>
                <span style="font-size:11px;color:#8899aa;margin-left:6px;">{m.get('company', '')}</span>
              </td>
              <td style="text-align:right;">
                <span style="font-size:18px;font-weight:700;color:{pct_color};">
                  {arrow} {abs(pct):.2f}%
                </span>
              </td>
            </tr>
            <tr>
              <td colspan="2" style="font-size:12px;color:#8899aa;padding-top:4px;">
                {price_line}
              </td>
            </tr>
          </table>
        </div>"""
    return cards


def _econ_calendar_html(events: list[dict]) -> str:
    """Build HTML cards for upcoming economic events."""
    if not events:
        return '<p style="font-size:13px;color:#666;font-style:italic;margin:0;">No major economic events in the next 14 days.</p>'

    event_icons = {
        "FOMC": "🏦",
        "Jobs": "📊",
        "NFP": "📊",
        "CPI": "📈",
        "PCE": "📈",
        "Retail": "🛍️",
    }

    cards = ""
    for e in events:
        event_name = e.get("event", "")
        importance = e.get("importance", "MEDIUM")
        days = e.get("days_until", 0)

        imp_color = "#ff1744" if importance == "HIGH" else "#ff9800"
        imp_badge = (
            f'<span style="background:{imp_color}22;color:{imp_color};'
            f'padding:2px 8px;border-radius:12px;font-size:11px;font-weight:700;">'
            f'{importance}</span>'
        )

        if days <= 2:
            days_color = "#ff1744"
        elif days <= 7:
            days_color = "#ff9800"
        else:
            days_color = "#00c853"

        days_badge = (
            f'<span style="background:{days_color}22;color:{days_color};'
            f'padding:2px 8px;border-radius:12px;font-size:11px;font-weight:700;">'
            f'in {days}d</span>'
        )

        # Pick icon
        icon = "📅"
        for keyword, ico in event_icons.items():
            if keyword.lower() in event_name.lower():
                icon = ico
                break

        description = e.get("description", "")
        cards += f"""
        <div style="background:#131b28;border-radius:8px;padding:14px 16px;margin-bottom:10px;">
          <table width="100%" style="border-collapse:collapse;">
            <tr>
              <td>
                <span style="font-size:14px;font-weight:700;color:#e0e7ef;">
                  {icon} {event_name}
                </span>
              </td>
              <td style="text-align:right;vertical-align:middle;">
                {imp_badge}&nbsp;{days_badge}
              </td>
            </tr>
          </table>
          <p style="font-size:12px;color:#8899aa;margin:6px 0 2px;">
            <strong style="color:#c0cfe0;">Date:</strong> {e.get('date', 'N/A')}
          </p>
          <p style="font-size:12px;color:#8899aa;margin:2px 0 0;line-height:1.5;">{description}</p>
        </div>"""
    return cards


def _podcast_section_html(episodes: list[dict]) -> str:
    """Build HTML cards showing the latest podcast episode show notes."""
    if not episodes:
        return '<p style="font-size:13px;color:#666;font-style:italic;margin:0;">No recent episodes found. Check PODCAST_RSS_URL in your .env file.</p>'

    cards = ""
    for ep in episodes:
        title = ep.get("title", "Untitled Episode")
        published = ep.get("published", "")
        description = ep.get("description", "")
        cards += f"""
        <div style="background:#100d1a;border-radius:10px;padding:16px 18px;margin-bottom:12px;
                    border-left:4px solid #7c4dff;">
          <table width="100%" style="border-collapse:collapse;margin-bottom:8px;">
            <tr>
              <td>
                <span style="font-size:14px;font-weight:700;color:#d0c0ff;line-height:1.4;">{title}</span>
              </td>
              <td style="text-align:right;vertical-align:top;white-space:nowrap;padding-left:12px;">
                <span style="font-size:11px;color:#7c4dff;">{published}</span>
              </td>
            </tr>
          </table>
          <p style="font-size:13px;color:#a090cc;margin:0;line-height:1.6;">{description}</p>
        </div>"""
    return cards


def _insider_trades_html(trades: list[dict]) -> str:
    """Build HTML cards for corporate insider purchases."""
    if not trades:
        return '<p style="font-size:13px;color:#666;font-style:italic;margin:0;">No significant corporate insider purchases detected in the past 14 days.</p>'

    cards = ""
    for t in trades:
        cards += f"""
        <div style="background:#0d1a2e;border-radius:10px;padding:16px 18px;margin-bottom:12px;
                    border-left:4px solid #00bcd4;">
          <table width="100%" style="border-collapse:collapse;">
            <tr>
              <td>
                <span style="font-size:13px;font-weight:700;color:#e0e7ef;">{t.get('insider_name', 'Unknown')}</span>
                <span style="font-size:11px;color:#8899aa;margin-left:6px;">{t.get('title', 'Insider')}</span>
              </td>
              <td style="text-align:right;vertical-align:middle;">
                <span style="font-size:22px;font-weight:900;color:#7eb3ff;">{t.get('ticker', '')}</span>
              </td>
            </tr>
          </table>
          <table width="100%" style="border-collapse:collapse;margin-top:10px;">
            <tr>
              <td style="font-size:12px;color:#8899aa;width:25%;padding:3px 0;">
                <strong style="color:#c0cfe0;">Shares:</strong><br>{t.get('shares', 0):,}
              </td>
              <td style="font-size:12px;color:#8899aa;width:25%;padding:3px 0;">
                <strong style="color:#c0cfe0;">Price:</strong><br>${t.get('price_per_share', 0):.2f}
              </td>
              <td style="font-size:12px;color:#8899aa;width:25%;padding:3px 0;">
                <strong style="color:#00bcd4;">Total Value:</strong><br>
                <span style="color:#00bcd4;font-weight:700;font-size:14px;">
                  {t.get('total_value_fmt', 'N/A')}
                </span>
              </td>
              <td style="font-size:12px;color:#8899aa;width:25%;padding:3px 0;text-align:right;">
                <strong style="color:#c0cfe0;">Date:</strong><br>{t.get('transaction_date', 'N/A')}
              </td>
            </tr>
          </table>
        </div>"""
    return cards


# ── Full HTML builder ─────────────────────────────────────────────────────────

def build_html(analysis: MarketAnalysis, raw_data: dict[str, Any]) -> str:
    today = raw_data["date"]

    # Indices row
    indices_html = _indices_html(raw_data["market_indices"])

    # New data sections
    premarket_html = _premarket_cards_html(raw_data.get("premarket_movers", []))
    earnings_html = _earnings_card_html(raw_data.get("earnings_calendar", []))
    econ_html = _econ_calendar_html(raw_data.get("economic_calendar", []))
    insider_html = _insider_trades_html(raw_data.get("insider_trades", []))
    podcast_html = _podcast_section_html(raw_data.get("podcast_episodes", []))

    # Buy recs
    buys_html = "".join(_stock_card(r, "#0a1f0a") for r in analysis.buy_recommendations)

    # Short recs
    shorts_html = "".join(_stock_card(r, "#1f0a0a") for r in analysis.short_recommendations)

    # Hot sectors
    sectors_html = "".join(
        f"""<div style="background:#131b28;border-radius:8px;padding:12px 16px;margin-bottom:10px;">
              <p style="font-size:14px;font-weight:700;color:#ffb300;margin:0 0 4px;">🔥 {s['sector']}</p>
              <p style="font-size:13px;color:#c0cfe0;margin:0;line-height:1.6;">{s['reasoning']}</p>
            </div>"""
        for s in analysis.hot_sectors
    )

    # Crypto
    crypto_html = "".join(_crypto_card(r) for r in analysis.crypto_analysis)

    # Political
    political_html = "".join(_political_card(p) for p in analysis.political_impacts)

    # News — split US and World
    us_stories = [n for n in analysis.news_stories if n.region == "US"]
    world_stories = [n for n in analysis.news_stories if n.region != "US"]
    news_html = (
        '<p style="font-size:13px;font-weight:700;color:#8899aa;margin:0 0 8px;text-transform:uppercase;letter-spacing:1px;">🇺🇸 United States</p>'
        + "".join(_news_card(n) for n in us_stories)
        + '<p style="font-size:13px;font-weight:700;color:#8899aa;margin:16px 0 8px;text-transform:uppercase;letter-spacing:1px;">🌍 World</p>'
        + "".join(_news_card(n) for n in world_stories)
    )

    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>Morning Market Brief</title>
</head>
<body style="margin:0;padding:0;background:#0a0f1a;font-family:-apple-system,BlinkMacSystemFont,'Segoe UI',Roboto,sans-serif;">
<table width="100%" cellpadding="0" cellspacing="0" style="background:#0a0f1a;">
<tr><td align="center" style="padding:24px 16px;">

  <!-- Container -->
  <table width="680" cellpadding="0" cellspacing="0" style="max-width:680px;width:100%;">

    <!-- ── HEADER ── -->
    <tr>
      <td style="background:linear-gradient(135deg,#0d1f3c 0%,#0a1628 100%);
                 border-radius:12px 12px 0 0;padding:28px 32px;
                 border-bottom:2px solid #1e3a5f;">
        <table width="100%" style="border-collapse:collapse;">
          <tr>
            <td>
              <div style="font-size:11px;color:#4a7ab5;letter-spacing:2px;text-transform:uppercase;margin-bottom:6px;">
                Daily Intelligence Brief
              </div>
              <div style="font-size:26px;font-weight:900;color:#e0e7ef;line-height:1.2;">
                📈 Morning Market Brief
              </div>
            </td>
            <td style="text-align:right;vertical-align:top;">
              <div style="font-size:13px;color:#4a7ab5;">{today}</div>
              <div style="font-size:11px;color:#2a4a6b;margin-top:4px;">Powered by Claude AI</div>
            </td>
          </tr>
        </table>
      </td>
    </tr>

    <!-- ── BODY ── -->
    <tr>
      <td style="background:#0d1117;padding:24px 32px;border-radius:0 0 12px 12px;">

        <!-- Market Summary -->
        <div style="background:#111827;border-radius:10px;padding:18px 20px;margin-bottom:20px;border-left:4px solid #4a7ab5;">
          <p style="font-size:15px;color:#c0cfe0;margin:0 0 8px;line-height:1.7;">{analysis.market_summary}</p>
          <p style="font-size:13px;color:#8899aa;margin:0;line-height:1.6;">
            <strong style="color:#ffb300;">📅 Outlook:</strong> {analysis.market_outlook}
          </p>
          <p style="font-size:12px;color:#8899aa;margin:6px 0 0;">
            <strong style="color:#ff6b6b;">🌡 Volatility:</strong> {analysis.vix_commentary}
          </p>
        </div>

        <!-- Indices -->
        {indices_html}

        <!-- PRE-MARKET MOVERS -->
        {_section_header("Pre-Market Movers", "⚡", "#ff9800")}
        <p style="font-size:12px;color:#666;margin:-10px 0 14px;font-style:italic;">
          Stocks moving more than 1% before market open.
        </p>
        {premarket_html}

        <!-- UPCOMING EARNINGS -->
        {_section_header("Upcoming Earnings", "📅", "#ffb300")}
        <p style="font-size:12px;color:#666;margin:-10px 0 14px;font-style:italic;">
          Earnings reports for watchlist stocks in the next 21 days.
        </p>
        {earnings_html}

        <!-- ECONOMIC CALENDAR -->
        {_section_header("Economic Calendar", "🗓️", "#03a9f4")}
        <p style="font-size:12px;color:#666;margin:-10px 0 14px;font-style:italic;">
          Major macroeconomic events in the next 14 days.
        </p>
        {econ_html}

        <!-- CORPORATE INSIDER TRADES -->
        {_section_header("Corporate Insider Purchases", "🔍", "#00bcd4")}
        <p style="font-size:12px;color:#666;margin:-10px 0 14px;font-style:italic;">
          SEC Form 4 disclosures — executives buying their own company's stock (last 14 days).
        </p>
        {insider_html}

        <!-- BUY RECOMMENDATIONS -->
        {_section_header("Top Buy Opportunities", "🟢", "#00c853")}
        <p style="font-size:12px;color:#666;margin:-10px 0 14px;font-style:italic;">
          Stocks with strong near-term upside potential based on technicals, news catalysts, and fundamentals.
        </p>
        {buys_html}

        <!-- SHORT RECOMMENDATIONS -->
        {_section_header("Short / Avoid Candidates", "🔴", "#ff1744")}
        <p style="font-size:12px;color:#666;margin:-10px 0 14px;font-style:italic;">
          Stocks showing signs of weakness — consider shorting or avoiding new long positions.
        </p>
        {shorts_html}

        <!-- HOT SECTORS -->
        {_section_header("Hot Sectors", "🔥", "#ff9800")}
        {sectors_html}

        <!-- CRYPTO -->
        {_section_header("Crypto Analysis", "₿", "#7c4dff")}
        {crypto_html}

        <!-- POLITICAL IMPACT -->
        {_section_header("Political & Legislative Impact", "🏛️", "#03a9f4")}
        <p style="font-size:12px;color:#666;margin:-10px 0 14px;font-style:italic;">
          Bills, votes, and regulatory actions that directly affect specific stocks or sectors.
        </p>
        {political_html}

        <!-- NEWS -->
        {_section_header("Today's News", "📰", "#78909c")}
        {news_html}

        <!-- PODCAST BRIEFING -->
        {_section_header("The President's Daily Brief — Mike Baker", "🎙️", "#7c4dff")}
        <p style="font-size:12px;color:#666;margin:-10px 0 14px;font-style:italic;">
          Latest episodes from Mike Baker, former CIA Officer. Intelligence &amp; geopolitical analysis.
        </p>
        {podcast_html}

        <!-- FOOTER -->
        <div style="border-top:1px solid #1e2836;margin-top:32px;padding-top:16px;text-align:center;">
          <p style="font-size:11px;color:#2a3a4a;margin:0;line-height:1.6;">
            ⚠️ <strong>Disclaimer:</strong> This briefing is AI-generated for informational purposes only.
            It does not constitute financial advice. Always do your own research before investing.
            Past performance is not indicative of future results.
          </p>
          <p style="font-size:10px;color:#1a2a3a;margin:8px 0 0;">
            Morning Market Brief • {today} • Unsubscribe by replying STOP
          </p>
        </div>

      </td>
    </tr>

  </table>
</td></tr>
</table>
</body>
</html>"""


# ── Send email ────────────────────────────────────────────────────────────────

def send_email(analysis: MarketAnalysis, raw_data: dict[str, Any]) -> None:
    today = datetime.now().strftime("%b %d, %Y")
    subject = f"📈 Morning Market Brief — {today}"

    html_body = build_html(analysis, raw_data)

    msg = MIMEMultipart("alternative")
    msg["Subject"] = subject
    msg["From"] = f"Morning Market Brief <{EMAIL_SENDER}>"
    msg["To"] = ", ".join(EMAIL_RECIPIENTS)

    # Plain-text fallback
    plain = (
        f"Morning Market Brief — {today}\n\n"
        f"Market Summary: {analysis.market_summary}\n\n"
        f"Outlook: {analysis.market_outlook}\n\n"
        "Open in an HTML-capable email client to see the full formatted brief."
    )
    msg.attach(MIMEText(plain, "plain"))
    msg.attach(MIMEText(html_body, "html"))

    print(f"Sending email to: {EMAIL_RECIPIENTS}")
    with smtplib.SMTP(SMTP_HOST, SMTP_PORT) as server:
        server.ehlo()
        server.starttls()
        server.login(EMAIL_SENDER, EMAIL_PASSWORD)
        server.sendmail(EMAIL_SENDER, EMAIL_RECIPIENTS, msg.as_string())

    print("✅ Email sent successfully!")


# ── Politician alert email ────────────────────────────────────────────────────

def _party_badge(party: str) -> str:
    party = party.strip().upper()
    if party in ("R", "REPUBLICAN"):
        return '<span style="background:#b71c1c;color:#fff;padding:2px 8px;border-radius:10px;font-size:11px;font-weight:700;">REP</span>'
    if party in ("D", "DEMOCRAT", "DEMOCRATIC"):
        return '<span style="background:#0d47a1;color:#fff;padding:2px 8px;border-radius:10px;font-size:11px;font-weight:700;">DEM</span>'
    if party in ("I", "INDEPENDENT"):
        return '<span style="background:#4a148c;color:#fff;padding:2px 8px;border-radius:10px;font-size:11px;font-weight:700;">IND</span>'
    return ""


def _chamber_icon(chamber: str) -> str:
    return "🏛️" if chamber.lower() == "senate" else "🏠"


def _trade_card_html(trade: dict, analysis_text: str) -> str:
    party_badge = _party_badge(trade.get("party", ""))
    chamber_icon = _chamber_icon(trade.get("chamber", ""))
    state = trade.get("state", "")
    state_str = f" · {state}" if state else ""
    disc_date = trade.get("disclosure_date", "")
    tx_date = trade.get("transaction_date", "")
    link = trade.get("link", "")
    link_html = (
        f'<a href="{link}" style="color:#4a9eff;font-size:11px;text-decoration:none;">View disclosure ↗</a>'
        if link else ""
    )
    asset = trade.get("asset_description", "")
    asset_html = f'<span style="font-size:12px;color:#8899aa;">({asset})</span>' if asset else ""

    return f"""
    <div style="background:#0d1a2e;border-radius:10px;padding:20px 22px;margin-bottom:18px;
                border-left:4px solid #ff9800;border:1px solid #1a2e4a;">
      <!-- Header row -->
      <table width="100%" style="border-collapse:collapse;margin-bottom:12px;">
        <tr>
          <td>
            <div style="font-size:18px;font-weight:800;color:#e0e7ef;">
              {chamber_icon} {trade['politician']}
            </div>
            <div style="font-size:12px;color:#8899aa;margin-top:3px;">
              {party_badge}{state_str} &nbsp;·&nbsp; {trade['chamber']}
            </div>
          </td>
          <td style="text-align:right;vertical-align:top;">
            <div style="font-size:22px;font-weight:900;color:#ff9800;">{trade['amount_label']}</div>
            <div style="font-size:11px;color:#8899aa;margin-top:2px;">disclosed purchase</div>
          </td>
        </tr>
      </table>

      <!-- Stock info -->
      <div style="background:#111c2e;border-radius:8px;padding:12px 14px;margin-bottom:12px;">
        <table width="100%" style="border-collapse:collapse;">
          <tr>
            <td style="width:50%;padding:4px 0;">
              <div style="font-size:11px;color:#8899aa;text-transform:uppercase;letter-spacing:1px;">Ticker</div>
              <div style="font-size:24px;font-weight:900;color:#7eb3ff;">{trade['ticker']}</div>
              <div style="margin-top:2px;">{asset_html}</div>
            </td>
            <td style="width:25%;padding:4px 0;vertical-align:top;">
              <div style="font-size:11px;color:#8899aa;text-transform:uppercase;letter-spacing:1px;">Trade Date</div>
              <div style="font-size:13px;color:#c0cfe0;font-weight:600;">{tx_date}</div>
            </td>
            <td style="width:25%;padding:4px 0;vertical-align:top;text-align:right;">
              <div style="font-size:11px;color:#8899aa;text-transform:uppercase;letter-spacing:1px;">Disclosed</div>
              <div style="font-size:13px;color:#c0cfe0;font-weight:600;">{disc_date}</div>
              <div style="margin-top:4px;">{link_html}</div>
            </td>
          </tr>
        </table>
      </div>

      <!-- AI Analysis -->
      <div style="background:#0a1520;border-radius:8px;padding:12px 14px;border-left:3px solid #4a9eff;">
        <div style="font-size:11px;color:#4a9eff;text-transform:uppercase;letter-spacing:1px;margin-bottom:6px;">
          🤖 AI Analysis — Why This Matters
        </div>
        <p style="font-size:13px;color:#c0cfe0;margin:0;line-height:1.7;">{analysis_text}</p>
      </div>
    </div>"""


def _analyze_politician_trades(trades: list[dict]) -> dict[str, str]:
    """
    Ask Claude to briefly explain why each trade is significant —
    what the politician likely knows, upcoming legislation, or sector tailwinds.
    Returns a dict of trade_id → analysis string.
    """
    import anthropic as _anthropic
    from config import ANTHROPIC_API_KEY

    client = _anthropic.Anthropic(api_key=ANTHROPIC_API_KEY)

    trades_block = "\n".join(
        f"- {t['politician']} ({t.get('party','')} · {t['chamber']}): "
        f"bought {t['ticker']} ({t.get('asset_description','')}) "
        f"worth {t['amount_label']} on {t['transaction_date']}"
        for t in trades
    )

    prompt = f"""The following U.S. politicians recently disclosed stock purchases under the STOCK Act.
For each one, write 2–3 sentences explaining why this trade might be significant:
- What committee does this politician sit on that could relate to the company?
- Is there upcoming legislation, contracts, or regulatory activity that could benefit this stock?
- Does this align with any political party priorities or recent news?
- Is there a pattern of insider timing (e.g., buying just before a contract announcement)?
Be factual and note it is publicly disclosed, legal activity.

Trades:
{trades_block}

Respond with ONLY a JSON object where keys are the ticker symbols (in order) and values are the analysis strings.
Example: {{"AAPL": "analysis here...", "NVDA": "analysis here..."}}
If the same ticker appears multiple times, append the politician name in parentheses as a suffix to the key, e.g. "AAPL_Pelosi"."""

    raw = ""
    with client.messages.stream(
        model="claude-opus-4-6",
        max_tokens=2000,
        thinking={"type": "adaptive"},
        messages=[{"role": "user", "content": prompt}],
        system="You are a political finance expert. You analyze congressional stock disclosures. Always respond with valid JSON only.",
    ) as stream:
        for text in stream.text_stream:
            raw += text

    cleaned = raw.strip().lstrip("```json").lstrip("```").rstrip("```").strip()
    try:
        return json.loads(cleaned)
    except Exception:
        return {}


def build_politician_alert_html(trades: list[dict]) -> str:
    """Build the full HTML for a politician trade alert email."""
    import json  # needed for _analyze_politician_trades

    now_str = datetime.now().strftime("%A, %B %d, %Y at %I:%M %p")
    count = len(trades)
    subject_plural = "trades" if count > 1 else "trade"

    # Get AI analysis for all trades at once
    print(f"  Getting Claude analysis for {count} politician trade(s)...")
    try:
        analyses = _analyze_politician_trades(trades)
    except Exception as exc:
        print(f"  [WARN] Claude analysis failed: {exc}")
        analyses = {}

    # Build trade cards
    cards_html = ""
    for trade in trades:
        # Try various key forms to find the analysis
        ticker = trade["ticker"]
        politician = trade["politician"].split(",")[0].strip()  # last name
        analysis_text = (
            analyses.get(ticker)
            or analyses.get(f"{ticker}_{politician}")
            or "No additional analysis available — review the official disclosure for context."
        )
        cards_html += _trade_card_html(trade, analysis_text)

    # Summary bar
    tickers_mentioned = ", ".join(sorted({t["ticker"] for t in trades}))
    max_amount = max(trades, key=lambda t: t["amount_min"])

    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>Politician Stock Alert</title>
</head>
<body style="margin:0;padding:0;background:#080d14;font-family:-apple-system,BlinkMacSystemFont,'Segoe UI',Roboto,sans-serif;">
<table width="100%" cellpadding="0" cellspacing="0" style="background:#080d14;">
<tr><td align="center" style="padding:24px 16px;">

  <table width="680" cellpadding="0" cellspacing="0" style="max-width:680px;width:100%;">

    <!-- ALERT HEADER -->
    <tr>
      <td style="background:linear-gradient(135deg,#1a0d00 0%,#2d1500 100%);
                 border-radius:12px 12px 0 0;padding:24px 32px;
                 border-bottom:2px solid #ff6600;">
        <table width="100%" style="border-collapse:collapse;">
          <tr>
            <td>
              <div style="font-size:11px;color:#ff6600;letter-spacing:2px;text-transform:uppercase;margin-bottom:6px;">
                ⚡ Immediate Alert
              </div>
              <div style="font-size:24px;font-weight:900;color:#ffe0c0;line-height:1.2;">
                🏛️ Politician Stock Purchase Detected
              </div>
              <div style="font-size:13px;color:#aa7040;margin-top:6px;">{now_str}</div>
            </td>
            <td style="text-align:right;vertical-align:middle;">
              <div style="font-size:42px;font-weight:900;color:#ff9800;">{count}</div>
              <div style="font-size:12px;color:#aa7040;">new {subject_plural}</div>
            </td>
          </tr>
        </table>
      </td>
    </tr>

    <!-- BODY -->
    <tr>
      <td style="background:#0d1117;padding:24px 32px;border-radius:0 0 12px 12px;">

        <!-- Summary banner -->
        <div style="background:#1a1200;border:1px solid #ff9800;border-radius:8px;
                    padding:12px 16px;margin-bottom:24px;">
          <table width="100%" style="border-collapse:collapse;">
            <tr>
              <td style="font-size:13px;color:#ffb300;">
                📊 <strong>Stocks involved:</strong> {tickers_mentioned}
              </td>
              <td style="text-align:right;font-size:13px;color:#ffb300;">
                💰 <strong>Largest:</strong> {max_amount['amount_label']} ({max_amount['politician'].split(',')[0]} — {max_amount['ticker']})
              </td>
            </tr>
          </table>
        </div>

        <!-- Trade cards -->
        {cards_html}

        <!-- Disclaimer -->
        <div style="border-top:1px solid #1e2836;margin-top:28px;padding-top:16px;text-align:center;">
          <p style="font-size:11px;color:#2a3a4a;margin:0;line-height:1.6;">
            ℹ️ Congressional stock trades are publicly disclosed under the STOCK ACT.
            This information is sourced from official government disclosures and is factual public record.
            This is not financial advice. Disclosures may lag up to 45 days from the actual trade date.
          </p>
          <p style="font-size:10px;color:#1a2a3a;margin:6px 0 0;">
            Politician Stock Alert • {now_str}
          </p>
        </div>

      </td>
    </tr>

  </table>
</td></tr>
</table>
</body>
</html>"""


def send_politician_alert(trades: list[dict]) -> None:
    """Build and send an immediate politician trade alert email."""
    import json  # used inside build_politician_alert_html

    if not trades:
        return

    tickers = ", ".join(sorted({t["ticker"] for t in trades}))
    count = len(trades)
    subject = (
        f"🚨 Politician Stock Alert: {tickers} ({count} new purchase{'s' if count > 1 else ''})"
    )

    html_body = build_politician_alert_html(trades)

    names = ", ".join({t["politician"].split(",")[0] for t in trades})
    plain = (
        f"POLITICIAN STOCK ALERT\n"
        f"{'=' * 40}\n\n"
        f"{count} new significant purchase(s) detected.\n"
        f"Politicians: {names}\n"
        f"Tickers: {tickers}\n\n"
        "Open this email in an HTML client to see the full formatted alert with AI analysis."
    )

    msg = MIMEMultipart("alternative")
    msg["Subject"] = subject
    msg["From"] = f"Stock Alert <{EMAIL_SENDER}>"
    msg["To"] = ", ".join(EMAIL_RECIPIENTS)
    msg.attach(MIMEText(plain, "plain"))
    msg.attach(MIMEText(html_body, "html"))

    print(f"  Sending politician alert to: {EMAIL_RECIPIENTS}")
    with smtplib.SMTP(SMTP_HOST, SMTP_PORT) as server:
        server.ehlo()
        server.starttls()
        server.login(EMAIL_SENDER, EMAIL_PASSWORD)
        server.sendmail(EMAIL_SENDER, EMAIL_RECIPIENTS, msg.as_string())

    print(f"  ✅ Politician alert sent for: {tickers}")
