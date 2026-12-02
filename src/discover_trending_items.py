"""Discover India product-interest trends and send a private Telegram digest.

Uses Google Trends' public Trending Now RSS feed (India). This is a trend
signal only: it does not scrape Amazon, fetch Amazon product listings, or
claim that a trend equals product sales. Only product-related search trends
matching the local category map are sent for manual research.
"""
from __future__ import annotations

import argparse
import os
import re
import sys
import xml.etree.ElementTree as ET
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import quote_plus

import requests
from dotenv import load_dotenv

from telegram_bot import TelegramAPIError, TelegramBot

ROOT = Path(__file__).resolve().parents[1]
load_dotenv(ROOT / ".env")


RSS_URL = "https://trends.google.com/trending/rss?geo=IN"
USER_AGENT = "Mozilla/5.0 (compatible; ProductTrendDigest/1.0)"

# Keep these conservative: a trend is surfaced only when its title clearly
# points to a purchasable product type. Extend this map as needed.
CATEGORY_PATTERNS: tuple[tuple[str, tuple[str, ...]], ...] = (
    ("Smartphones", (r"\bsmartphone\b", r"\bmobile phone\b", r"\biphone\b", r"\bpixel phone\b", r"\bgalaxy s\d+\b")),
    ("Laptops and tablets", (r"\blaptop\b", r"\bnotebook\b", r"\bmacbook\b", r"\bipad\b", r"\btablet\b")),
    ("Audio", (r"\bearbuds?\b", r"\bheadphones?\b", r"\bearphones?\b", r"\bbluetooth speaker\b", r"\bsoundbar\b")),
    ("Wearables", (r"\bsmart ?watch\b", r"\bfitness band\b", r"\bsmart band\b")),
    ("Gaming", (r"\bplaystation\b", r"\bps5\b", r"\bxbox\b", r"\bnintendo switch\b", r"\bgaming laptop\b", r"\bgraphics card\b", r"\bgpu\b")),
    ("TV and displays", (r"\bsmart tv\b", r"\boled tv\b", r"\bqled\b", r"\bmonitor\b", r"\bprojector\b")),
    ("Cameras", (r"\bdslr\b", r"\bmirrorless camera\b", r"\baction camera\b", r"\bgopro\b")),
    ("Home appliances", (r"\bair fryer\b", r"\brobot vacuum\b", r"\bvacuum cleaner\b", r"\brefrigerator\b", r"\bwashing machine\b", r"\bair conditioner\b", r"\bmicrowave oven\b")),
    ("Kitchen appliances", (r"\bmixer grinder\b", r"\bblender\b", r"\bcoffee maker\b", r"\bespresso machine\b", r"\belectric kettle\b", r"\btoaster\b")),
    ("Networking and smart home", (r"\bwi[ -]?fi router\b", r"\bmesh router\b", r"\bsmart bulb\b", r"\bsecurity camera\b", r"\bcctv camera\b")),
    ("Personal care", (r"\bhair dryer\b", r"\bhair straightener\b", r"\belectric trimmer\b", r"\belectric shaver\b")),
    ("Books", (r"\bbook(s)?\b", r"\bkindle\b", r"\bnovel\b")),
)


@dataclass(frozen=True)
class Trend:
    title: str
    traffic: str
    published: str
    category: str
    search_url: str


def local_name(tag: str) -> str:
    return tag.rsplit("}", 1)[-1].split(":")[-1]


def descendant_text(element: ET.Element, wanted: str) -> str:
    for node in element.iter():
        if local_name(node.tag) == wanted and node.text:
            return node.text.strip()
    return ""


def classify(title: str) -> str | None:
    folded = title.casefold()
    for category, patterns in CATEGORY_PATTERNS:
        if any(re.search(pattern, folded, flags=re.IGNORECASE) for pattern in patterns):
            return category
    return None


def fetch_trends(timeout: int = 25) -> tuple[list[Trend], int]:
    try:
        response = requests.get(
            RSS_URL,
            headers={"User-Agent": USER_AGENT, "Accept": "application/rss+xml, application/xml"},
            timeout=timeout,
        )
        response.raise_for_status()
    except requests.RequestException:
        raise RuntimeError("Could not retrieve the India Google Trends RSS feed. Retry later.") from None

    try:
        root = ET.fromstring(response.content)
    except ET.ParseError:
        raise RuntimeError("The Google Trends feed returned invalid XML.") from None

    feed_items = [node for node in root.iter() if local_name(node.tag) == "item"]
    results: list[Trend] = []
    seen: set[str] = set()
    for item in feed_items:
        title = descendant_text(item, "title")
        if not title:
            continue
        key = re.sub(r"\s+", " ", title).strip().casefold()
        if key in seen:
            continue
        seen.add(key)

        category = classify(title)
        if not category:
            continue

        traffic = descendant_text(item, "approx_traffic") or "Not provided"
        published = descendant_text(item, "pubDate") or "Not provided"
        results.append(
            Trend(
                title=title,
                traffic=traffic,
                published=published,
                category=category,
                search_url=f"https://www.google.com/search?q={quote_plus(title)}",
            )
        )
    return results, len(feed_items)


def build_message(trends: list[Trend], total_feed_items: int) -> str:
    lines = [
        "📈 INDIA PRODUCT-TREND DIGEST",
        "",
        "Trend research only — not an Amazon product listing or proof of sales.",
        "Choose a relevant item manually, verify it on Amazon.in, then create its link with SiteStripe.",
        "",
    ]

    if not trends:
        lines.extend([
            "No clearly product-related trends matched today's category filters.",
            f"Feed items checked: {total_feed_items}",
            "",
            "No Amazon products were scraped and no affiliate links were created.",
        ])
        return "\n".join(lines)

    lines.append(f"Product-related trends found: {len(trends)}")
    for number, trend in enumerate(trends, start=1):
        lines.extend([
            "",
            f"{number}. {trend.title}",
            f"   Suggested category: {trend.category}",
            f"   Approx. search traffic: {trend.traffic}",
            f"   Trend started/updated: {trend.published}",
            f"   Research: {trend.search_url}",
        ])

    lines.extend([
        "",
        "NEXT ACTION",
        "1) Open the research link and select a genuinely relevant product on Amazon.in.",
        "2) Check the product details yourself and generate a SiteStripe link using your approved Tracking ID.",
        "3) Run: python src/submit_manual_product.py",
        "4) Review the private Telegram preview and choose Approve or Reject.",
        "",
        "No public post is made by this digest. Public Telegram promotion remains disabled pending Amazon confirmation that the channel is an eligible promotional property.",
    ])
    message = "\n".join(lines)
    if len(message) > 4000:
        message = message[:3900] + "\n\nDigest shortened to fit Telegram."
    return message


def main() -> int:
    parser = argparse.ArgumentParser(description="Send India product-trend ideas to your private Telegram review chat.")
    parser.add_argument("--limit", type=int, default=5, help="Maximum product trends to include (1–10).")
    args = parser.parse_args()
    if not 1 <= args.limit <= 10:
        print("--limit must be between 1 and 10.", file=sys.stderr)
        return 2

    try:
        trends, total_feed_items = fetch_trends()
        # There are at most 10 items in the feed. The conservative classifier
        # avoids forwarding general news, sports, and entertainment trends.
        selected = trends[:args.limit]
        admin_chat_id = os.getenv("TELEGRAM_ADMIN_CHAT_ID", "").strip()
        if not admin_chat_id:
            raise RuntimeError("Missing TELEGRAM_ADMIN_CHAT_ID environment variable.")
        bot = TelegramBot()
        bot.send_message(
            admin_chat_id,
            build_message(selected, total_feed_items=total_feed_items),
            disable_link_preview=True,
        )
    except (RuntimeError, TelegramAPIError, ValueError) as exc:
        print(f"Trend digest failed: {exc}", file=sys.stderr)
        return 1

    print(f"Sent a private trend digest with {len(selected)} product-related trend(s).")
    print("No Amazon data was scraped; no affiliate product was published.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
