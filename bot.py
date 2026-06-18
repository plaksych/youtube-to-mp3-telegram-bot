import os
import logging
import asyncio
from pathlib import Path
from urllib.parse import urlparse

from telegram import Update
from telegram.ext import (
    Application,
    CommandHandler,
    MessageHandler,
    filters,
    ContextTypes,
)
from telegram.request import HTTPXRequest

import config
import ffmpeg_setup
import downloader

# Configure logging
logging.basicConfig(
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
    level=logging.INFO
)
logger = logging.getLogger(__name__)

def is_valid_url(url: str) -> bool:
    """Checks if a string is a valid URL."""
    try:
        result = urlparse(url)
        return all([result.scheme, result.netloc])
    except ValueError:
        return False

def get_config_status_text() -> str:
    """Generates a text summary of the current bot configuration status."""
    # Check FFmpeg
    ffmpeg_ok, _ = ffmpeg_setup.get_ffmpeg_path()
    ffmpeg_status = "✅ Доступен" if ffmpeg_ok else "❌ Не найден (будет скачан при первом запуске на Windows)"
    
    # Check Cookies
    cookies_ok = config.YT_COOKIES_PATH and config.YT_COOKIES_PATH.exists()
    cookies_status = f"✅ Подключен ({config.YT_COOKIES_PATH.name})" if cookies_ok else "⚠️ Отсутствует (могут быть блокировки со стороны YouTube)"
    
    # Check Proxy
    proxy_ok = config.YT_PROXY is not None
    proxy_status = "✅ Подключен" if proxy_ok else "ℹ️ Не используется"
    
    return (
        f"⚙️ **Текущий статус системы:**\n"
        f"• **FFmpeg**: {ffmpeg_status}\n"
        f"• **Файл cookies**: {cookies_status}\n"
        f"• **Прокси**: {proxy_status}"
    )

async def start_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Sends a welcome message and system status when /start is used."""
    status_text = get_config_status_text()
    welcome_text = (
        "👋 Привет! Я бот для скачивания аудиодорожек из видео YouTube.\n\n"
        "🔗 **Как пользоваться:**\n"
        "Просто отправь мне ссылку на видео (например, YouTube), и я пришлю тебе аудиодорожку в формате MP3 с сохраненными метаданными и обложкой.\n\n"
        f"{status_text}"
    )
    await update.message.reply_text(welcome_text, parse_mode="Markdown")

async def status_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Sends current configuration status when /status is used."""
    status_text = get_config_status_text()
    await update.message.reply_text(status_text, parse_mode="Markdown")

async def handle_message(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Handles text messages. Checks for URLs and downloads the audio."""
    text = update.message.text.strip()
    
    if not is_valid_url(text):
        await update.message.reply_text(
            "⚠️ Пожалуйста, отправьте корректную ссылку на видео (например, https://www.youtube.com/watch?v=...)."
        )
        return
        
    # Send initial status message
    status_msg = await update.message.reply_text("⏳ Начинаю обработку ссылки...")
    
    # Track files for cleanup
    mp3_path = None
    thumbnail_path = None
    
    try:
        # Check/Setup FFmpeg before downloading
        await status_msg.edit_text("⚙️ Проверка готовности FFmpeg...")
        ffmpeg_ok = await asyncio.to_thread(ffmpeg_setup.setup_ffmpeg)
        if not ffmpeg_ok:
            raise Exception("Не удалось настроить FFmpeg на сервере. Обратитесь к администратору.")

        # Update status to Downloading
        await status_msg.edit_text("📥 Скачиваю аудиодорожку и конвертирую в MP3 (это может занять некоторое время)...")
        
        # Download and convert (run in executor to keep bot responsive)
        result = await asyncio.to_thread(downloader.download_audio, text)
        
        mp3_path = result["filepath"]
        title = result["title"]
        duration = result["duration"]
        artist = result["artist"]
        thumbnail_path = result["thumbnail_path"]
        
        # Update status to Uploading
        await status_msg.edit_text("📤 Скачивание завершено. Отправляю MP3-файл в Telegram...")
        
        # Send audio
        # Open the files in binary mode
        with open(mp3_path, "rb") as audio_file:
            thumb_file = None
            if thumbnail_path and os.path.exists(thumbnail_path):
                thumb_file = open(thumbnail_path, "rb")
                
            try:
                # Telegram has a limit of 50MB for files sent by bots.
                file_size_mb = os.path.getsize(mp3_path) / (1024 * 1024)
                if file_size_mb > 50:
                    await status_msg.edit_text(
                        f"⚠️ Размер аудиофайла ({file_size_mb:.1f} MB) превышает лимит Telegram для ботов (50 MB) даже после сжатия.\n"
                        "Попробуйте отправить видео меньшей длины."
                    )
                    return

                # Build caption with compression details if applicable
                caption = f"🎵 {title}\n👤 Исполнитель: {artist}"
                if result.get("compressed"):
                    orig_sz = result["original_size_mb"]
                    new_sz = result["new_size_mb"]
                    bitrate = result["bitrate_kbps"]
                    caption += f"\n\n⚠️ Файл сжат с {orig_sz:.1f} MB до {new_sz:.1f} MB (битрейт: {bitrate} kbps) для прохождения лимита Telegram."

                await update.message.reply_audio(
                    audio=audio_file,
                    title=title,
                    performer=artist,
                    duration=duration,
                    thumbnail=thumb_file,
                    caption=caption,
                    write_timeout=300,  # 5 minutes upload timeout
                    read_timeout=60
                )
            finally:
                if thumb_file:
                    thumb_file.close()
                    
        # Delete status message on success to keep chat clean
        await status_msg.delete()
        
    except Exception as e:
        logger.error(f"Error handling URL {text}: {e}", exc_info=True)
        # Edit the status message with error information
        error_msg = str(e)
        # Truncate very long errors
        if len(error_msg) > 150:
            error_msg = error_msg[:150] + "..."
        await status_msg.edit_text(
            f"❌ Произошла ошибка во время скачивания или конвертации:\n`{error_msg}`\n\n"
            "Пожалуйста, убедитесь, что ссылка рабочая и видео не заблокировано.",
            parse_mode="Markdown"
        )
    finally:
        # Cleanup temporary files
        if mp3_path and os.path.exists(mp3_path):
            try:
                os.remove(mp3_path)
                logger.info(f"Cleaned up temporary audio file: {mp3_path}")
            except Exception as ex:
                logger.warning(f"Failed to delete temporary file {mp3_path}: {ex}")
                
        if thumbnail_path and os.path.exists(thumbnail_path):
            try:
                os.remove(thumbnail_path)
                logger.info(f"Cleaned up temporary thumbnail: {thumbnail_path}")
            except Exception as ex:
                logger.warning(f"Failed to delete temporary thumbnail {thumbnail_path}: {ex}")

def main() -> None:
    """Starts the bot."""
    if not config.TELEGRAM_BOT_TOKEN:
        print("CRITICAL ERROR: TELEGRAM_BOT_TOKEN is not set in the .env file!")
        print("Please configure the token in .env and restart the bot.")
        logger.critical("TELEGRAM_BOT_TOKEN is missing. Bot cannot start.")
        return

    logger.info("Initializing Telegram Bot...")
    
    # Configure request timeouts to handle large audio file uploads (e.g. 50MB)
    request_config = HTTPXRequest(
        connect_timeout=60.0,
        read_timeout=60.0,
        write_timeout=180.0,  # 3 minutes write (upload) timeout
        pool_timeout=60.0
    )
    
    # Create application
    application = (
        Application.builder()
        .token(config.TELEGRAM_BOT_TOKEN)
        .request(request_config)
        .build()
    )

    # Register command handlers
    application.add_handler(CommandHandler("start", start_command))
    application.add_handler(CommandHandler("help", start_command))
    application.add_handler(CommandHandler("status", status_command))

    # Register message handler for URLs
    application.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, handle_message))

    # Start the bot
    print("Bot is starting... Press Ctrl+C to stop.")
    logger.info("Bot started and listening for messages.")
    application.run_polling()

if __name__ == "__main__":
    main()
