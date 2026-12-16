"""Gửi tin nhắn qua Telegram Bot API (HTTP). Job cảnh báo dùng cái này, không cần chạy bot."""

from __future__ import annotations

import httpx

from pipelines.config import get_settings


class TelegramError(RuntimeError):
    pass


class ChatUnavailable(TelegramError):
    """Người dùng đã chặn bot hoặc xoá chat (403/400): nên tắt đăng ký của họ."""


class TelegramSender:
    def __init__(self, token: str | None = None, client: httpx.Client | None = None):
        self.token = token if token is not None else get_settings().telegram_bot_token
        if not self.token:
            raise TelegramError("Chưa có TELEGRAM_BOT_TOKEN trong .env")
        self.client = client or httpx.Client(timeout=20)

    def send(self, chat_id: int, text: str) -> None:
        resp = self.client.post(
            f"https://api.telegram.org/bot{self.token}/sendMessage",
            json={"chat_id": chat_id, "text": text, "parse_mode": "HTML",
                  "disable_web_page_preview": True},
        )
        if resp.status_code == 403 or (
            resp.status_code == 400 and "chat not found" in resp.text.lower()
        ):
            raise ChatUnavailable(f"chat {chat_id}: {resp.status_code}")
        if resp.status_code != 200:
            # Không đưa URL (có token) vào thông báo lỗi
            raise TelegramError(f"sendMessage lỗi {resp.status_code}: {resp.text[:200]}")
