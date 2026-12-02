"""Small, reusable Telegram Bot API client.

The bot token is read from the constructor or TELEGRAM_BOT_TOKEN environment
variable. Never print the token or include it in logs.
"""
from __future__ import annotations

import os
from typing import Any

import requests


class TelegramAPIError(RuntimeError):
    """Raised when the Telegram Bot API returns an error."""


class TelegramBot:
    def __init__(self, token: str | None = None) -> None:
        self.token = (token or os.getenv("TELEGRAM_BOT_TOKEN", "")).strip()
        if not self.token:
            raise TelegramAPIError(
                "Missing TELEGRAM_BOT_TOKEN. Add it to your local .env file "
                "or GitHub Actions repository secrets."
            )
        self.base_url = f"https://api.telegram.org/bot{self.token}"

    def _call(self, method: str, payload: dict[str, Any] | None = None) -> Any:
        # Do not log request URLs: Telegram URLs contain the bot token.
        try:
            response = requests.post(
                f"{self.base_url}/{method}",
                json=payload or {},
                timeout=30,
            )
            data = response.json()
        except (requests.RequestException, ValueError):
            raise TelegramAPIError(
                f"Could not complete Telegram {method} request. "
                "Check connectivity and credentials; token details were hidden."
            ) from None

        if not response.ok or data.get("ok") is not True:
            description = data.get("description", "Unknown Telegram API error")
            raise TelegramAPIError(
                f"Telegram {method} failed (HTTP {response.status_code}): {description}"
            )
        return data.get("result")

    def get_me(self) -> dict[str, Any]:
        return self._call("getMe")

    def get_webhook_info(self) -> dict[str, Any]:
        return self._call("getWebhookInfo")

    def get_updates(self, limit: int = 100) -> list[dict[str, Any]]:
        if not 1 <= limit <= 100:
            raise ValueError("limit must be between 1 and 100")
        return self._call("getUpdates", {"limit": limit, "timeout": 10})

    def send_message(
        self,
        chat_id: str | int,
        text: str,
        disable_link_preview: bool = True,
        reply_markup: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        if not str(chat_id).strip():
            raise ValueError("chat_id cannot be empty")
        if not text.strip():
            raise ValueError("message text cannot be empty")
        if len(text) > 4096:
            raise ValueError("Telegram text messages cannot exceed 4096 characters")

        payload = {
            "chat_id": chat_id,
            "text": text,
            "link_preview_options": {"is_disabled": disable_link_preview},
        }
        if reply_markup is not None:
            payload["reply_markup"] = reply_markup
        return self._call("sendMessage", payload)
