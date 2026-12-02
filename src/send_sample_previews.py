"""Send fictional sample-product previews to the private Telegram review chat.

This is a preview-only workflow: it does not publish to the public channel.
"""
from __future__ import annotations

import json
import os
import sys
from pathlib import Path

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
        "Private preview only. Nothing has been published to @promptalchemyai.\n"
        "Approval controls will be added in a later phase."
    )


def main() -> int:
    load_dotenv(ROOT / ".env")
    admin_chat_id = os.getenv("TELEGRAM_ADMIN_CHAT_ID", "").strip()
    if not admin_chat_id:
        print("Missing TELEGRAM_ADMIN_CHAT_ID GitHub Actions secret.")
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
            bot.send_message(admin_chat_id, format_preview(scored))
            sent += 1
    except (OSError, json.JSONDecodeError) as exc:
        print(f"Could not read sample products: {exc}")
        return 1
    except (TelegramAPIError, ValueError, KeyError) as exc:
        print(f"Preview delivery failed: {exc}")
        return 1

    print(f"Sent {sent} sample preview(s) to the private review chat.")
    print("No messages were sent to the public channel.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
