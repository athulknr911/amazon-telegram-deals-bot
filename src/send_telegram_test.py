"""Send a one-time Telegram connectivity test message."""
from __future__ import annotations

import sys
from pathlib import Path

from dotenv import load_dotenv

from telegram_bot import TelegramAPIError, TelegramBot


ROOT = Path(__file__).resolve().parents[1]
load_dotenv(ROOT / ".env")


def main() -> int:
    try:
        bot = TelegramBot()
        me = bot.get_me()
        chat_id = __import__("os").getenv("TELEGRAM_CHAT_ID", "").strip()
        if not chat_id:
            print("Missing TELEGRAM_CHAT_ID. Set it in your local .env or GitHub Actions secrets.")
            return 1

        bot.send_message(
            chat_id,
            "✅ Telegram bot connection successful!\n\n"
            "Your Amazon Deals automation is connected.\n"
            "This is a test message only. No products have been published.",
        )
        print(f"Telegram test message sent successfully by @{me.get('username', 'your bot')}.")
        return 0
    except TelegramAPIError as exc:
        print(f"Telegram test failed: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
