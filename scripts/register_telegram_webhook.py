"""Register Telegram message and approval-button events with the Cloudflare Worker."""
from __future__ import annotations

import os
import sys
from pathlib import Path

import requests
from dotenv import load_dotenv


ROOT = Path(__file__).resolve().parents[1]
load_dotenv(ROOT / ".env")


def main() -> int:
    token = os.getenv("TELEGRAM_BOT_TOKEN", "").strip()
    worker_url = os.getenv("REVIEW_WORKER_URL", "").strip().rstrip("/")
    webhook_secret = os.getenv("TELEGRAM_WEBHOOK_SECRET", "").strip()

    missing = [
        name for name, value in (
            ("TELEGRAM_BOT_TOKEN", token),
            ("REVIEW_WORKER_URL", worker_url),
            ("TELEGRAM_WEBHOOK_SECRET", webhook_secret),
        ) if not value
    ]
    if missing:
        print("Missing local .env values: " + ", ".join(missing))
        return 1

    if not worker_url.startswith("https://"):
        print("REVIEW_WORKER_URL must start with https://")
        return 1
    if not (1 <= len(webhook_secret) <= 256) or not all(
        c.isalnum() or c in "_-" for c in webhook_secret
    ):
        print("TELEGRAM_WEBHOOK_SECRET must use only letters, numbers, underscore or hyphen.")
        return 1

    payload = {
        "url": worker_url + "/telegram/webhook",
        "secret_token": webhook_secret,
        "allowed_updates": ["message", "callback_query"],
    }
    try:
        response = requests.post(
            f"https://api.telegram.org/bot{token}/setWebhook",
            json=payload,
            timeout=30,
        )
        result = response.json()
    except (requests.RequestException, ValueError):
        print("Could not register Telegram webhook; credential details were hidden.")
        return 1

    if response.ok and result.get("ok") is True:
        print("Telegram message and approval-button webhook registered successfully.")
        print("Webhook URL:", worker_url + "/telegram/webhook")
        return 0

    print(f"Telegram setWebhook failed (HTTP {response.status_code}).")
    print("Check that the Worker is deployed and the bot token is current.")
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
