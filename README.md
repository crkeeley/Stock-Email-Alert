# Stock Email Alert

A Python tool that sends a daily **Morning Market Brief** email with AI-powered stock and crypto analysis, top news stories, and real-time Congressional trade disclosures — straight to your inbox.

## Features

### Morning Market Brief
Delivered every morning at a configurable time. Includes:
- **Stock watchlist** — price, % change, and Claude-powered buy/short recommendations for your tracked tickers
- **Market indices** — S&P 500, NASDAQ, Dow Jones, Russell 2000, VIX
- **Crypto watchlist** — price and % change for your tracked coins with AI analysis
- **Top news** — financial, political, and world news summaries via NewsAPI
- **Political impacts** — AI analysis of how current events may affect the market
- **Podcast digest** — latest episodes from a configurable RSS feed (default: The President's Daily Brief)

### Politician Trade Alerts
Monitors Congressional stock trade disclosures via the SEC EDGAR filing system. When a senator or representative files a new stock purchase above your threshold:
- Sends an immediate alert email with the politician's name, chamber, ticker, and disclosed amount
- Runs on a configurable polling interval (default: every 6 hours)
- Tracks previously-alerted trades in `seen_trades.json` to avoid duplicate alerts
- Configurable minimum dollar threshold (default: $50,001+)

## How It Works

1. `data_fetcher.py` — pulls stock/crypto prices from Yahoo Finance and news from NewsAPI
2. `analyzer.py` — sends all data to Claude (Anthropic API) and parses structured buy/short/crypto/news recommendations
3. `email_sender.py` — builds an HTML email and sends it via SMTP
4. `politician_tracker.py` — fetches Congressional disclosure filings from SEC EDGAR, filters by amount threshold, and deduplicates against seen trades
5. `scheduler.py` — keeps everything running: morning brief daily, politician check every N hours

## Setup

### Prerequisites
- Python 3.10+
- An [Anthropic API](https://console.anthropic.com) key
- A [NewsAPI](https://newsapi.org) key (free tier available)
- A Gmail account with [App Passwords](https://myaccount.google.com/apppasswords) enabled (or any SMTP provider)

### Installation

```bash
git clone https://github.com/crkeeley/StockEmailAlert.git
cd StockEmailAlert
pip install -r requirements.txt
```

### Configuration

```bash
cp .env.example .env
```

Edit `.env`:

```env
# Required
ANTHROPIC_API_KEY=your_anthropic_api_key_here
NEWS_API_KEY=your_newsapi_key_here
EMAIL_SENDER=your_email@gmail.com
EMAIL_PASSWORD=your_gmail_app_password
EMAIL_RECIPIENTS=you@example.com,friend@example.com

# What to track
WATCHLIST_STOCKS=AAPL,MSFT,GOOGL,NVDA,TSLA
CRYPTO_LIST=bitcoin,ethereum,solana

# Schedule (24-hour time, default 7:00 AM)
SEND_HOUR=7
SEND_MINUTE=0

# Politician trade alert threshold (default $50K+)
POLITICIAN_MIN_AMOUNT=50001
POLITICIAN_CHECK_INTERVAL_HOURS=6

# Optional podcast RSS feed
PODCAST_RSS_URL=https://feeds.megaphone.fm/THFD6217271651
PODCAST_MAX_EPISODES=2
```

## Usage

### Send a brief right now
```bash
python main.py
```

### Preview the email without sending
```bash
python main.py --preview
# Opens preview.html — view it in your browser
```

### Check for politician trades now
```bash
python main.py --check-politicians

# Preview the alert email without sending
python main.py --check-politicians --preview
```

### Run the scheduler (automated daily sends)
```bash
python scheduler.py
```

Leave this running in a terminal or set it as a background task. It will:
- Send the morning brief daily at your configured time
- Check for new politician trades every N hours
- Run a politician check immediately on startup

**Windows Task Scheduler / Startup:** Point it to `python scheduler.py` in the project directory.

**Linux/macOS cron alternative** (morning brief only):
```bash
0 7 * * 1-5 /usr/bin/python3 /path/to/StockEmailAlert/main.py
```

## Project Structure

```
StockEmailAlert/
├── main.py               # Entry point — run brief or politician check
├── scheduler.py          # Long-running process for automated sends
├── config.py             # Loads .env, exposes all settings
├── data_fetcher.py       # Yahoo Finance + NewsAPI + CoinGecko data pull
├── analyzer.py           # Claude API analysis & structured output
├── email_sender.py       # HTML email builder + SMTP sender
├── politician_tracker.py # SEC EDGAR Congressional disclosure scraper
├── calendar_fetcher.py   # Earnings/economic calendar data
├── insider_tracker.py    # Corporate insider trade tracking
├── podcast_fetcher.py    # RSS feed episode fetcher
├── requirements.txt
└── .env.example
```

## Data Sources

| Source | Used For | Auth Required |
|--------|----------|---------------|
| [Yahoo Finance](https://finance.yahoo.com) (yfinance) | Stock & crypto prices | No |
| [NewsAPI](https://newsapi.org) | Financial, political, world news | Yes (API key) |
| [CoinGecko](https://coingecko.com) | Crypto prices | No |
| [SEC EDGAR](https://efts.sec.gov) | Congressional trade disclosures | No |
| [Anthropic Claude](https://anthropic.com) | AI analysis & recommendations | Yes (API key) |

## Disclaimer

This project is for informational and educational purposes only. AI-generated analysis is not financial advice. Always do your own research before making investment decisions.
