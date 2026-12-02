"""Find India product-interest leads and send private Telegram approval cards.

Source: Google's India Trending Now RSS feed. A lead is a trending search query
that matches a product-category keyword. It is NOT an Amazon product listing,
a verified deal, an ASIN, or proof of purchase intent. Amazon is not scraped.
"""
from __future__ import annotations

import argparse
import hashlib
import os
import re
import sys
import xml.etree.ElementTree as ET
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from urllib.parse import quote_plus
from zoneinfo import ZoneInfo

import requests
from dotenv import load_dotenv

from telegram_bot import TelegramAPIError, TelegramBot

ROOT = Path(__file__).resolve().parents[1]
load_dotenv(ROOT / ".env")

RSS_URL = "https://trends.google.com/trending/rss?geo=IN"
USER_AGENT = "Mozilla/5.0 (compatible; IndiaProductLeadFinder/2.0)"

CATEGORY_ALL = "All categories — I love good deals!"
CATEGORY_PATTERNS: dict[str, tuple[str, ...]] = {
    "Electronics & Gadgets": (
        r"\bsmart ?phones?\b", r"\bmobile phones?\b", r"\biphone\b", r"\bipad\b",
        r"\bmacbook\b", r"\blaptops?\b", r"\btablets?\b", r"\bsmart ?watches?\b",
        r"\bfitness bands?\b", r"\bearbuds?\b", r"\bearphones?\b", r"\bheadphones?\b",
        r"\bbluetooth speakers?\b", r"\bsoundbars?\b", r"\bpower ?banks?\b",
        r"\bchargers?\b", r"\bpower adapters?\b", r"\bsmart tvs?\b", r"\boled tvs?\b",
        r"\btelevisions?\b", r"\bmonitors?\b", r"\bprojectors?\b", r"\bcameras?\b",
        r"\bdslr\b", r"\bmirrorless\b", r"\brouters?\b", r"\bwi[ -]?fi\b",
        r"\bplaystation\b", r"\bps5\b", r"\bxbox\b", r"\bgaming consoles?\b",
        r"\bgraphics cards?\b", r"\bgpus?\b", r"\bkindle\b", r"\bsmart bulbs?\b",
        r"\bsecurity cameras?\b", r"\bbluetooth\b", r"\bsamsung galaxy\b",
        r"\bgoogle pixel\b", r"\boneplus\s+\d", r"\bredmi note\b",
    ),
    "Fashion & Clothing": (
        r"\bsarees?\b", r"\bsaris?\b", r"\blehengas?\b", r"\bkurtas?\b",
        r"\bsalwar\b", r"\bblouses?\b", r"\bethnic wear\b", r"\bdresses?\b",
        r"\bshirts?\b", r"\bt-?shirts?\b", r"\bjeans\b", r"\bdenim\b",
        r"\btrousers?\b", r"\bpants\b", r"\bjackets?\b", r"\bcoats?\b",
        r"\bsweaters?\b", r"\bhoodies?\b", r"\bsuits?\b", r"\bskirts?\b",
        r"\btops\b", r"\bclothing\b", r"\bapparel\b", r"\bactivewear\b",
        r"\bsportswear\b", r"\bnightwear\b", r"\binnerwear\b",
    ),
    "Shoes & Accessories": (
        r"\bshoes?\b", r"\bsneakers?\b", r"\bboots?\b", r"\bsandals?\b",
        r"\bslippers?\b", r"\bflip[ -]?flops?\b", r"\bheels?\b", r"\bloafers?\b",
        r"\brunning shoes?\b", r"\bhandbags?\b", r"\bpurses?\b", r"\bwallets?\b",
        r"\bbackpacks?\b", r"\bluggage\b", r"\bsuitcases?\b", r"\bsunglasses\b",
        r"\bwristwatches?\b", r"\bwatches\b", r"\bbelts?\b", r"\bjewellery\b",
        r"\bjewelry\b", r"\bbracelets?\b", r"\bnecklaces?\b", r"\bearrings?\b",
        r"\brings\b", r"\bcaps?\b", r"\bhats?\b", r"\bscarves?\b",
    ),
    "Home & Kitchen Products": (
        r"\bair fryers?\b", r"\bmixer grinders?\b", r"\bblenders?\b",
        r"\bcoffee makers?\b", r"\bespresso machines?\b", r"\belectric kettles?\b",
        r"\btoasters?\b", r"\bpressure cookers?\b", r"\bcookware\b", r"\bnon[ -]?stick\b",
        r"\bkitchen appliances?\b", r"\brefrigerators?\b", r"\bwashing machines?\b",
        r"\bair conditioners?\b", r"\bvacuum cleaners?\b", r"\brobot vacuums?\b",
        r"\bwater purifiers?\b", r"\bwater filters?\b", r"\bceiling fans?\b",
        r"\bmicrowave ovens?\b", r"\bsofas?\b", r"\bmattresses?\b", r"\bbedsheets?\b",
        r"\bcurtains?\b", r"\bpillows?\b", r"\bhome decor\b", r"\bfurniture\b",
        r"\bstorage organizers?\b", r"\bkitchen utensils?\b", r"\bcookers?\b",
        r"\btable lamps?\b", r"\bled bulbs?\b", r"\broom heaters?\b",
    ),
}

VALID_CATEGORIES = (*CATEGORY_PATTERNS.keys(), CATEGORY_ALL)


@dataclass(frozen=True)
class ProductLead:
    title: str
    category: str
    traffic: str
    published: str
    search_url: str


def local_name(tag: str) -> str:
    return tag.rsplit("}", 1)[-1].split(":")[-1]


def descendant_text(element: ET.Element, wanted: str) -> str:
    for node in element.iter():
        if local_name(node.tag) == wanted and node.text:
            return node.text.strip()
    return ""


def classify(title: str) -> str | None:
    for category, patterns in CATEGORY_PATTERNS.items():
        if any(re.search(pattern, title, flags=re.IGNORECASE) for pattern in patterns):
            return category
    return None


def fetch_product_leads(timeout: int = 25) -> tuple[list[ProductLead], int]:
    try:
        response = requests.get(
            RSS_URL,
            headers={"User-Agent": USER_AGENT, "Accept": "application/rss+xml, application/xml"},
            timeout=timeout,
        )
        response.raise_for_status()
    except requests.RequestException:
        raise RuntimeError("Could not retrieve India's Google Trends feed. Retry later.") from None

    try:
        root = ET.fromstring(response.content)
    except ET.ParseError:
        raise RuntimeError("Google Trends returned an invalid RSS/XML feed.") from None

    items = [node for node in root.iter() if local_name(node.tag) == "item"]
    leads: list[ProductLead] = []
    seen: set[str] = set()

    for item in items:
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

        leads.append(
            ProductLead(
                title=title[:300],
                category=category,
                traffic=descendant_text(item, "approx_traffic") or "Not provided",
                published=descendant_text(item, "pubDate") or "Not provided",
                search_url=f"https://www.google.com/search?q={quote_plus(title)}",
            )
        )

    return leads, len(items)


def pending_id(lead: ProductLead) -> str:
    india_day = datetime.now(ZoneInfo("Asia/Kolkata")).date().isoformat()
    raw = f"{india_day}|{lead.category}|{lead.title.casefold()}".encode("utf-8")
    return hashlib.sha256(raw).hexdigest()[:32]


def submit_pending(
    worker_url: str,
    api_secret: str,
    lead: ProductLead,
) -> tuple[str, bool]:
    """Save lead in D1; return (id, newly_created)."""
    identifier = pending_id(lead)
    product = {
        "name": lead.title,
        "description": "Google Trends India signal. Research lead only; not an Amazon listing or verified offer.",
        "category": lead.category,
        "kind": "trend_lead",
        "source": "google_trends_india",
        "traffic": lead.traffic,
        "published": lead.published,
        "search_url": lead.search_url,
        "is_test": False,
    }
    try:
        response = requests.post(
            worker_url.rstrip("/") + "/api/pending",
            headers={"Authorization": f"Bearer {api_secret}"},
            json={"id": identifier, "product": product},
            timeout=25,
        )
    except requests.RequestException:
        raise RuntimeError("Could not connect to the Cloudflare review service.") from None

    if response.status_code == 409:
        # Same category/title has already been submitted today; do not spam
        # the admin chat with duplicate review cards at the next scheduled run.
        return identifier, False
    if not response.ok:
        raise RuntimeError(
            f"Cloudflare review service returned HTTP {response.status_code}. "
            "Check REVIEW_WORKER_URL and PENDING_API_SECRET."
        )
    try:
        data = response.json()
    except ValueError:
        raise RuntimeError("Cloudflare review service returned an invalid response.") from None
    if data.get("ok") is not True:
        raise RuntimeError("Cloudflare review service did not confirm the saved trend lead.")
    return identifier, True


def preview_text(lead: ProductLead) -> str:
    return (
        "🔎 TREND LEAD — PRODUCT RESEARCH\n\n"
        f"📂 Category: {lead.category}\n"
        f"🔥 Trending search: {lead.title}\n"
        f"📊 Approx. search traffic: {lead.traffic}\n"
        f"🕒 Trend date: {lead.published}\n"
        f"🔍 Research: {lead.search_url}\n\n"
        "⚠️ This is a Google Trends search signal, NOT a confirmed Amazon product, "
        "price, deal, or proof of sales.\n\n"
        "✅ Approve = save this idea for manual product research.\n"
        "❌ Reject = discard this idea.\n"
        "Approval does not publish anything. Find the actual product and create "
        "a SiteStripe link separately after checking it yourself."
    )


def send_review_card(bot: TelegramBot, chat_id: str, lead: ProductLead, identifier: str) -> None:
    keyboard = {
        "inline_keyboard": [[
            {"text": "✅ Approve idea", "callback_data": f"approve:{identifier}"},
            {"text": "❌ Reject idea", "callback_data": f"reject:{identifier}"},
        ]]
    }
    bot.send_message(
        chat_id,
        preview_text(lead),
        disable_link_preview=True,
        reply_markup=keyboard,
    )


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Find India product-related trend leads and send private Telegram approval cards."
    )
    parser.add_argument(
        "--category",
        choices=VALID_CATEGORIES,
        default=CATEGORY_ALL,
        help="Product category to search. Scheduled runs default to all categories.",
    )
    parser.add_argument("--limit", type=int, default=10, help="Maximum candidates per run (1–10).")
    args = parser.parse_args()

    if not 1 <= args.limit <= 10:
        print("--limit must be between 1 and 10.", file=sys.stderr)
        return 2

    worker_url = os.getenv("REVIEW_WORKER_URL", "").strip()
    api_secret = os.getenv("PENDING_API_SECRET", "").strip()
    chat_id = os.getenv("TELEGRAM_ADMIN_CHAT_ID", "").strip()

    missing = [
        name for name, value in (
            ("REVIEW_WORKER_URL", worker_url),
            ("PENDING_API_SECRET", api_secret),
            ("TELEGRAM_ADMIN_CHAT_ID", chat_id),
        ) if not value
    ]
    if missing:
        print(f"Missing required configuration: {', '.join(missing)}", file=sys.stderr)
        return 1
    if not worker_url.startswith("https://"):
        print("REVIEW_WORKER_URL must use HTTPS.", file=sys.stderr)
        return 1

    try:
        leads, feed_count = fetch_product_leads()
        if args.category != CATEGORY_ALL:
            leads = [lead for lead in leads if lead.category == args.category]
        leads = leads[:args.limit]

        bot = TelegramBot()
        created = 0
        duplicates = 0
        for lead in leads:
            identifier, is_new = submit_pending(worker_url, api_secret, lead)
            if not is_new:
                duplicates += 1
                continue
            send_review_card(bot, chat_id, lead, identifier)
            created += 1

        if created == 0:
            if leads and duplicates == len(leads):
                message = (
                    "📈 INDIA PRODUCT-TREND SEARCH\n\n"
                    f"Category: {args.category}\n"
                    f"Google Trends entries checked: {feed_count}\n\n"
                    "All matching ideas from this India day were already sent for review. "
                    "No duplicate approval cards were sent."
                )
            else:
                message = (
                    "📈 INDIA PRODUCT-TREND SEARCH\n\n"
                    f"Category: {args.category}\n"
                    f"Google Trends entries checked: {feed_count}\n\n"
                    "No matching product-category trend leads were found in this feed. "
                    "Try All categories or run the next scheduled search."
                )
            bot.send_message(chat_id, message, disable_link_preview=True)

        print(
            f"Feed entries: {feed_count}; matching leads: {len(leads)}; "
            f"new Telegram review cards: {created}; duplicates skipped: {duplicates}."
        )
        print("Trend leads are research ideas only; no Amazon product listing was scraped or published.")
        return 0

    except (RuntimeError, TelegramAPIError, ValueError) as exc:
        print(f"Product trend discovery failed: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
