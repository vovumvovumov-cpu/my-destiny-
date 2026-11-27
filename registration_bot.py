"""Telegram bot + private API for registration in our own app only.

Virtual numbers are app identifiers, NOT real phone numbers and cannot receive SMS.
The app backend must call this API; never expose APP_API_SECRET in browser/mobile code.
"""
import asyncio
import hashlib
import logging
import os
import secrets
import sqlite3
import threading
import time

from flask import Flask, jsonify, request
from telegram import InlineKeyboardButton, InlineKeyboardMarkup, Update
from telegram.ext import Application, CallbackQueryHandler, CommandHandler, ContextTypes

logging.basicConfig(level=logging.INFO)
log = logging.getLogger("registration-bot")

DB_PATH = os.getenv("REGISTRATION_DB", "registration.sqlite3")
BOT_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN", "")
APP_API_SECRET = os.getenv("APP_API_SECRET", "")
CODE_TTL = 300
CODE_COOLDOWN = 60

api = Flask(__name__)
bot_app = None
bot_loop = None
db_lock = threading.Lock()


def connect():
    con = sqlite3.connect(DB_PATH, timeout=20)
    con.row_factory = sqlite3.Row
    return con


def init_db():
    with connect() as con:
        con.execute("""CREATE TABLE IF NOT EXISTS users (
            telegram_id INTEGER PRIMARY KEY,
            virtual_number TEXT NOT NULL UNIQUE,
            created_at INTEGER NOT NULL
        )""")
        con.execute("""CREATE TABLE IF NOT EXISTS codes (
            virtual_number TEXT PRIMARY KEY,
            code_hash TEXT NOT NULL,
            expires_at INTEGER NOT NULL,
            sent_at INTEGER NOT NULL,
            attempts INTEGER NOT NULL DEFAULT 0
        )""")


def make_number(con):
    # A clearly marked in-app identifier, not a dialable phone number.
    while True:
        number = "+7 777 APP " + f"{secrets.randbelow(10**7):07d}"
        exists = con.execute(
            "SELECT 1 FROM users WHERE virtual_number=?", (number,)
        ).fetchone()
        if not exists:
            return number


def get_or_create_number(telegram_id):
    with db_lock, connect() as con:
        row = con.execute(
            "SELECT virtual_number FROM users WHERE telegram_id=?",
            (telegram_id,),
        ).fetchone()
        if row:
            return row["virtual_number"]
        number = make_number(con)
        con.execute(
            "INSERT INTO users VALUES (?, ?, ?)",
            (telegram_id, number, int(time.time())),
        )
        return number


def telegram_id_for_number(number):
    with connect() as con:
        row = con.execute(
            "SELECT telegram_id FROM users WHERE virtual_number=?", (number,)
        ).fetchone()
        return row["telegram_id"] if row else None


async def deliver_code(number, code):
    chat_id = telegram_id_for_number(number)
    if chat_id is None:
        raise ValueError("Номер не найден. Сначала нажмите /start в боте.")
    await bot_app.bot.send_message(
        chat_id=chat_id,
        text=f"🔐 Код для регистрации в нашем приложении: {code}\n"
             f"Код действует 5 минут. Никому его не сообщайте.",
    )


def issue_code(number):
    chat_id = telegram_id_for_number(number)
    if chat_id is None:
        raise ValueError("Номер не найден. Сначала нажмите /start в боте.")
    now = int(time.time())
    with db_lock, connect() as con:
        old = con.execute(
            "SELECT sent_at FROM codes WHERE virtual_number=?", (number,)
        ).fetchone()
        if old and now - old["sent_at"] < CODE_COOLDOWN:
            raise RuntimeError("Подождите минуту перед новым кодом.")
        code = f"{secrets.randbelow(100000):05d}"
        digest = hashlib.sha256(code.encode()).hexdigest()
        con.execute(
            """INSERT OR REPLACE INTO codes
               (virtual_number, code_hash, expires_at, sent_at, attempts)
               VALUES (?, ?, ?, ?, 0)""",
            (number, digest, now + CODE_TTL, now),
        )
    future = asyncio.run_coroutine_threadsafe(deliver_code(number, code), bot_loop)
    try:
        future.result(timeout=20)
    except Exception:
        with db_lock, connect() as con:
            con.execute("DELETE FROM codes WHERE virtual_number=?", (number,))
        raise
    return True


def menu():
    return InlineKeyboardMarkup([
        [InlineKeyboardButton("📱 Получить мой виртуальный номер", callback_data="number")],
        [InlineKeyboardButton("🔑 Получить код для нашего приложения", callback_data="code")],
    ])


async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    number = get_or_create_number(update.effective_user.id)
    await update.effective_message.reply_text(
        "Привет! Это регистрационный бот нашего приложения.\n\n"
        f"Твой виртуальный номер: {number}\n\n"
        "ВНИМАНИЕ: это внутренний идентификатор приложения, "
        "не настоящий телефон и не принимает SMS.",
        reply_markup=menu(),
    )


async def my_number(update: Update, context: ContextTypes.DEFAULT_TYPE):
    number = get_or_create_number(update.effective_user.id)
    await update.effective_message.reply_text(
        f"Твой виртуальный номер: {number}\n"
        "Это только идентификатор внутри нашего приложения, не телефон."
    )


async def code_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    number = get_or_create_number(update.effective_user.id)
    try:
        issue_code(number)
        await update.effective_message.reply_text(
            "Код отправлен сюда в чат. Введи его в нашем приложении."
        )
    except RuntimeError as exc:
        await update.effective_message.reply_text(str(exc))
    except Exception:
        log.exception("Could not issue code")
        await update.effective_message.reply_text("Не удалось отправить код. Попробуй позже.")


async def buttons(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    number = get_or_create_number(query.from_user.id)
    if query.data == "number":
        await query.message.reply_text(
            f"Твой виртуальный номер: {number}\n"
            "Это идентификатор только для нашего приложения, не настоящий телефон."
        )
    elif query.data == "code":
        try:
            issue_code(number)
            await query.message.reply_text("Код отправлен в этот чат. Введи его в приложении.")
        except RuntimeError as exc:
            await query.message.reply_text(str(exc))
        except Exception:
            log.exception("Could not issue code from button")
            await query.message.reply_text("Не удалось отправить код. Попробуй позже.")


def authorized():
    supplied = request.headers.get("X-App-Secret", "")
    return bool(APP_API_SECRET) and secrets.compare_digest(supplied, APP_API_SECRET)


@api.post("/api/request-code")
def request_code():
    if not authorized():
        return jsonify(error="Unauthorized"), 401
    data = request.get_json(silent=True) or {}
    number = str(data.get("number", "")).strip()
    if not number:
        return jsonify(error="number is required"), 400
    try:
        issue_code(number)
        return jsonify(ok=True, message="Код отправлен в Telegram")
    except ValueError as exc:
        return jsonify(error=str(exc)), 404
    except RuntimeError as exc:
        return jsonify(error=str(exc)), 429
    except Exception:
        log.exception("API code delivery failed")
        return jsonify(error="Не удалось отправить код"), 502


@api.post("/api/verify")
def verify_code():
    if not authorized():
        return jsonify(error="Unauthorized"), 401
    data = request.get_json(silent=True) or {}
    number = str(data.get("number", "")).strip()
    code = str(data.get("code", "")).strip()
    if len(code) != 5 or not code.isdigit():
        return jsonify(error="Код должен состоять из 5 цифр"), 400

    now = int(time.time())
    with db_lock, connect() as con:
        row = con.execute(
            "SELECT * FROM codes WHERE virtual_number=?", (number,)
        ).fetchone()
        if not row or row["expires_at"] < now or row["attempts"] >= 5:
            con.execute("DELETE FROM codes WHERE virtual_number=?", (number,))
            return jsonify(ok=False, error="Код истёк или больше недействителен"), 400
        digest = hashlib.sha256(code.encode()).hexdigest()
        if not secrets.compare_digest(digest, row["code_hash"]):
            con.execute(
                "UPDATE codes SET attempts=attempts+1 WHERE virtual_number=?",
                (number,),
            )
            return jsonify(ok=False, error="Неверный код"), 400
        con.execute("DELETE FROM codes WHERE virtual_number=?", (number,))
    return jsonify(ok=True, verified=True)


async def run_bot():
    global bot_app, bot_loop
    bot_loop = asyncio.get_running_loop()
    bot_app = Application.builder().token(BOT_TOKEN).build()
    bot_app.add_handler(CommandHandler("start", start))
    bot_app.add_handler(CommandHandler("my_number", my_number))
    bot_app.add_handler(CommandHandler("code", code_command))
    bot_app.add_handler(CallbackQueryHandler(buttons))
    await bot_app.initialize()
    await bot_app.start()
    await bot_app.updater.start_polling()
    log.info("Telegram bot polling started")
    await asyncio.Event().wait()


def bot_thread():
    asyncio.run(run_bot())


if __name__ == "__main__":
    if not BOT_TOKEN:
        raise RuntimeError("Set TELEGRAM_BOT_TOKEN in environment variables.")
    if not APP_API_SECRET:
        raise RuntimeError("Set APP_API_SECRET to a long random secret.")
    init_db()
    threading.Thread(target=bot_thread, daemon=True).start()
    port = int(os.getenv("PORT", "5000"))
    api.run(host="0.0.0.0", port=port, threaded=True)
