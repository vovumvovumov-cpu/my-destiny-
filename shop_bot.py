import os
import logging

from telegram import InlineKeyboardButton, InlineKeyboardMarkup, Update
from telegram.ext import Application, CallbackQueryHandler, CommandHandler, ContextTypes

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# Игровой идентификатор владельца, не реальный номер телефона и не SMS-линия.
OWNER_GAME_NUMBER = "+7 777 77 77"

WELCOME = (
    "Добро пожаловать в магазин!\n\n"
    "Выберите раздел. Каталог пока демонстрационный: поставщик, "
    "наличие и оплата ещё не подключены."
)
MENU = InlineKeyboardMarkup([
    [InlineKeyboardButton("🎁 Получить бесплатный номер", callback_data="free")],
    [InlineKeyboardButton("📱 Купить анонимный номер", callback_data="anonymous")],
    [InlineKeyboardButton("⚡ Купить короткий номер +777", callback_data="short")],
    [InlineKeyboardButton("💎 Купить NFT-юзернейм", callback_data="nft")],
])
BACK = InlineKeyboardMarkup([
    [InlineKeyboardButton("⬅️ Назад в меню", callback_data="menu")]
])
SECTIONS = {
    "free": "🎁 Бесплатный номер\n\nПока недоступно: поставщик не подключён.",
    "anonymous": (
        "📱 Анонимные номера\n\nКаталог и цены появятся после подключения "
        "легального поставщика. Использование номеров должно соответствовать "
        "правилам операторов и применимым законам."
    ),
    "short": (
        "⚡ Короткие номера +777\n\nКаталог пока пуст. +777 здесь — название "
        "раздела, а не подтверждение существования или доступности такого "
        "телефонного диапазона. Формат и наличие нужно проверить у "
        "легального поставщика."
    ),
    "nft": (
        "💎 NFT-юзернеймы\n\nКаталог пока не подключён. Предложения появятся "
        "после настройки источника данных."
    ),
}


async def start(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    await update.effective_message.reply_text(WELCOME, reply_markup=MENU)


async def my_number(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    owner_id = os.environ.get("OWNER_TELEGRAM_ID", "").strip()
    if not owner_id or not owner_id.isdigit():
        await update.effective_message.reply_text(
            "Игровой номер владельца ещё не активирован. "
            "Добавьте OWNER_TELEGRAM_ID в настройки хостинга."
        )
        return
    if str(update.effective_user.id) != owner_id:
        await update.effective_message.reply_text(
            "Эта команда доступна только владельцу приложения."
        )
        return
    await update.effective_message.reply_text(
        f"Твой закреплённый игровой номер: {OWNER_GAME_NUMBER}\n"
        "Это виртуальный игровой идентификатор, он не принимает SMS."
    )


async def on_button(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    query = update.callback_query
    await query.answer()
    if query.data == "menu":
        await query.edit_message_text(WELCOME, reply_markup=MENU)
        return
    message = SECTIONS.get(query.data, "Неизвестный раздел. Нажмите /start.")
    await query.edit_message_text(message, reply_markup=BACK)


def main() -> None:
    token = os.environ.get("TELEGRAM_BOT_TOKEN")
    if not token:
        raise RuntimeError("Set TELEGRAM_BOT_TOKEN as an environment variable.")
    app = Application.builder().token(token).build()
    app.add_handler(CommandHandler("start", start))
    app.add_handler(CommandHandler("my_number", my_number))
    app.add_handler(CallbackQueryHandler(on_button))
    logger.info("Shop bot starting")
    app.run_polling()


if __name__ == "__main__":
    main()
