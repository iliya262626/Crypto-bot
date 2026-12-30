import os
import logging
from telegram import Update
from telegram.ext import (
    ApplicationBuilder,
    MessageHandler,
    CommandHandler,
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

THINKING_MSG = "⏳ تحلیل تا لحظاتی دیگر برای شما ارسال می‌شود، لطفاً صبور باشید 🌹"

WELCOME_MSG = (
    "👋 سلام! به ربات تحلیل رمزارز خوش آمدید.\n\n"
    "🔹 برای دریافت تحلیل، نماد مورد نظر خود را ارسال کنید.\n"
    "مثال:\n"
    "• `BTC/USDT`\n"
    "• `ETH/USDT`\n"
    "• `BTC.D`\n\n"
    "📊 تحلیل شما در کوتاه‌ترین زمان ممکن ارسال می‌شود."
)


async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """پیام خوش‌آمدگویی وقتی کاربر /start می‌زند."""
    await update.message.reply_text(WELCOME_MSG, parse_mode="Markdown")


async def handle_user_message(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user_msg = update.message
    user_chat_id = user_msg.chat_id
    symbol = user_msg.text.strip()

    await user_msg.reply_text(THINKING_MSG)

    forwarded = await context.bot.send_message(
        chat_id=ADMIN_ID,
        text=(
            "📩 درخواست جدید تحلیل\n\n"
            f"نماد: {symbol}\n"
            f"آیدی کاربر: `{user_chat_id}`\n\n"
            "برای ارسال تحلیل، روی همین پیام Reply کنید."
        ),
        parse_mode="Markdown",
    )

    pending_requests[forwarded.message_id] = user_chat_id
    logger.info(
        f"درخواست از کاربر {user_chat_id} فوروارد شد. شناسه پیام ادمین: {forwarded.message_id}"
    )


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

    # هندلر /start
    app.add_handler(CommandHandler("start", start))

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
