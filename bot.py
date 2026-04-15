import os
import yt_dlp
import asyncio
import time
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import ApplicationBuilder, MessageHandler, CallbackQueryHandler, ContextTypes, filters

BOT_TOKEN = os.getenv("BOT_TOKEN")
user_data = {}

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

async def button_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()

    user_id = query.from_user.id
    url = user_data.get(user_id)
    quality = query.data

    if not url:
        await query.edit_message_text("Session expired. Send the link again.")
        return

    msg = await query.edit_message_text("Starting download...")
    loop = asyncio.get_running_loop()
    last_edit_time = 0

    # Sync wrapper for the download hook
    def hook(d):
        nonlocal last_edit_time
        if d["status"] == "downloading":
            current_time = time.time()
            # Throttle Telegram message edits to every 3 seconds to avoid FloodWait
            if current_time - last_edit_time > 3:
                percent = d.get("_percent_str", "0%").strip()
                # Safely schedule the async edit
                asyncio.run_coroutine_threadsafe(
                    msg.edit_text(f"Downloading... {percent}"),
                    loop
                )
                last_edit_time = current_time

    # Unique filename to prevent multi-user clashes
    out_template = f"{user_id}_video.%(ext)s"

    ydl_opts = {
        "format": f"best[height<={quality}]",
        "outtmpl": out_template,
        "progress_hooks": [hook],
        "quiet": True
    }

    try:
        # Run the blocking yt-dlp function in a separate thread
        def run_download():
            with yt_dlp.YoutubeDL(ydl_opts) as ydl:
                ydl.download([url])

        await asyncio.to_thread(run_download)

        await msg.edit_text("Uploading to Telegram...")

        # Find and upload the specific user's file
        for file in os.listdir():
            if file.startswith(f"{user_id}_video"):
                with open(file, "rb") as f:
                    # Increase read timeout for larger video files
                    await context.bot.send_video(chat_id=user_id, video=f, read_timeout=120, write_timeout=120)
                os.remove(file)

        await msg.edit_text("Done ✅")

    except Exception as e:
        await msg.edit_text(f"Error: {e}")

# --- Render Dummy Web Server Setup ---
class DummyHandler(BaseHTTPRequestHandler):
    def do_GET(self):
        self.send_response(200)
        self.send_header('Content-type', 'text/plain')
        self.end_headers()
        self.wfile.write(b"Bot is alive!")

def run_dummy_server():
    # Render assigns a port dynamically via the PORT environment variable
    port = int(os.environ.get("PORT", 8080))
    server = HTTPServer(('0.0.0.0', port), DummyHandler)
    server.serve_forever()
# -------------------------------------

app = ApplicationBuilder().token(BOT_TOKEN).build()

app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, handle_message))
app.add_handler(CallbackQueryHandler(button_handler))

if __name__ == "__main__":
    # 1. Start the dummy web server in a background thread for Render
    threading.Thread(target=run_dummy_server, daemon=True).start()
    
    # 2. Start the Telegram bot polling
    app.run_polling()
