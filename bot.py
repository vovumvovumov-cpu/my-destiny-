import os
import logging

from telegram import InlineKeyboardButton, InlineKeyboardMarkup, Update
from telegram.ext import (
    Application,
    CallbackQueryHandler,
    CommandHandler,
    ContextTypes,
)

logging.basicConfig(
    format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    level=logging.INFO,
)
logger = logging.getLogger(__name__)

# Это игровой идентификатор внутри нашего приложения, а не реальный номер
# телефона: он не подключён к мобильной сети и не принимает SMS.
OWNER_GAME_NUMBER = "+7 777 77 77"

WELCOME = (
    "Добро пожаловать в магазин!\n\n"
    "Выберите раздел ниже. Каталог пока демонстрационный: "
    "поставщик, наличие и оплата ещё не подключены."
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
    "free": (
        "🎁 Бесплатный номер\n\n"
        "Бесплатные номера пока недоступны: поставщик не подключён."
    ),
    "anonymous": (
        "📱 Анонимные номера\n\n"
        "Каталог и цены появятся после подключения легального поставщика. "
        "Использование номеров должно соответствовать правилам операторов "
        "и применимым законам."
    ),
    "short": (
        "⚡ Короткие номера +777\n\n"
        "Каталог пока пуст. +777 здесь — название раздела, а не подтверждение "
        "существования или доступности такого телефонного диапазона. "
        "Формат и наличие нужно проверить у легального поставщика."
    ),
    "nft": (
        "💎 NFT-юзернеймы\n\n"
        "Каталог NFT-юзернеймов пока не подключён. Предложения появятся "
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


async def buttons(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    query = update.callback_query
    await query.answer()

    if query.data == "menu":
        await query.edit_message_text(WELCOME, reply_markup=MENU)
        return

    text = SECTIONS.get(query.data)
    if text is None:
        await query.edit_message_text(
            "Неизвестный раздел. Нажмите /start, чтобы открыть меню.",
            reply_markup=BACK,
        )
        return

    await query.edit_message_text(text, reply_markup=BACK)


def main() -> None:
    token = os.environ.get("TELEGRAM_BOT_TOKEN")
    if not token:
        raise RuntimeError(
            "Set TELEGRAM_BOT_TOKEN in the hosting platform environment."
        )

    app = Application.builder().token(token).build()
    app.add_handler(CommandHandler("start", start))
    app.add_handler(CommandHandler("my_number", my_number))
    app.add_handler(CallbackQueryHandler(buttons))
    logger.info("Shop bot is starting.")
    app.run_polling()


if __name__ == "__main__":
    main()
