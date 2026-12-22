"""Sends messages through the Telegram Bot API."""

from __future__ import annotations

import time

import requests

API_URL = "https://api.telegram.org"
TIMEOUT_S = 15

_HINTS = {
    400: "Telegram could not find the chat. Check TELEGRAM_CHAT_ID and press Start in the bot chat.",
    401: "Telegram rejected the bot token. Check TELEGRAM_BOT_TOKEN.",
    403: "The bot may not message this chat. Open the bot in Telegram and press Start.",
    404: "Telegram rejected the bot token. Check TELEGRAM_BOT_TOKEN.",
}


class TelegramError(Exception):
    pass


def send_message(token: str, chat_id: str, text: str) -> None:
    """Raises TelegramError if the message was not delivered.

    Error messages never include the exception text, because the request URL in it
    contains the bot token.
    """
    if not token or not chat_id:
        raise TelegramError("TELEGRAM_BOT_TOKEN or TELEGRAM_CHAT_ID is missing.")

    for attempt in range(2):
        try:
            response = requests.post(
                f"{API_URL}/bot{token}/sendMessage",
                json={"chat_id": chat_id, "text": text},
                timeout=TIMEOUT_S,
            )
        except requests.RequestException as exc:
            # Not retried here: after a timeout the message may have been delivered.
            raise TelegramError(f"Could not reach Telegram ({type(exc).__name__}).") from None

        try:
            body = response.json()
        except ValueError:
            body = {}
        if response.status_code == 200 and body.get("ok"):
            return
        if response.status_code == 429 and attempt == 0:
            wait = (body.get("parameters") or {}).get("retry_after", 5)
            if wait <= 20:
                time.sleep(wait)
                continue
        raise TelegramError(
            _HINTS.get(response.status_code, f"Telegram returned HTTP {response.status_code}.")
        )
