"""Research a manually submitted Amazon.in SiteStripe URL and send a private post draft.

Product facts are retrieved only through Amazon's official Creators API. The
draft is saved for private review; no public post is made by this script.
"""
from __future__ import annotations

import hashlib
import os
import re
import sys
import uuid
from urllib.parse import parse_qs, urlparse

import requests

from amazon_creators_api import AmazonCreatorsAPI, CreatorsAPIError
from telegram_bot import TelegramAPIError, TelegramBot


def required(name: str) -> str:
    value = os.getenv(name, "").strip()
    if not value:
        raise RuntimeError(f"Missing required configuration: {name}")
    return value


def validate_url(raw: str, partner_tag: str) -> tuple[str, str]:
    url = raw.strip()
    parsed = urlparse(url)
    if parsed.scheme != "https" or parsed.hostname not in {"amazon.in", "www.amazon.in"}:
        raise RuntimeError("Send the long HTTPS Amazon.in SiteStripe URL. Short links are not accepted.")
    if partner_tag not in parse_qs(parsed.query).get("tag", []):
        raise RuntimeError("The URL does not contain your configured Amazon Associates tracking tag.")
    match = re.search(r"/(?:dp|gp/product)/([A-Z0-9]{10})(?:[/?]|$)", parsed.path, re.I)
    if not match:
        raise RuntimeError("Could not identify a 10-character ASIN in this URL. Send a standard product link.")
    if len(url) > 2000:
        raise RuntimeError("The affiliate URL is too long.")
    return url, match.group(1).upper()


def fetch_item(asin: str) -> dict:
    client = AmazonCreatorsAPI()
    items = client.get_items([asin])
    for item in items:
        if str(item.get("asin", "")).upper() == asin:
            return item
    raise RuntimeError("Amazon Creators API did not return this ASIN. Verify API access and the product URL.")


def clean_text(value: object) -> str:
    if not isinstance(value, str):
        return ""
    return re.sub(r"\s+", " ", value).strip()


def make_draft(item: dict, affiliate_url: str) -> tuple[str, str]:
    info = item.get("itemInfo", {}) or {}
    title = clean_text((info.get("title") or {}).get("displayValue")) or "Amazon product"
    features_obj = info.get("features", {}) or {}
    features = features_obj.get("displayValues", []) or []
    facts = [clean_text(x) for x in features if clean_text(x)][:4]
    lines = [f"✨ {title}", "", "A product worth checking out:"]
    if facts:
        lines.extend([""] + [f"• {fact}" for fact in facts])
    else:
        lines.extend(["", "Explore the product page for its full specifications and current details."])
    lines.extend(["", f"🛒 View on Amazon: {affiliate_url}", "", "As an Amazon Associate I earn from qualifying purchases."])
    draft = "\n".join(lines)
    if len(draft) > 3900:
        draft = draft[:3850].rsplit("\n", 1)[0] + "\n\nAs an Amazon Associate I earn from qualifying purchases."
    return title[:300], draft


def main() -> int:
    try:
        affiliate_url, asin = validate_url(required("AFFILIATE_URL"), required("AMAZON_PARTNER_TAG"))
        worker_url = required("REVIEW_WORKER_URL").rstrip("/")
        if not worker_url.startswith("https://"):
            raise RuntimeError("REVIEW_WORKER_URL must use HTTPS.")
        api_secret = required("PENDING_API_SECRET")
        chat_id = required("TELEGRAM_ADMIN_CHAT_ID")

        item = fetch_item(asin)
        title, draft = make_draft(item, affiliate_url)
        image = (
            (item.get("images", {}).get("primary", {}).get("medium", {}) or {}).get("url")
            or (item.get("images", {}).get("primary", {}).get("small", {}) or {}).get("url")
        )
        product_id = uuid.uuid4().hex
        product = {
            "name": title,
            "description": "Product information and features retrieved through Amazon Creators API.",
            "affiliate_url": affiliate_url,
            "draft_text": draft,
            "asin": asin,
            "image_url": image,
            "source": "amazon_creators_api_manual_url",
            "is_test": False,
        }
        response = requests.post(
            worker_url + "/api/pending",
            headers={"Authorization": f"Bearer {api_secret}"},
            json={"id": product_id, "product": product},
            timeout=25,
        )
        try:
            result = response.json()
        except ValueError:
            result = {}
        if not response.ok or result.get("ok") is not True:
            raise RuntimeError(f"Could not save the draft for review (HTTP {response.status_code}).")

        bot = TelegramBot()
        keyboard = {"inline_keyboard": [[
            {"text": "✅ Approve draft", "callback_data": f"approve:{product_id}"},
            {"text": "❌ Reject draft", "callback_data": f"reject:{product_id}"},
        ]]}
        message = (
            "📝 PRODUCT POST DRAFT — PRIVATE REVIEW\n\n"
            + draft
            + "\n\n🔎 Product details were retrieved from Amazon Creators API. "
              "Check the draft and link before approval. Approval will not publish while "
              "ENABLE_CHANNEL_PUBLISHING is false."
        )
        bot.send_message(chat_id, message, reply_markup=keyboard, disable_link_preview=True)
        print(f"Private review draft sent for ASIN {asin}.")
        return 0
    except (RuntimeError, CreatorsAPIError, TelegramAPIError, requests.RequestException, ValueError) as exc:
        print(f"Affiliate URL processing failed: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
