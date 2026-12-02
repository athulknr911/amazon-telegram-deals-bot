"""Send a one-time Telegram connectivity test message.

Credentials are read from environment variables and are never printed.
"""
from __future__ import annotations

import os
import sys

import requests


def main() -> int:
    token = os.getenv("TELEGRAM_BOT_TOKEN", "").strip()
    chat_id = os.getenv("TELEGRAM_CHAT_ID", "").strip()

    if not token or not chat_id:
        print("Missing TELEGRAM_BOT_TOKEN or TELEGRAM_CHAT_ID environment variable.")
        return 1

    api_url = f"https://api.telegram.org/bot{token}/sendMessage"
    payload = {
        "chat_id": chat_id,
        "text": (
            "✅ Telegram bot connection successful!\n\n"
            "Your Amazon Deals automation is connected.\n"
            "This is a test message only. No products have been published."
        ),
        "disable_web_page_preview": True,
    }

    try:
        response = requests.post(api_url, json=payload, timeout=20)
        result = response.json()
    except (requests.RequestException, ValueError):
        # Do not print exception details: request URLs contain the bot token.
        print("Telegram request failed. Check connectivity and try again; token details were hidden.")
        return 1

    if response.ok and result.get("ok") is True:
        print("Telegram test message sent successfully.")
        return 0

    print(f"Telegram rejected the request (HTTP {response.status_code}).")
    print("Check that the bot token is valid and the chat ID is correct.")
    return 1


if __name__ == "__main__":
    sys.exit(main())
