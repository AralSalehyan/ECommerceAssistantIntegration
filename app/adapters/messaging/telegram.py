from __future__ import annotations

import httpx

from app.adapters.messaging.base import IncomingMessage


class TelegramAdapter:
    def __init__(self, bot_token: str, secret_token: str, admin_chat_ids: list[int]):
        self._bot_token = bot_token
        self._secret_token = secret_token
        self._admin_chat_ids = admin_chat_ids

    async def verify_request(self, headers: dict, body: bytes) -> bool:
        header = headers.get("X-Telegram-Bot-Api-Secret-Token")
        if header is None:
            header = headers.get("x-telegram-bot-api-secret-token")
        return header == self._secret_token

    async def parse_update(self, payload: dict) -> IncomingMessage:
        msg = payload.get("message") or payload.get("edited_message") or {}
        chat = msg.get("chat") or {}
        chat_id = int(chat.get("id", 0))
        text = (msg.get("text") or "").strip()
        locale = msg.get("from", {}).get("language_code")
        return IncomingMessage(chat_id=chat_id, text=text, locale_hint=locale, raw=payload)

    async def send_message(self, chat_id: int, text: str) -> None:
        url = f"https://api.telegram.org/bot{self._bot_token}/sendMessage"
        safe_text = (text or "").strip()
        if not safe_text:
            safe_text = "I couldn't generate a response. Please try again."
        if len(safe_text) > 4096:
            safe_text = f"{safe_text[:4093]}..."

        payload = {"chat_id": chat_id, "text": safe_text, "parse_mode": "HTML"}
        async with httpx.AsyncClient(timeout=10) as client:
            response = await client.post(url, json=payload)
            if response.status_code == 400:
                # Fallback to plain text when Telegram rejects HTML entity parsing.
                response = await client.post(url, json={"chat_id": chat_id, "text": safe_text})
            response.raise_for_status()
