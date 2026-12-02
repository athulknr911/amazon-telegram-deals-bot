"""Submit a real Amazon.in product for private manual review.

This tool does not scrape Amazon, invent product claims, or publish to a
public Telegram channel. Copy the long affiliate URL from Amazon SiteStripe.
"""
from __future__ import annotations

import argparse
import os
import sys
import uuid
from pathlib import Path
from urllib.parse import parse_qs, urlparse

import requests
from dotenv import load_dotenv

from telegram_bot import TelegramAPIError, TelegramBot


ROOT = Path(__file__).resolve().parents[1]
load_dotenv(ROOT / ".env")


class SubmissionError(RuntimeError):
    """Raised when a manual product cannot be submitted safely."""


def required_env(name: str) -> str:
    value = os.getenv(name, "").strip()
    if not value:
        raise SubmissionError(f"Missing {name}. Add it to your local .env file.")
    return value


def validate_affiliate_url(url: str, partner_tag: str) -> str:
    candidate = url.strip()
    parsed = urlparse(candidate)

    if parsed.scheme != "https" or parsed.hostname not in {"amazon.in", "www.amazon.in"}:
        raise SubmissionError(
            "Use the LONG HTTPS Amazon.in affiliate URL copied from SiteStripe. "
            "Short links (amzn.to) are not accepted by this review tool."
        )

    tags = parse_qs(parsed.query).get("tag", [])
    if partner_tag not in tags:
        raise SubmissionError(
            "The link does not contain your configured AMAZON_PARTNER_TAG. "
            "Copy a fresh link from SiteStripe and confirm the selected Tracking ID."
        )

    if len(candidate) > 2000:
        raise SubmissionError("The affiliate URL is too long.")
    return candidate


def register_pending(
    worker_url: str,
    api_secret: str,
    product: dict[str, object],
    product_id: str,
) -> None:
    try:
        response = requests.post(
            worker_url.rstrip("/") + "/api/pending",
            headers={"Authorization": f"Bearer {api_secret}"},
            json={"id": product_id, "product": product},
            timeout=25,
        )
    except requests.RequestException:
        raise SubmissionError(
            "Could not reach the private review service. Check REVIEW_WORKER_URL."
        ) from None

    try:
        data = response.json()
    except ValueError:
        data = {}

    if not response.ok or data.get("ok") is not True:
        raise SubmissionError(
            f"Private review service rejected the product (HTTP {response.status_code}). "
            "Check that PENDING_API_SECRET matches the Cloudflare Worker secret."
        )


def format_preview(name: str, note: str, affiliate_url: str) -> str:
    note_text = note if note else "See the product details on Amazon."
    return (
        "📝 MANUAL PRODUCT — PRIVATE REVIEW ONLY\\n\\n"
        "POST DRAFT — check every detail before using it on an eligible site\\n\\n"
        f"{name}\\n"
        f"{note_text}\\n\\n"
        f"🔗 View product: {affiliate_url} (paid link)\\n\\n"
        "As an Amazon Associate I earn from qualifying purchases.\\n\\n"
        "This draft is for private review only. No public channel post will be made. "
        "Do not use it on Telegram or another promotional property unless Amazon "
        "confirms that exact property is eligible."
    )

def main() -> int:
    parser = argparse.ArgumentParser(description="Submit an Amazon.in SiteStripe product for private Telegram review.")
    parser.add_argument("--name", help="Product title")
    parser.add_argument("--url", help="Long Amazon.in affiliate URL copied from SiteStripe")
    parser.add_argument("--note", default=None, help="Your short original product note")
    args = parser.parse_args()

    try:
        admin_chat_id = required_env("TELEGRAM_ADMIN_CHAT_ID")
        worker_url = required_env("REVIEW_WORKER_URL")
        api_secret = required_env("PENDING_API_SECRET")
        partner_tag = required_env("AMAZON_PARTNER_TAG")

        if not worker_url.startswith("https://"):
            raise SubmissionError("REVIEW_WORKER_URL must start with https://")

        print("Manual Amazon.in product submission")
        print("Enter information you have checked yourself. Do not copy ratings, reviews, prices, or images.")
        name = args.name.strip() if args.name else input("\nProduct title: ").strip()
        if not name or len(name) > 300:
            raise SubmissionError("Product title is required and must be 300 characters or fewer.")

        affiliate_url = validate_affiliate_url(
            args.url if args.url is not None else input("Long Amazon.in SiteStripe affiliate URL: "),
            partner_tag,
        )

        note_value = args.note if args.note is not None else input("Your short original note (optional, max 500 characters): ")
        note = note_value.strip()
        if len(note) > 500:
            raise SubmissionError("Your note must be 500 characters or fewer.")

        product_id = uuid.uuid4().hex
        product: dict[str, object] = {
            "name": name,
            "description": note,
            "affiliate_url": affiliate_url,
            "source": "manual_sitestripe",
            "is_test": False,
        }

        register_pending(worker_url, api_secret, product, product_id)

        keyboard = {
            "inline_keyboard": [[
                {"text": "✅ Approve", "callback_data": f"approve:{product_id}"},
                {"text": "❌ Reject", "callback_data": f"reject:{product_id}"},
            ]]
        }
        bot = TelegramBot()
        bot.send_message(
            admin_chat_id,
            format_preview(name, note, affiliate_url),
            reply_markup=keyboard,
        )

        print("\nPrivate review preview sent successfully.")
        print("Use Approve or Reject in your private Telegram chat.")
        print("Public channel publishing remains disabled.")
        return 0

    except (SubmissionError, TelegramAPIError, ValueError) as exc:
        print(f"Submission failed: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
