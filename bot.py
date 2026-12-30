import os
import logging
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import (
    ApplicationBuilder,
    MessageHandler,
    CommandHandler,
    CallbackQueryHandler,
    ContextTypes,
    filters,
)

logging.basicConfig(
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
    level=logging.INFO,
)
logger = logging.getLogger(__name__)

BOT_TOKEN = os.environ["BOT_TOKEN"]
ADMIN_ID = int(os.environ["ADMIN_ID"])

pending_requests: dict[int, int] = {}
user_symbols: dict[int, str] = {}
known_users: set[int] = set()  # آیدی کاربران ذخیره‌شده

THINKING_MSG = "⏳ تحلیل تا لحظاتی دیگر برای شما ارسال می‌شود، لطفاً صبور باشید 🌹"

WELCOME_MSG = (
    "👋 سلام! به ربات آنالیزچی خوش آمدید.\n\n"
    "🔹 برای دریافت تحلیل، نماد مورد نظر خود را ارسال کنید.\n"
    "مثال:\n"
    "• `BTC/USDT`\n"
    "• `ETH/USDT`\n"
    "• `BTC.D`\n\n"
    "📊 تحلیل شما در کوتاه‌ترین زمان ممکن ارسال می‌شود."
)

TIMEFRAMES = [
    ("۱۵ دقیقه (15m)", "15m"),
    ("۳۰ دقیقه (30m)", "30m"),
    ("۱ ساعته (1H)", "1H"),
    ("۲ ساعته (2H)", "2H"),
    ("۴ ساعته (4H)", "4H"),
    ("روزانه (1D)", "1D"),
    ("هفتگی (1W)", "1W"),
]


def timeframe_keyboard(symbol: str) -> InlineKeyboardMarkup:
    keyboard = []
    for label, code in TIMEFRAMES:
        keyboard.append([
            InlineKeyboardButton(label, callback_data=f"tf|{symbol}|{code}")
        ])
    return InlineKeyboardMarkup(keyboard)


async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    known_users.add(update.message.chat_id)
    await update.message.reply_text(WELCOME_MSG, parse_mode="Markdown")


async def handle_user_message(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user_msg = update.message
    user_chat_id = user_msg.chat_id
    symbol = user_msg.text.strip()

    known_users.add(user_chat_id)
    user_symbols[user_chat_id] = symbol

    await user_msg.reply_text(
        f"🔹 نماد: `{symbol}`\n\nلطفاً تایم‌فریم مورد نظر را انتخاب کنید:",
        reply_markup=timeframe_keyboard(symbol),
        parse_mode="Markdown",
    )


async def handle_timeframe_choice(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    try:
        _, symbol, tf_code = query.data.split("|")
    except ValueError:
        return

    user_chat_id = query.message.chat_id
    known_users.add(user_chat_id)

    await query.edit_message_text(
        f"✅ نماد: `{symbol}`\n⏱ تایم‌فریم: `{tf_code}`\n\n{THINKING_MSG}",
        parse_mode="Markdown",
    )

    forwarded = await context.bot.send_message(
        chat_id=ADMIN_ID,
        text=(
            "📩 درخواست جدید تحلیل\n\n"
            f"نماد: `{symbol}`\n"
            f"تایم‌فریم: `{tf_code}`\n"
            f"آیدی کاربر: `{user_chat_id}`\n\n"
            "برای ارسال تحلیل، روی همین پیام Reply کنید."
        ),
        parse_mode="Markdown",
    )

    pending_requests[forwarded.message_id] = user_chat_id
    user_symbols.pop(user_chat_id, None)


async def handle_admin_reply(update: Update, context: ContextTypes.DEFAULT_TYPE):
    msg = update.message
    if msg.chat_id != ADMIN_ID or not msg.reply_to_message:
        return

    user_chat_id = pending_requests.get(msg.reply_to_message.message_id)
    if user_chat_id is None:
        await msg.reply_text("⚠️ این پیام به هیچ درخواست فعالی متصل نیست.")
        return

    try:
        await context.bot.send_message(chat_id=user_chat_id, text=msg.text)
        await msg.reply_text("✅ تحلیل ارسال شد.")
        del pending_requests[msg.reply_to_message.message_id]
    except Exception as e:
        logger.error(f"ارسال به {user_chat_id} ناموفق: {e}")
        await msg.reply_text(f"❌ ارسال ناموفق: {e}")


async def broadcast(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """ادمین پیام همگانی می‌فرستد: /broadcast متن"""
    if update.message.chat_id != ADMIN_ID:
        return
    if not context.args:
        await update.message.reply_text("⚠️ استفاده: `/broadcast متن پیام`", parse_mode="Markdown")
        return

    text = " ".join(context.args)
    sent, failed = 0, 0
    for uid in list(known_users):
        try:
            await context.bot.send_message(chat_id=uid, text=text)
            sent += 1
        except Exception as e:
            logger.warning(f"ارسال به {uid} ناموفق: {e}")
            failed += 1

    await update.message.reply_text(f"✅ ارسال شد به {sent} کاربر\n❌ ناموفق: {failed}")


async def stats(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if update.message.chat_id != ADMIN_ID:
        return
    await update.message.reply_text(
        f"📊 تعداد کاربران: {len(known_users)}\n"
        f"آیدی‌ها: {', '.join(map(str, known_users)) if known_users else 'هیچ'}"
    )


def main():
    app = ApplicationBuilder().token(BOT_TOKEN).build()

    app.add_handler(CommandHandler("start", start))
    app.add_handler(CommandHandler("broadcast", broadcast))
    app.add_handler(CommandHandler("stats", stats))
    app.add_handler(CallbackQueryHandler(handle_timeframe_choice, pattern="^tf\\|"))

    app.add_handler(
        MessageHandler(
            filters.TEXT & filters.REPLY & filters.Chat(ADMIN_ID),
            handle_admin_reply,
        )
    )
    app.add_handler(
        MessageHandler(
            filters.TEXT & ~filters.COMMAND & ~filters.Chat(ADMIN_ID),
            handle_user_message,
        )
    )

    logger.info("ربات در حال شروع است...")
    app.run_polling(drop_pending_updates=True)


if __name__ == "__main__":
    main()
