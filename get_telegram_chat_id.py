"""Find Telegram chat IDs from updates sent to your bot.

Usage:
    python get_telegram_chat_id.py

Put TELEGRAM_BOT_TOKEN in the ignored local .env file. The token is never
printed. First open your bot in Telegram and send /start.
"""
from __future__ import annotations

import sys
from pathlib import Path

from dotenv import load_dotenv

from src.telegram_bot import TelegramAPIError, TelegramBot


ROOT = Path(__file__).resolve().parent
load_dotenv(ROOT / ".env")


def main() -> int:
    try:
        bot = TelegramBot()
        me = bot.get_me()
        print(f"Connected to bot: @{me.get('username', 'unknown')}")

        webhook = bot.get_webhook_info()
        if webhook.get("url"):
            print(
                "A webhook is currently configured for this bot. Telegram does not "
                "allow getUpdates polling while a webhook is active."
            )
            print("Do not remove it unless you know that this project should use polling.")
            print("After the webhook is removed by its owner, run this script again.")
            return 2

        updates = bot.get_updates()
    except TelegramAPIError as exc:
        print(f"Telegram setup error: {exc}", file=sys.stderr)
        return 1

    chats: dict[str, dict[str, str]] = {}
    message_fields = ("message", "edited_message", "channel_post", "edited_channel_post")
    for update in updates:
        for field in message_fields:
            message = update.get(field) or {}
            chat = message.get("chat") or {}
            if "id" not in chat:
                continue
            chat_id = str(chat["id"])
            chats[chat_id] = {
                "type": str(chat.get("type", "unknown")),
                "name": str(
                    chat.get("title")
                    or chat.get("username")
                    or chat.get("first_name")
                    or "Unnamed chat"
                ),
            }

    if not chats:
        print("No chat updates found.")
        print("Open your bot in Telegram, press Start, send /start, then run this script again.")
        return 0

    print("\nDiscovered chat IDs:")
    for chat_id, details in chats.items():
        print(f"Chat ID: {chat_id} | Type: {details['type']} | Name: {details['name']}")
    print("\nUse the appropriate ID as TELEGRAM_CHAT_ID in your local .env or GitHub Actions secrets.")
    print("Do not share your bot token or commit your .env file.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
