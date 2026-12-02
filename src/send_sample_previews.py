"""Register fictional products for review and send private Telegram previews.

This workflow includes inline Approve / Reject buttons. The Cloudflare Worker
handles button callbacks. Fictional sample records are permanently blocked
from publishing to the public channel.
"""
from __future__ import annotations

import json
import os
import sys
import uuid
from pathlib import Path

import requests
from dotenv import load_dotenv

from scorer import score_product
from telegram_bot import TelegramAPIError, TelegramBot


ROOT = Path(__file__).resolve().parents[1]
PRODUCTS_FILE = ROOT / "data" / "products.json"


def format_preview(product: dict) -> str:
    return (
        "🧪 SAMPLE PRODUCT — PRIVATE REVIEW PREVIEW\n\n"
        f"📦 {product['name']}\n"
        f"💰 Sample price: ₹{product['price']:,.0f}\n"
        f"🏷️ Sample reference price: ₹{product['original_price']:,.0f}\n"
        f"📉 Sample discount: {product['discount_pct']:.1f}%\n"
        f"⭐ Sample rating: {product['rating']} ({product['reviews']} reviews)\n"
        f"📊 Starter score: {product['score']}/100\n"
        f"🔎 Filter: {'PASS' if product['qualified'] else 'DOES NOT PASS'}\n\n"
        f"Sample ID: {product.get('asin', 'UNKNOWN')}\n"
        "⚠️ Fictional test data — NOT a real Amazon offer.\n"
        "Private preview only. Approval buttons test the review flow; "
        "sample products can never be published to @promptalchemyai."
    )


def register_pending(worker_url: str, api_secret: str, product: dict, product_id: str) -> None:
    try:
        response = requests.post(
            worker_url.rstrip("/") + "/api/pending",
            headers={"Authorization": f"Bearer {api_secret}"},
            json={"id": product_id, "product": product},
            timeout=25,
        )
        data = response.json()
    except (requests.RequestException, ValueError):
        raise RuntimeError("Could not register the review item with the approval service.") from None

    if not response.ok or data.get("ok") is not True:
        raise RuntimeError(
            f"Approval service rejected the review item (HTTP {response.status_code}). "
            "Check REVIEW_WORKER_URL and PENDING_API_SECRET."
        )


def main() -> int:
    load_dotenv(ROOT / ".env")
    admin_chat_id = os.getenv("TELEGRAM_ADMIN_CHAT_ID", "").strip()
    worker_url = os.getenv("REVIEW_WORKER_URL", "").strip()
    api_secret = os.getenv("PENDING_API_SECRET", "").strip()

    missing = [
        name for name, value in (
            ("TELEGRAM_ADMIN_CHAT_ID", admin_chat_id),
            ("REVIEW_WORKER_URL", worker_url),
            ("PENDING_API_SECRET", api_secret),
        ) if not value
    ]
    if missing:
        print("Missing configuration: " + ", ".join(missing))
        return 1
    if not worker_url.startswith("https://"):
        print("REVIEW_WORKER_URL must start with https://")
        return 1
    if not PRODUCTS_FILE.exists():
        print("Missing data/products.json sample data file.")
        return 1

    try:
        products = json.loads(PRODUCTS_FILE.read_text(encoding="utf-8"))
        bot = TelegramBot()
        sent = 0

        for raw_product in products:
            scored = score_product(raw_product)
            scored["is_test"] = True
            product_id = uuid.uuid4().hex

            register_pending(worker_url, api_secret, scored, product_id)
            keyboard = {
                "inline_keyboard": [[
                    {"text": "✅ Approve", "callback_data": f"approve:{product_id}"},
                    {"text": "❌ Reject", "callback_data": f"reject:{product_id}"},
                ]]
            }
            bot.send_message(
                admin_chat_id,
                format_preview(scored),
                reply_markup=keyboard,
            )
            sent += 1

    except (OSError, json.JSONDecodeError) as exc:
        print(f"Could not read sample products: {exc}")
        return 1
    except (TelegramAPIError, ValueError, KeyError, RuntimeError) as exc:
        print(f"Preview delivery failed: {exc}")
        return 1

    print(f"Sent {sent} sample preview(s) with approval buttons to the private review chat.")
    print("Sample products are marked test-only and cannot be published.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
