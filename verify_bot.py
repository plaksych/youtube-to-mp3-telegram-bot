import os
import sys
import logging
from pathlib import Path

# Set up logging to stdout
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
    handlers=[logging.StreamHandler(sys.stdout)]
)
logger = logging.getLogger("verify_bot")

def run_tests():
    logger.info("=== STEP 1: Checking Config & .env ===")
    try:
        import config
        logger.info("config.py loaded successfully.")
        logger.info(f"DOWNLOADS_DIR: {config.DOWNLOADS_DIR} (exists: {config.DOWNLOADS_DIR.exists()})")
        logger.info(f"FFMPEG_DIR: {config.FFMPEG_DIR} (exists: {config.FFMPEG_DIR.exists()})")
        logger.info(f"YT_COOKIES_PATH: {config.YT_COOKIES_PATH} (exists: {config.YT_COOKIES_PATH.exists() if config.YT_COOKIES_PATH else False})")
        logger.info(f"YT_PROXY: {config.YT_PROXY}")
        
        if not config.TELEGRAM_BOT_TOKEN:
            logger.warning("TELEGRAM_BOT_TOKEN is not set. You will need to set it in .env before running bot.py.")
        else:
            logger.info("TELEGRAM_BOT_TOKEN is configured.")
    except Exception as e:
        logger.error(f"Config verification failed: {e}")
        return False

    logger.info("\n=== STEP 2: Verifying/Setting up FFmpeg ===")
    try:
        import ffmpeg_setup
        logger.info("Running ffmpeg_setup.setup_ffmpeg()...")
        ffmpeg_ok = ffmpeg_setup.setup_ffmpeg()
        if ffmpeg_ok:
            available, path = ffmpeg_setup.get_ffmpeg_path()
            logger.info(f"FFmpeg is ready. Location: {path or 'System PATH'}")
        else:
            logger.error("FFmpeg setup failed.")
            return False
    except Exception as e:
        logger.error(f"FFmpeg setup failed with exception: {e}")
        return False

    logger.info("\n=== STEP 3: Testing yt-dlp Download & MP3 Conversion ===")
    try:
        import downloader
        # Using a very famous, short 19-second video: "Me at the zoo" (first video on YouTube)
        test_url = "https://www.youtube.com/watch?v=jNQXAC9IVRw"
        logger.info(f"Attempting to download and convert test video: {test_url}")
        
        result = downloader.download_audio(test_url)
        
        logger.info("Download completed successfully!")
        logger.info(f"Returned Title: {result['title']}")
        logger.info(f"Returned Artist: {result['artist']}")
        logger.info(f"Returned Duration: {result['duration']} seconds")
        logger.info(f"Returned MP3 path: {result['filepath']} (exists: {result['filepath'].exists()})")
        logger.info(f"Returned Thumbnail path: {result['thumbnail_path']} (exists: {result['thumbnail_path'].exists() if result['thumbnail_path'] else False})")
        
        # Clean up the downloaded files
        if result['filepath'] and result['filepath'].exists():
            os.remove(result['filepath'])
            logger.info("Cleaned up test MP3 file.")
        if result['thumbnail_path'] and result['thumbnail_path'].exists():
            os.remove(result['thumbnail_path'])
            logger.info("Cleaned up test thumbnail.")
            
    except Exception as e:
        logger.error(f"Download/Conversion test failed: {e}")
        logger.error(
            "Note: If you got a HTTP 403 / Sign in error, you might need to export a cookies.txt file "
            "as described in the README.md, or configure a proxy if your IP is rate-limited."
        )
        return False

    logger.info("\n🎉 All local components verified successfully!")
    return True

if __name__ == "__main__":
    success = run_tests()
    sys.exit(0 if success else 1)
