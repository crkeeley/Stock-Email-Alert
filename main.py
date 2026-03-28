"""
main.py
Run this file to generate and send a Morning Market Brief immediately.

Usage:
    python main.py                    # generate & send morning brief
    python main.py --preview          # generate only, save HTML to preview.html
    python main.py --check-politicians        # check for new politician trades now
    python main.py --check-politicians --preview  # preview politician alert HTML only
"""
from __future__ import annotations

import argparse
import sys
import traceback
import os

# Fix Windows console Unicode encoding
if sys.platform == "win32":
    os.environ.setdefault("PYTHONIOENCODING", "utf-8")
    try:
        sys.stdout.reconfigure(encoding="utf-8")
        sys.stderr.reconfigure(encoding="utf-8")
    except AttributeError:
        pass

from config import validate
from data_fetcher import fetch_all
from analyzer import analyze
from email_sender import build_html, send_email


def run(preview_only: bool = False) -> None:
    print("=" * 60)
    print("  MORNING MARKET BRIEF GENERATOR")
    print("=" * 60)

    # 1. Validate config
    print("\n[1/4] Validating configuration...")
    validate()
    print("  ✓ Config OK")

    # 2. Fetch all market data
    print("\n[2/4] Fetching market data...")
    raw_data = fetch_all()
    print(f"  ✓ Stocks:  {len(raw_data['stocks'])} tickers")
    print(f"  ✓ Crypto:  {len(raw_data['crypto'])} coins")
    print(f"  ✓ News:    {len(raw_data['financial_news'])} financial | "
          f"{len(raw_data['political_news'])} political | "
          f"{len(raw_data['world_news'])} world")

    # 3. Analyze with Claude
    print("\n[3/4] Running Claude analysis...")
    analysis = analyze(raw_data)
    print(f"  ✓ Buy recs:     {len(analysis.buy_recommendations)}")
    print(f"  ✓ Short recs:   {len(analysis.short_recommendations)}")
    print(f"  ✓ Crypto recs:  {len(analysis.crypto_analysis)}")
    print(f"  ✓ Political:    {len(analysis.political_impacts)}")
    print(f"  ✓ News stories: {len(analysis.news_stories)}")

    # 4. Send (or preview)
    if preview_only:
        print("\n[4/4] Saving HTML preview...")
        html = build_html(analysis, raw_data)
        with open("preview.html", "w", encoding="utf-8") as f:
            f.write(html)
        print("  ✓ Saved to preview.html — open in your browser to review.")
    else:
        print("\n[4/4] Sending email...")
        send_email(analysis, raw_data)

    print("\n" + "=" * 60)
    print("  DONE ✅")
    print("=" * 60)


def run_politician_check(preview_only: bool = False) -> None:
    """Check for new politician trades and send (or preview) an alert."""
    print("=" * 60)
    print("  POLITICIAN TRADE CHECKER")
    print("=" * 60)

    from config import POLITICIAN_MIN_AMOUNT
    from politician_tracker import check_for_alerts
    from email_sender import build_politician_alert_html, send_politician_alert

    print(f"\n[1/2] Fetching Congressional disclosures (threshold: ${POLITICIAN_MIN_AMOUNT:,})...")
    validate()
    trades = check_for_alerts()

    if not trades:
        print("\nNo new significant politician trades found.")
        print("(Already-alerted trades are tracked in seen_trades.json)")
        return

    print(f"\nFound {len(trades)} new trade(s):")
    for t in trades:
        print(f"  • {t['politician']} ({t['chamber']}) — {t['ticker']} — {t['amount_label']}")

    if preview_only:
        print("\n[2/2] Saving politician alert HTML preview...")
        html = build_politician_alert_html(trades)
        with open("politician_preview.html", "w", encoding="utf-8") as f:
            f.write(html)
        print("  ✓ Saved to politician_preview.html")
    else:
        print("\n[2/2] Sending politician alert email...")
        send_politician_alert(trades)

    print("\n" + "=" * 60)
    print("  DONE ✅")
    print("=" * 60)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Morning Market Brief Generator")
    parser.add_argument(
        "--preview",
        action="store_true",
        help="Generate HTML only (saves preview.html), do not send email",
    )
    parser.add_argument(
        "--check-politicians",
        action="store_true",
        help="Check for new politician stock purchases and send an alert email",
    )
    args = parser.parse_args()

    try:
        if args.check_politicians:
            run_politician_check(preview_only=args.preview)
        else:
            run(preview_only=args.preview)
    except KeyboardInterrupt:
        print("\nInterrupted.")
        sys.exit(0)
    except Exception:
        print("\n❌ Error:")
        traceback.print_exc()
        sys.exit(1)
