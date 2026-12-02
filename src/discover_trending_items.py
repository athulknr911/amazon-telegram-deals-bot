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


def fetch_trends(timeout: int = 25) -> tuple[list[Trend], list[Trend], int]:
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
    product_trends: list[Trend] = []
    unclassified_trends: list[Trend] = []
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
        trend = Trend(
            title=title,
            traffic=descendant_text(item, "approx_traffic") or "Not provided",
            published=descendant_text(item, "pubDate") or "Not provided",
            category=category or "Unclassified — check manually",
            search_url=f"https://www.google.com/search?q={quote_plus(title)}",
        )
        if category:
            product_trends.append(trend)
        else:
            unclassified_trends.append(trend)

    return product_trends, unclassified_trends, len(feed_items)


def build_message(
    trends: list[Trend],
    fallback_topics: list[Trend],
    total_feed_items: int,
) -> str:
    lines = [
        "📈 INDIA PRODUCT-TREND DIGEST",
        "",
        "Google Trends is a search-interest signal, not proof of product demand or sales.",
        "No Amazon product listings or prices are fetched by this workflow.",
        f"Feed entries checked: {total_feed_items}",
        "",
    ]

    if trends:
        lines.append(f"PRODUCT-RELATED MATCHES: {len(trends)}")
        for number, trend in enumerate(trends, start=1):
            lines.extend([
                "",
                f"{number}. {trend.title}",
                f"   Suggested category: {trend.category}",
                f"   Approx. search traffic: {trend.traffic}",
                f"   Trend started/updated: {trend.published}",
                f"   Research: {trend.search_url}",
            ])
    elif fallback_topics:
        lines.extend([
            "No trend title matched the current product-category keywords.",
            "",
            "OTHER LIVE TRENDS — MANUAL CHECK REQUIRED",
            "These are general trending topics, NOT confirmed product trends. Check whether any points to a genuine product opportunity:",
        ])
        for number, trend in enumerate(fallback_topics[:5], start=1):
            lines.extend([
                "",
                f"{number}. {trend.title}",
                f"   Search traffic: {trend.traffic}",
                f"   Trend started/updated: {trend.published}",
                f"   Research: {trend.search_url}",
            ])
    else:
        lines.append("The feed returned no usable trend entries in this run.")

    if trends:
        lines.extend([
            "",
            "NEXT ACTION",
            "1) Open a trend's research link and verify a relevant product on Amazon.in.",
            "2) Generate its affiliate link yourself using SiteStripe and your approved Tracking ID.",
            "3) Run: python src/submit_manual_product.py",
            "4) Review the private Telegram draft and choose Approve or Reject.",
        ])
    else:
        lines.extend([
            "",
            "NEXT ACTION",
            "Manually inspect any useful research topics. Do not treat them as products until verified.",
        ])

    lines.extend([
        "",
        "No affiliate links were created and nothing was published to a public channel.",
        "Telegram public publishing remains disabled pending Amazon confirmation that the channel is an eligible promotional property.",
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
        trends, unclassified, total_feed_items = fetch_trends()
        selected = trends[:args.limit]
        # Show general topics separately only when no clear product category matched.
        fallback_topics = unclassified[:5] if not selected else []
        admin_chat_id = os.getenv("TELEGRAM_ADMIN_CHAT_ID", "").strip()
        if not admin_chat_id:
            raise RuntimeError("Missing TELEGRAM_ADMIN_CHAT_ID environment variable.")
        bot = TelegramBot()
        bot.send_message(
            admin_chat_id,
            build_message(selected, fallback_topics, total_feed_items=total_feed_items),
            disable_link_preview=True,
        )
    except (RuntimeError, TelegramAPIError, ValueError) as exc:
        print(f"Trend digest failed: {exc}", file=sys.stderr)
        return 1

    print(f"Sent {len(selected)} product-related trend(s) and {len(fallback_topics)} unclassified fallback topic(s).")
    print("No Amazon data was scraped; no affiliate product was published.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
