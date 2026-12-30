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

# نگاشت: شناسه پیام ادمین -> آیدی چت کاربر
pending_requests: dict[int, int] = {}

# ذخیره موقت نماد هر کاربر تا وقتی تایم‌فریم را انتخاب کند
user_symbols: dict[int, str] = {}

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

# دکمه‌های تایم‌فریم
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
    """ساخت کیبورد شیشه‌ای تایم‌فریم‌ها."""
    keyboard = []
    for label, code in TIMEFRAMES:
        keyboard.append([
            InlineKeyboardButton(
                label,
                callback_data=f"tf|{symbol}|{code}"
            )
        ])
    return InlineKeyboardMarkup(keyboard)


async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text(WELCOME_MSG, parse_mode="Markdown")


async def handle_user_message(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """کاربر نماد می‌فرستد → دکمه‌های تایم‌فریم نمایش داده می‌شود."""
    user_msg = update.message
    user_chat_id = user_msg.chat_id
    symbol = user_msg.text.strip()

    # ذخیره نماد برای این کاربر
    user_symbols[user_chat_id] = symbol

    await user_msg.reply_text(
        f"🔹 نماد: `{symbol}`\n\n"
        "لطفاً تایم‌فریم مورد نظر را انتخاب کنید:",
        reply_markup=timeframe_keyboard(symbol),
        parse_mode="Markdown",
    )


async def handle_timeframe_choice(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """کاربر روی تایم‌فریم کلیک می‌کند."""
    query = update.callback_query
    await query.answer()

    data = query.data  # مثال: tf|BTC/USDT|1H
    try:
        _, symbol, tf_code = data.split("|")
    except ValueError:
        return

    user_chat_id = query.message.chat_id

    # حذف کیبورد از پیام قبلی
    await query.edit_message_text(
        f"✅ نماد: `{symbol}`\n"
        f"⏱ تایم‌فریم: `{tf_code}`\n\n"
        f"{THINKING_MSG}",
        parse_mode="Markdown",
    )

    # فوروارد به ادمین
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
    logger.info(
        f"درخواست از کاربر {user_chat_id} فوروارد شد: {symbol} | {tf_code}"
    )

    # پاک کردن نماد ذخیره‌شده
    user_symbols.pop(user_chat_id, None)


async def handle_admin_reply(update: Update, context: ContextTypes.DEFAULT_TYPE):
    msg = update.message

    if msg.chat_id != ADMIN_ID or not msg.reply_to_message:
        return

    replied_msg_id = msg.reply_to_message.message_id
    user_chat_id = pending_requests.get(replied_msg_id)

    if user_chat_id is None:
        await msg.reply_text("⚠️ این پیام به هیچ درخواست فعالی متصل نیست.")
        return

    try:
        await context.bot.send_message(
            chat_id=user_chat_id,
            text=msg.text,
        )
        await msg.reply_text("✅ تحلیل با موفقیت برای کاربر ارسال شد.")
        del pending_requests[replied_msg_id]
    except Exception as e:
        logger.error(f"ارسال تحلیل به کاربر {user_chat_id} ناموفق بود: {e}")
        await msg.reply_text(f"❌ ارسال ناموفق بود: {e}")


def main():
    app = ApplicationBuilder().token(BOT_TOKEN).build()

    app.add_handler(CommandHandler("start", start))

    # هندلر کلیک روی تایم‌فریم
    app.add_handler(CallbackQueryHandler(handle_timeframe_choice, pattern="^tf\\|"))

    # هندلر پاسخ ادمین
    app.add_handler(
        MessageHandler(
            filters.TEXT & filters.REPLY & filters.Chat(ADMIN_ID),
            handle_admin_reply,
        )
    )

    # هندلر پیام‌های کاربران عادی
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
