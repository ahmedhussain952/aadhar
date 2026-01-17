# JOIN @REDX_64
import os
import re
import time
import logging
import requests
from collections import defaultdict
from telegram import Update, ForceReply
from telegram.ext import (
    ApplicationBuilder,
    CommandHandler,
    MessageHandler,
    ContextTypes,
    filters,
)

# === CONFIGURATION ===
TELEGRAM_TOKEN ="8524636877:AAHz73Z2SdjUoTotM9W-NkYn_1v1nRUvIUE"  # set this in env
API_ENDPOINT = "Enter Your Api"
API_KEY = os.environ.get("MY_API_KEY", "fxt")
ALLOWED_CHAT_IDS = {Chat Id}  # replace with your Telegram chat ID
RATE_LIMIT_SECONDS = 5

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

last_call_time = defaultdict(lambda: 0)
pending_consent = {}
AADHAAR_RE = re.compile(r'^\d{12}$')


def allowed_chat(func):
    async def wrapper(update: Update, context: ContextTypes.DEFAULT_TYPE):
        chat_id = update.effective_chat.id
        if ALLOWED_CHAT_IDS and chat_id not in ALLOWED_CHAT_IDS:
            await update.message.reply_text("❌ Access denied. Your chat ID is not authorized.")
            return
        return await func(update, context)
    return wrapper


async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text(
        "👋 Welcome!\nUse /get <12-digit Aadhaar> to request info.\n"
        "You’ll need to CONFIRM before lookup."
    )


@allowed_chat
async def get_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    chat_id = update.effective_chat.id
    args = context.args
    if not args:
        await update.message.reply_text("Usage: /get <12-digit Aadhaar number>")
        return

    aadhaar = args[0].strip()
    if not AADHAAR_RE.match(aadhaar):
        await update.message.reply_text("⚠️ Invalid format. Aadhaar must be 12 digits.")
        return

    now = time.time()
    if now - last_call_time[chat_id] < RATE_LIMIT_SECONDS:
        wait = int(RATE_LIMIT_SECONDS - (now - last_call_time[chat_id])) + 1
        await update.message.reply_text(f"⏳ Wait {wait}s before next request.")
        return

    pending_consent[chat_id] = aadhaar
    await update.message.reply_text(
        f"You asked to lookup `{aadhaar}`.\n\n"
        "Type *CONFIRM* to continue or *CANCEL* to stop.",
        parse_mode="Markdown",
        reply_markup=ForceReply(selective=True),
    )


@allowed_chat
async def text_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
    chat_id = update.effective_chat.id
    text = update.message.text.strip().upper()

    if chat_id not in pending_consent:
        return

    if text == "CANCEL":
        pending_consent.pop(chat_id, None)
        await update.message.reply_text("❌ Request cancelled.")
        return
    elif text != "CONFIRM":
        await update.message.reply_text("Type CONFIRM or CANCEL.")
        return

    aadhaar = pending_consent.pop(chat_id, None)
    if not aadhaar:
        await update.message.reply_text("⚠️ No pending request.")
        return

    now = time.time()
    if now - last_call_time[chat_id] < RATE_LIMIT_SECONDS:
        await update.message.reply_text("Rate limit active. Try again shortly.")
        return

    last_call_time[chat_id] = now
    await update.message.reply_text("🔍 Fetching data...")

    try:
        params = {"aadhaar": aadhaar, "key": API_KEY}
        resp = requests.get(API_ENDPOINT, params=params, timeout=15)
        data = resp.json()
    except Exception as e:
        await update.message.reply_text(f"❌ API error: {e}")
        return

    # Only show minimal safe info
    safe_output = []
    if isinstance(data, dict):
        for k in ("status", "masked_aadhaar", "error"):
            if k in data:
                safe_output.append(f"{k.capitalize()}: {data[k]}")

    if not safe_output:
        await update.message.reply_text("✅ Request complete. (No public-safe data to display.)")
    else:
        await update.message.reply_text("\n".join(safe_output))


async def help_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text("/get <aadhaar>\nCONFIRM or CANCEL to continue.")


# === MAIN ===
def main():
    if not TELEGRAM_TOKEN:
        print("❌ Please set TELEGRAM_BOT_TOKEN environment variable.")
        return

    app = ApplicationBuilder().token(TELEGRAM_TOKEN).build()

    app.add_handler(CommandHandler("start", start))
    app.add_handler(CommandHandler("help", help_command))
    app.add_handler(CommandHandler("get", get_command))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, text_handler))

    print("🤖 Bot started. Press Ctrl+C to stop.")
    app.run_polling()


if __name__ == "__main__":
    main()