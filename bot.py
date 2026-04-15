import os
import yt_dlp
import asyncio
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import ApplicationBuilder, MessageHandler, CallbackQueryHandler, ContextTypes, filters

BOT_TOKEN = "7981233131:AAHmu4mnPNsBDbqCgwSl_k2z5u6r_-HStoo"

user_data = {}

# ----------------------------
# STEP 1: receive link
# ----------------------------
async def handle_message(update: Update, context: ContextTypes.DEFAULT_TYPE):
    url = update.message.text
    user_id = update.effective_user.id

    if "youtube.com" not in url and "youtu.be" not in url:
        await update.message.reply_text("Send a valid YouTube link.")
        return

    user_data[user_id] = url

    keyboard = [
        [
            InlineKeyboardButton("360p", callback_data="360"),
            InlineKeyboardButton("720p", callback_data="720"),
            InlineKeyboardButton("1080p", callback_data="1080"),
        ]
    ]

    await update.message.reply_text(
        "Choose quality:",
        reply_markup=InlineKeyboardMarkup(keyboard)
    )

# ----------------------------
# STEP 2: download progress
# ----------------------------
async def download_with_progress(url, format_code, message, context):

    progress_msg = await message.edit_text("Starting download... 0%")

    def hook(d):
        if d["status"] == "downloading":
            percent = d.get("_percent_str", "0%").strip()
            asyncio.run_coroutine_threadsafe(
                progress_msg.edit_text(f"Downloading...\n{percent}"),
                context.application.loop
            )

    ydl_opts = {
        "format": f"best[height<={format_code}]",
        "outtmpl": "video.%(ext)s",
        "progress_hooks": [hook],
        "quiet": True
    }

    with yt_dlp.YoutubeDL(ydl_opts) as ydl:
        ydl.download([url])

    return progress_msg

# ----------------------------
# STEP 3: button click
# ----------------------------
async def button_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()

    user_id = query.from_user.id
    url = user_data.get(user_id)

    if not url:
        await query.edit_message_text("Send the link again.")
        return

    quality = query.data

    msg = await query.edit_message_text("Preparing download...")

    try:
        await download_with_progress(url, quality, msg, context)

        await msg.edit_text("Uploading...")

        # find downloaded file
        for file in os.listdir():
            if file.startswith("video"):
                with open(file, "rb") as f:
                    await context.bot.send_video(chat_id=user_id, video=f)
                os.remove(file)

        await msg.edit_text("Done ✅")

    except Exception as e:
        await msg.edit_text(f"Error: {e}")

# ----------------------------
# START BOT
# ----------------------------
app = ApplicationBuilder().token(BOT_TOKEN).build()

app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, handle_message))
app.add_handler(CallbackQueryHandler(button_handler))

app.run_polling()