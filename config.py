import os
from pathlib import Path
from dotenv import load_dotenv

# Load environment variables from .env file
load_dotenv()

BASE_DIR = Path(__file__).resolve().parent

# Bot Configuration
TELEGRAM_BOT_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN", "").strip()

# yt-dlp Configuration
YT_PROXY = os.getenv("YT_PROXY", "").strip() or None

YT_COOKIES_PATH_RAW = os.getenv("YT_COOKIES_PATH", "cookies.txt").strip()
if YT_COOKIES_PATH_RAW:
    YT_COOKIES_PATH = Path(YT_COOKIES_PATH_RAW)
    if not YT_COOKIES_PATH.is_absolute():
        YT_COOKIES_PATH = BASE_DIR / YT_COOKIES_PATH
else:
    YT_COOKIES_PATH = None

# Directories
DOWNLOADS_DIR_RAW = os.getenv("DOWNLOADS_DIR", "downloads").strip()
DOWNLOADS_DIR = Path(DOWNLOADS_DIR_RAW)
if not DOWNLOADS_DIR.is_absolute():
    DOWNLOADS_DIR = BASE_DIR / DOWNLOADS_DIR

FFMPEG_DIR_RAW = os.getenv("FFMPEG_DIR", "bin").strip()
FFMPEG_DIR = Path(FFMPEG_DIR_RAW)
if not FFMPEG_DIR.is_absolute():
    FFMPEG_DIR = BASE_DIR / FFMPEG_DIR

# Ensure downloads directory exists
DOWNLOADS_DIR.mkdir(parents=True, exist_ok=True)
