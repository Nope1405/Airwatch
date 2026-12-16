"""Bot Telegram AirWatch VN (long polling).

Chạy:  .\\.venv\\Scripts\\python -m app.bot.main      (cần TELEGRAM_BOT_TOKEN trong .env)
Bot chỉ trả lời lệnh; cảnh báo do job app.alerts.job gửi sau mỗi lần pipeline chạy.
"""

from __future__ import annotations

import asyncio
import logging
from collections import defaultdict
from functools import partial
from typing import Any

from telegram import BotCommand, InlineKeyboardButton, InlineKeyboardMarkup, Update
from telegram.constants import ParseMode
from telegram.ext import (
    Application,
    CallbackQueryHandler,
    CommandHandler,
    ContextTypes,
)

from app import repository
from app.bot import messages
from app.db import app_session
from app.dwh import Dwh
from pipelines.config import get_settings

log = logging.getLogger("airwatch.bot")

REGIONS = {"Bac": "Miền Bắc", "Trung": "Miền Trung", "Nam": "Miền Nam"}
COMMANDS = [
    ("subscribe", "Chọn tỉnh theo dõi"),
    ("now", "Chỉ số hiện tại"),
    ("forecast", "Dự báo các ngày tới"),
    ("threshold", "Đặt ngưỡng cảnh báo, ví dụ /threshold 100"),
    ("quiet", "Giờ yên tĩnh, ví dụ /quiet 22 6"),
    ("list", "Tỉnh đang theo dõi"),
    ("unsubscribe", "Bỏ theo dõi"),
    ("help", "Hướng dẫn"),
]


class Catalog:
    """Danh sách tỉnh (ít thay đổi), nạp một lần khi bot khởi động."""

    def __init__(self, dwh: Dwh):
        rows = dwh.locations()
        self.names = {r["location_id"]: r["province_name"] for r in rows}
        self.by_region: dict[str, list[tuple[str, str]]] = defaultdict(list)
        for r in sorted(rows, key=lambda r: r["province_name"]):
            self.by_region[r["region"]].append((r["location_id"], r["province_name"]))


def _db(fn, *args: Any):
    """Chạy hàm repository với một session riêng, trong thread để không chặn event loop."""
    def run():
        with app_session() as session:
            return fn(session, *args)
    return asyncio.to_thread(run)


async def _reply(update: Update, text: str, markup: InlineKeyboardMarkup | None = None) -> None:
    await update.effective_message.reply_text(
        text, parse_mode=ParseMode.HTML, reply_markup=markup, disable_web_page_preview=True)


def _grid(buttons: list[InlineKeyboardButton], cols: int = 2) -> list[list[InlineKeyboardButton]]:
    return [buttons[i:i + cols] for i in range(0, len(buttons), cols)]


def _region_keyboard() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup([[InlineKeyboardButton(name, callback_data=f"reg:{code}")
                                  for code, name in REGIONS.items()]])


# ---------------------------------------------------------------- lệnh
async def start(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    chat = update.effective_chat
    user = update.effective_user
    name = user.full_name if user else None

    def create(session):
        repository.get_or_create_user(session, chat.id, name)
        session.commit()

    await _db(create)
    await _reply(update, messages.HELP)
    await _reply(update, "Bắt đầu bằng cách chọn vùng:", _region_keyboard())


async def help_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    await _reply(update, messages.HELP)


async def subscribe_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    await _reply(update, "Chọn vùng:", _region_keyboard())


async def on_region(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    query = update.callback_query
    await query.answer()
    catalog: Catalog = context.bot_data["catalog"]
    region = query.data.split(":", 1)[1]
    buttons = [InlineKeyboardButton(name, callback_data=f"sub:{loc}")
               for loc, name in catalog.by_region.get(region, [])]
    keyboard = _grid(buttons) + [[InlineKeyboardButton("« Chọn vùng khác",
                                                       callback_data="regions")]]
    await query.edit_message_text(f"{REGIONS.get(region, region)}: chọn tỉnh/thành",
                                  reply_markup=InlineKeyboardMarkup(keyboard))


async def on_regions(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    query = update.callback_query
    await query.answer()
    await query.edit_message_text("Chọn vùng:", reply_markup=_region_keyboard())


async def on_subscribe(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    query = update.callback_query
    catalog: Catalog = context.bot_data["catalog"]
    location_id = query.data.split(":", 1)[1]
    if location_id not in catalog.names:
        await query.answer("Không tìm thấy tỉnh này", show_alert=True)
        return
    name = update.effective_user.full_name if update.effective_user else None
    sub = await _db(partial(repository.subscribe, chat_id=update.effective_chat.id,
                            location_id=location_id, display_name=name))
    await query.answer("Đã theo dõi")
    await query.edit_message_text(
        f"✅ Đã theo dõi <b>{catalog.names[location_id]}</b>. Bot nhắn khi AQI vượt "
        f"{sub.aqi_threshold}.\nTheo dõi thêm: /subscribe · Đổi ngưỡng: /threshold",
        parse_mode=ParseMode.HTML)


async def unsubscribe_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    catalog: Catalog = context.bot_data["catalog"]
    subs = await _db(repository.active_subscriptions, update.effective_chat.id)
    if not subs:
        await _reply(update, "Bạn chưa theo dõi tỉnh nào.")
        return
    buttons = [InlineKeyboardButton(f"✖ {catalog.names.get(s.location_id, s.location_id)}",
                                    callback_data=f"uns:{s.location_id}") for s in subs]
    await _reply(update, "Bỏ theo dõi tỉnh nào?", InlineKeyboardMarkup(_grid(buttons)))


async def on_unsubscribe(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    query = update.callback_query
    catalog: Catalog = context.bot_data["catalog"]
    location_id = query.data.split(":", 1)[1]
    done = await _db(repository.unsubscribe, update.effective_chat.id, location_id)
    await query.answer()
    name = catalog.names.get(location_id, location_id)
    await query.edit_message_text(f"Đã bỏ theo dõi {name}." if done else
                                  f"Bạn không còn theo dõi {name}.")


async def list_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    catalog: Catalog = context.bot_data["catalog"]
    subs = await _db(repository.active_subscriptions, update.effective_chat.id)
    await _reply(update, messages.format_subscriptions([
        (catalog.names.get(s.location_id, s.location_id), s.aqi_threshold,
         s.quiet_start_hour, s.quiet_end_hour) for s in subs]))


async def threshold_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    value = messages.parse_threshold(context.args or [])
    if value is None:
        await _reply(update, "Cách dùng: <code>/threshold 100</code> (số từ 0 đến 500). "
                             "Gợi ý: 100 cho người khoẻ, 50 nếu có trẻ nhỏ hoặc bệnh hô hấp.")
        return
    n = await _db(repository.set_threshold, update.effective_chat.id, value)
    await _reply(update, f"Đã đặt ngưỡng {value} cho {n} tỉnh." if n else
                 "Bạn chưa theo dõi tỉnh nào. Gõ /subscribe trước.")


async def quiet_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    hours = messages.parse_quiet(context.args or [])
    if hours is None:
        await _reply(update, "Cách dùng: <code>/quiet 22 6</code> (không nhắn từ 22h đến 6h) "
                             "hoặc <code>/quiet off</code>.")
        return
    n = await _db(repository.set_quiet_hours, update.effective_chat.id, *hours)
    if not n:
        await _reply(update, "Bạn chưa theo dõi tỉnh nào. Gõ /subscribe trước.")
    elif hours[0] == hours[1]:
        await _reply(update, "Đã tắt giờ yên tĩnh.")
    else:
        await _reply(update, f"Sẽ không nhắn từ {hours[0]}h đến {hours[1]}h. "
                             "Nếu khi đó AQI vẫn cao, bot nhắn sau giờ yên tĩnh.")


async def now_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    dwh: Dwh = context.bot_data["dwh"]
    subs = await _db(repository.active_subscriptions, update.effective_chat.id)
    rows = await asyncio.to_thread(dwh.latest)
    if subs:
        wanted = {s.location_id for s in subs}
        await _reply(update, messages.format_now([r for r in rows if r["location_id"] in wanted]))
    else:
        await _reply(update, messages.format_now(rows[:5], "5 tỉnh ô nhiễm nhất lúc này")
                     + "\n\nGõ /subscribe để theo dõi tỉnh của bạn.")


async def forecast_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    dwh: Dwh = context.bot_data["dwh"]
    catalog: Catalog = context.bot_data["catalog"]
    subs = await _db(repository.active_subscriptions, update.effective_chat.id)
    if not subs:
        await _reply(update, "Gõ /subscribe để chọn tỉnh trước.")
        return
    parts = []
    for s in subs[:5]:
        rows = await asyncio.to_thread(dwh.forecast, s.location_id, 120)
        parts.append(messages.format_forecast(catalog.names.get(s.location_id, s.location_id),
                                              rows))
    await _reply(update, "\n\n".join(parts) + "\n\n" + messages.ATTRIBUTION)


async def on_error(update: object, context: ContextTypes.DEFAULT_TYPE) -> None:
    log.error("Lỗi khi xử lý update", exc_info=context.error)
    if isinstance(update, Update) and update.effective_message:
        await update.effective_message.reply_text("Có lỗi, bạn thử lại sau ít phút nhé.")


async def _post_init(application: Application) -> None:
    await application.bot.set_my_commands([BotCommand(c, d) for c, d in COMMANDS])


def build_application(token: str, dwh: Dwh | None = None) -> Application:
    dwh = dwh or Dwh()
    application = Application.builder().token(token).post_init(_post_init).build()
    application.bot_data["dwh"] = dwh
    application.bot_data["catalog"] = Catalog(dwh)
    for name, handler in [
        ("start", start), ("help", help_cmd), ("subscribe", subscribe_cmd),
        ("unsubscribe", unsubscribe_cmd), ("list", list_cmd), ("threshold", threshold_cmd),
        ("quiet", quiet_cmd), ("now", now_cmd), ("forecast", forecast_cmd),
    ]:
        application.add_handler(CommandHandler(name, handler))
    application.add_handler(CallbackQueryHandler(on_region, pattern=r"^reg:"))
    application.add_handler(CallbackQueryHandler(on_regions, pattern=r"^regions$"))
    application.add_handler(CallbackQueryHandler(on_subscribe, pattern=r"^sub:"))
    application.add_handler(CallbackQueryHandler(on_unsubscribe, pattern=r"^uns:"))
    application.add_error_handler(on_error)
    return application


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")
    logging.getLogger("httpx").setLevel(logging.WARNING)  # URL chứa token bot
    token = get_settings().telegram_bot_token
    if not token:
        raise SystemExit("Chưa có TELEGRAM_BOT_TOKEN trong .env (tạo bot qua @BotFather)")
    log.info("Bot đang chạy (Ctrl+C để dừng)")
    build_application(token).run_polling(allowed_updates=Update.ALL_TYPES)


if __name__ == "__main__":
    main()
