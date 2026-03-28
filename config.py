import os
from dotenv import load_dotenv

load_dotenv()

# ── API keys ─────────────────────────────────────────────────────────────────
ANTHROPIC_API_KEY = os.getenv("ANTHROPIC_API_KEY", "")
NEWS_API_KEY = os.getenv("NEWS_API_KEY", "")

# ── Email ─────────────────────────────────────────────────────────────────────
SMTP_HOST = os.getenv("SMTP_HOST", "smtp.gmail.com")
SMTP_PORT = int(os.getenv("SMTP_PORT", "587"))
EMAIL_SENDER = os.getenv("EMAIL_SENDER", "")
EMAIL_PASSWORD = os.getenv("EMAIL_PASSWORD", "")
EMAIL_RECIPIENTS = [r.strip() for r in os.getenv("EMAIL_RECIPIENTS", "").split(",") if r.strip()]

# ── Watchlists ────────────────────────────────────────────────────────────────
WATCHLIST_STOCKS = [t.strip() for t in os.getenv(
    "WATCHLIST_STOCKS",
    "AAPL,MSFT,GOOGL,AMZN,TSLA,NVDA,META,JPM,BAC,XOM,AMD,PLTR,COIN,MSTR"
).split(",") if t.strip()]

CRYPTO_LIST = [c.strip() for c in os.getenv(
    "CRYPTO_LIST",
    "bitcoin,ethereum,solana,ripple,cardano,dogecoin"
).split(",") if c.strip()]

# Market indices always tracked
MARKET_INDICES = {
    "^GSPC": "S&P 500",
    "^IXIC": "NASDAQ",
    "^DJI": "Dow Jones",
    "^RUT": "Russell 2000",
    "^VIX": "VIX (Fear Index)",
}

# ── Schedule ──────────────────────────────────────────────────────────────────
SEND_HOUR = int(os.getenv("SEND_HOUR", "7"))
SEND_MINUTE = int(os.getenv("SEND_MINUTE", "0"))

# ── Politician trade alerts ───────────────────────────────────────────────────
# Minimum trade amount (in dollars) to trigger an alert.
# Congressional disclosures use ranges; we use the range's minimum value.
# $50,001 = catches "$50,001–$100K", "$100K–$250K", "$250K–$500K", "$500K–$1M", "Over $1M"
# $100,001 = catches only $100K+ trades (stricter)
POLITICIAN_MIN_AMOUNT = int(os.getenv("POLITICIAN_MIN_AMOUNT", "50001"))

# How many days back to look for trades (disclosures lag up to 45 days)
POLITICIAN_CHECK_DAYS = int(os.getenv("POLITICIAN_CHECK_DAYS", "45"))

# How often (in hours) to poll for new politician trades when scheduler is running
POLITICIAN_CHECK_INTERVAL_HOURS = int(os.getenv("POLITICIAN_CHECK_INTERVAL_HOURS", "6"))

# Expose for import by other modules
POLITICIAN_MIN_AMOUNT_KEY = "POLITICIAN_MIN_AMOUNT"  # used as a sentinel name only

# ── Podcast ───────────────────────────────────────────────────────────────────
# RSS feed URL for the podcast to include in the morning brief.
# Default: "The President's Daily Brief" by Mike Baker
PODCAST_RSS_URL = os.getenv("PODCAST_RSS_URL", "https://feeds.megaphone.fm/THFD6217271651")

# How many recent episodes to pull (1–3 recommended)
PODCAST_MAX_EPISODES = int(os.getenv("PODCAST_MAX_EPISODES", "2"))

# ── Sanity checks ─────────────────────────────────────────────────────────────
def validate():
    missing = []
    if not ANTHROPIC_API_KEY:
        missing.append("ANTHROPIC_API_KEY")
    if not EMAIL_SENDER:
        missing.append("EMAIL_SENDER")
    if not EMAIL_PASSWORD:
        missing.append("EMAIL_PASSWORD")
    if not EMAIL_RECIPIENTS:
        missing.append("EMAIL_RECIPIENTS")
    if missing:
        raise EnvironmentError(
            f"Missing required environment variables: {', '.join(missing)}\n"
            "Copy .env.example → .env and fill in the values."
        )
