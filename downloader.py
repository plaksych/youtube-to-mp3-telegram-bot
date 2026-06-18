import os
import sys
import shutil
import subprocess
import requests
import logging
import yt_dlp
from pathlib import Path
from typing import Any

import config
import ffmpeg_setup

logger = logging.getLogger(__name__)

def download_audio(url: str) -> dict[str, Any]:
    """
    Downloads the audio stream from a YouTube URL and converts it to MP3 format.
    
    Args:
        url (str): The YouTube video URL.
        
    Returns:
        dict: A dictionary containing details of the downloaded file:
            - 'filepath': Path to the converted MP3 file
            - 'title': Title of the video
            - 'duration': Duration in seconds
            - 'artist': Artist/uploader of the video
            - 'thumbnail_path': Path to the local downloaded thumbnail (if any)
    """
    # Ensure FFmpeg is available
    if not ffmpeg_setup.setup_ffmpeg():
        raise Exception("FFmpeg is required but could not be set up.")
        
    # Configure yt-dlp options
    ydl_opts = {
        'format': 'bestaudio/best',
        # Save file with title and ID to avoid conflicts
        'outtmpl': str(config.DOWNLOADS_DIR / '%(title)s-%(id)s.%(ext)s'),
        'postprocessors': [{
            'key': 'FFmpegExtractAudio',
            'preferredcodec': 'mp3',
            'preferredquality': '192',
        }],
        # Limit logs to keep things clean
        'quiet': True,
        'no_warnings': True,
        
        # ----------------- PROXY & COOKIES CONFIGURATION -----------------
        # Proxy: reads from .env (e.g. http://user:pass@host:port)
        'proxy': config.YT_PROXY,
        
        # Cookies: reads Netscape cookies file path from .env (defaults to cookies.txt)
        'cookiefile': str(config.YT_COOKIES_PATH) if (config.YT_COOKIES_PATH and config.YT_COOKIES_PATH.exists()) else None,
        # -----------------------------------------------------------------
        
        # JS Runtimes configuration for resolving YouTube challenges
        'js_runtimes': {
            'deno': {},
            'node': {},
        },
    }
    
    # Configure custom FFmpeg location if it's downloaded locally
    available, ffmpeg_dir = ffmpeg_setup.get_ffmpeg_path()
    if available and ffmpeg_dir:
        ydl_opts['ffmpeg_location'] = str(ffmpeg_dir)
        logger.info(f"Setting yt-dlp ffmpeg_location to: {ffmpeg_dir}")

    # Track cookies file status in logs
    if config.YT_COOKIES_PATH and config.YT_COOKIES_PATH.exists():
        logger.info(f"yt-dlp is using cookies file: {config.YT_COOKIES_PATH}")
    else:
        logger.info("yt-dlp is running without a cookies file.")

    if config.YT_PROXY:
        logger.info(f"yt-dlp is using proxy: {config.YT_PROXY}")
    else:
        logger.info("yt-dlp is running without a proxy.")
        
    with yt_dlp.YoutubeDL(ydl_opts) as ydl:
        logger.info(f"Extracting info and downloading: {url}")
        # Extract info and download in one step
        info = ydl.extract_info(url, download=True)
        
        # Get metadata
        title = info.get("title", "Audio Track")
        duration = info.get("duration", 0)
        artist = info.get("uploader", info.get("artist", "Unknown Artist"))
        
        # Determine final MP3 file path
        filepath = None
        
        # 1. Try to find the file from requested_downloads list
        requested_downloads = info.get("requested_downloads")
        if requested_downloads:
            filepath = requested_downloads[0].get("filepath")
            
        # 2. Fallback: replace extension of the raw download filename with .mp3
        if not filepath:
            raw_filename = info.get("_filename")
            if raw_filename:
                # Replace the extension with .mp3 because of FFmpegExtractAudio PP
                filepath = os.path.splitext(raw_filename)[0] + ".mp3"
                
        # 3. Ensure the file actually exists
        if not filepath or not os.path.exists(filepath):
            raise Exception("Downloaded MP3 file path could not be resolved or file does not exist.")
            
        # Handle compression if size exceeds Telegram limit of 50MB
        file_size_bytes = os.path.getsize(filepath)
        MAX_SIZE_BYTES = 50 * 1024 * 1024
        SAFETY_LIMIT_BYTES = 48 * 1024 * 1024
        
        compressed = False
        original_size_mb = file_size_bytes / (1024 * 1024)
        new_size_mb = original_size_mb
        target_bitrate_kbps = 192
        
        if file_size_bytes > MAX_SIZE_BYTES:
            if duration > 0:
                # Calculate target bitrate to fit safety limit
                target_bitrate_kbps = int((8 * SAFETY_LIMIT_BYTES) / (duration * 1000))
                target_bitrate_kbps = max(32, min(160, target_bitrate_kbps))
                
                # Get FFmpeg path
                ext = ".exe" if sys.platform == "win32" else ""
                if available and ffmpeg_dir:
                    ffmpeg_exe = str(ffmpeg_dir / f"ffmpeg{ext}")
                else:
                    ffmpeg_exe = shutil.which("ffmpeg") or f"ffmpeg{ext}"
                    
                logger.info(f"File size ({original_size_mb:.1f} MB) exceeds 50MB limit. Re-encoding with FFmpeg to {target_bitrate_kbps} kbps...")
                
                compressed_filepath = Path(filepath).with_name(f"compressed_{Path(filepath).name}")
                try:
                    cmd = [
                        ffmpeg_exe,
                        '-y',
                        '-i', str(filepath),
                        '-codec:a', 'libmp3lame',
                        '-b:a', f'{target_bitrate_kbps}k',
                        str(compressed_filepath)
                    ]
                    subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, check=True)
                    
                    if compressed_filepath.exists():
                        os.remove(filepath)
                        os.rename(compressed_filepath, filepath)
                        compressed = True
                        new_size_mb = os.path.getsize(filepath) / (1024 * 1024)
                        logger.info(f"Compressed audio from {original_size_mb:.1f} MB to {new_size_mb:.1f} MB")
                except Exception as ex:
                    logger.error(f"Error compressing MP3: {ex}")
                    if compressed_filepath.exists():
                        try:
                            os.remove(compressed_filepath)
                        except Exception:
                            pass
            else:
                logger.warning("File is over 50MB but duration is 0. Cannot compute target bitrate. Compression skipped.")
                
        # Handle thumbnail download for Telegram cover
        thumbnail_path = None
        thumbnail_url = info.get("thumbnail")
        if thumbnail_url:
            try:
                # Download thumbnail
                thumb_resp = requests.get(thumbnail_url, timeout=10)
                if thumb_resp.status_code == 200:
                    temp_thumb = config.DOWNLOADS_DIR / f"thumb_{info.get('id')}.jpg"
                    with open(temp_thumb, "wb") as f:
                        f.write(thumb_resp.content)
                    thumbnail_path = temp_thumb
            except Exception as e:
                logger.warning(f"Failed to download thumbnail: {e}")
                
        return {
            "filepath": Path(filepath),
            "title": title,
            "duration": duration,
            "artist": artist,
            "thumbnail_path": thumbnail_path,
            "compressed": compressed,
            "original_size_mb": original_size_mb,
            "new_size_mb": new_size_mb,
            "bitrate_kbps": target_bitrate_kbps
        }
