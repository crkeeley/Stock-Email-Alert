"""
scheduler.py
Keeps the process running and fires:
  1. Morning Market Brief — daily at configured time
  2. Politician Trade Alerts — every N hours (default 6), instant alert on new finds

Usage:
    python scheduler.py

Leave this running in a terminal (or set it as a Windows Startup task / Task Scheduler job).
On macOS/Linux you can also use cron instead for the morning brief:
    0 7 * * 1-5 /usr/bin/python3 /path/to/StockEmailAlert/main.py
"""
from __future__ import annotations

import logging
import time
from datetime import datetime

import schedule

from config import (POLITICIAN_CHECK_INTERVAL_HOURS, POLITICIAN_MIN_AMOUNT,
                    SEND_HOUR, SEND_MINUTE)
from main import run

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s  %(levelname)s  %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S",
)
log = logging.getLogger(__name__)


# ── Morning brief job ─────────────────────────────────────────────────────────

def morning_brief_job() -> None:
    log.info("Scheduler triggered — starting Morning Market Brief")
    try:
        run()
    except Exception as exc:
        log.error("Morning brief failed: %s", exc, exc_info=True)


# ── Politician trade check job ────────────────────────────────────────────────

def politician_check_job() -> None:
    log.info("Checking for new politician stock purchases (threshold: $%s)...",
             f"{POLITICIAN_MIN_AMOUNT:,}")
    try:
        from politician_tracker import check_for_alerts
        from email_sender import send_politician_alert

        new_trades = check_for_alerts()

        if new_trades:
            tickers = ", ".join(sorted({t["ticker"] for t in new_trades}))
            log.info("🚨 %d new trade(s) found: %s — sending alert!", len(new_trades), tickers)
            send_politician_alert(new_trades)
        else:
            log.info("No new significant politician trades found.")

    except Exception as exc:
        log.error("Politician check failed: %s", exc, exc_info=True)


# ── Main loop ─────────────────────────────────────────────────────────────────

def main() -> None:
    send_time = f"{SEND_HOUR:02d}:{SEND_MINUTE:02d}"

    log.info("=" * 55)
    log.info("  Morning Market Brief + Politician Tracker")
    log.info("=" * 55)
    log.info("Morning brief:     daily at %s", send_time)
    log.info("Politician check:  every %d hour(s)", POLITICIAN_CHECK_INTERVAL_HOURS)
    log.info("Politician threshold: $%s+", f"{POLITICIAN_MIN_AMOUNT:,}")
    log.info("Press Ctrl+C to stop.")
    log.info("=" * 55)

    # Morning brief — daily
    schedule.every().day.at(send_time).do(morning_brief_job)

    # Politician check — every N hours
    schedule.every(POLITICIAN_CHECK_INTERVAL_HOURS).hours.do(politician_check_job)

    # Run politician check once at startup to catch anything missed while offline
    log.info("Running startup politician check...")
    politician_check_job()

    while True:
        schedule.run_pending()
        time.sleep(60)


if __name__ == "__main__":
    main()
