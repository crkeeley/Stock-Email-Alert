"""
podcast_fetcher.py
Fetches the latest episode(s) from a podcast RSS feed and extracts
the title, description, and key content for Claude to summarize.

Primary podcast: "The President's Daily Brief" by Mike Baker
"""
from __future__ import annotations

import re
import time
from datetime import datetime, timedelta
from typing import Any

import requests

from config import PODCAST_RSS_URL, PODCAST_MAX_EPISODES


def _strip_html(text: str) -> str:
    """Remove HTML tags from a string."""
    if not text:
        return ""
    text = re.sub(r"<[^>]+>", " ", text)
    text = re.sub(r"&nbsp;", " ", text)
    text = re.sub(r"&amp;", "&", text)
    text = re.sub(r"&lt;", "<", text)
    text = re.sub(r"&gt;", ">", text)
    text = re.sub(r"&quot;", '"', text)
    text = re.sub(r"\s{2,}", " ", text)
    return text.strip()


def _parse_rss_date(date_str: str) -> str:
    """Try to parse an RSS pubDate string and return a friendly date."""
    if not date_str:
        return ""
    # RFC 2822 format used by RSS: Mon, 08 Mar 2026 06:00:00 +0000
    for fmt in (
        "%a, %d %b %Y %H:%M:%S %z",
        "%a, %d %b %Y %H:%M:%S %Z",
        "%d %b %Y %H:%M:%S %z",
    ):
        try:
            dt = datetime.strptime(date_str.strip(), fmt)
            return dt.strftime("%A, %B %d, %Y")
        except ValueError:
            continue
    return date_str[:16]  # fallback: return first 16 chars as-is


def _parse_rss_feed(xml_text: str, max_episodes: int) -> list[dict[str, Any]]:
    """
    Minimal RSS parser — no external library needed.
    Extracts <item> blocks and pulls title, description, pubDate.
    """
    episodes: list[dict[str, Any]] = []

    # Find all <item>...</item> blocks
    item_pattern = re.compile(r"<item[^>]*>(.*?)</item>", re.DOTALL | re.IGNORECASE)
    items = item_pattern.findall(xml_text)

    for item_xml in items[:max_episodes]:
        def _tag(name: str) -> str:
            # Try CDATA first
            m = re.search(
                rf"<{name}[^>]*><!\[CDATA\[(.*?)\]\]></{name}>",
                item_xml,
                re.DOTALL | re.IGNORECASE,
            )
            if m:
                return m.group(1).strip()
            # Plain text
            m = re.search(
                rf"<{name}[^>]*>(.*?)</{name}>",
                item_xml,
                re.DOTALL | re.IGNORECASE,
            )
            return m.group(1).strip() if m else ""

        title = _strip_html(_tag("title"))
        description = _strip_html(_tag("description") or _tag("content:encoded") or _tag("itunes:summary"))
        pub_date = _parse_rss_date(_tag("pubDate"))
        duration = _strip_html(_tag("itunes:duration"))
        episode_url = _tag("link") or ""

        # Truncate very long descriptions to keep the prompt manageable
        if len(description) > 1200:
            description = description[:1200].rsplit(" ", 1)[0] + "…"

        if title:
            episodes.append({
                "title": title,
                "description": description,
                "published": pub_date,
                "duration": duration,
                "url": episode_url,
            })

    return episodes


def get_latest_podcast_episodes() -> list[dict[str, Any]]:
    """
    Fetch the latest episode(s) from the configured podcast RSS feed.
    Returns a list of episode dicts (title, description, published, duration).
    Returns [] on any error so the rest of the pipeline continues unaffected.
    """
    if not PODCAST_RSS_URL:
        print("  [INFO] PODCAST_RSS_URL not set — skipping podcast fetch.")
        return []

    try:
        headers = {
            "User-Agent": (
                "Mozilla/5.0 (compatible; MarketBriefBot/1.0; +mailto:noreply@example.com)"
            ),
            "Accept": "application/rss+xml, application/xml, text/xml, */*",
        }
        r = requests.get(PODCAST_RSS_URL, headers=headers, timeout=20)
        r.raise_for_status()
        xml = r.text

        episodes = _parse_rss_feed(xml, PODCAST_MAX_EPISODES)
        print(f"  ✓ Podcast: fetched {len(episodes)} episode(s)")
        return episodes

    except requests.exceptions.RequestException as exc:
        print(f"  [WARN] Podcast RSS fetch failed: {exc}")
        return []
    except Exception as exc:
        print(f"  [WARN] Podcast parse error: {exc}")
        return []
