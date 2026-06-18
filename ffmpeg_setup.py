import os
import sys
import shutil
import zipfile
import requests
from pathlib import Path
import logging

import config

logger = logging.getLogger(__name__)

# URL for Windows FFmpeg static builds from yt-dlp FFmpeg-Builds repo
WINDOWS_FFMPEG_URL = "https://github.com/yt-dlp/FFmpeg-Builds/releases/download/latest/ffmpeg-master-latest-win64-gpl.zip"

def get_ffmpeg_path() -> tuple[bool, Path | None]:
    """
    Checks if ffmpeg/ffprobe are available:
    1. On the system PATH.
    2. In the configured FFMPEG_DIR.
    
    Returns:
        tuple (available, path_to_directory)
    """
    # 1. Check system PATH
    ffmpeg_in_path = shutil.which("ffmpeg")
    ffprobe_in_path = shutil.which("ffprobe")
    
    if ffmpeg_in_path and ffprobe_in_path:
        logger.info("ffmpeg/ffprobe found in system PATH.")
        # Return None as directory path because it's in the system PATH
        return True, None
        
    # 2. Check local configured directory
    ext = ".exe" if sys.platform == "win32" else ""
    local_ffmpeg = config.FFMPEG_DIR / f"ffmpeg{ext}"
    local_ffprobe = config.FFMPEG_DIR / f"ffprobe{ext}"
    
    if local_ffmpeg.exists() and local_ffprobe.exists():
        logger.info(f"ffmpeg/ffprobe found in local bin directory: {config.FFMPEG_DIR}")
        return True, config.FFMPEG_DIR
        
    return False, None

def setup_ffmpeg() -> bool:
    """
    Checks and ensures ffmpeg and ffprobe are available.
    If not available and OS is Windows, downloads and extracts them.
    
    Returns:
        bool: True if available or successfully set up, False otherwise.
    """
    available, path = get_ffmpeg_path()
    if available:
        return True
        
    if sys.platform != "win32":
        logger.warning(
            "ffmpeg/ffprobe not found. Please install ffmpeg using your package manager.\n"
            "On Ubuntu/Debian: sudo apt update && sudo apt install ffmpeg\n"
            "On macOS: brew install ffmpeg"
        )
        return False
        
    # Windows auto-download
    print("FFmpeg and FFprobe are missing. Starting automatic download for Windows...")
    logger.info("Starting automatic download of FFmpeg for Windows...")
    
    # Create bin directory if it doesn't exist
    config.FFMPEG_DIR.mkdir(parents=True, exist_ok=True)
    
    temp_zip = config.DOWNLOADS_DIR / "ffmpeg_temp.zip"
    
    try:
        # Download
        print(f"Downloading FFmpeg from {WINDOWS_FFMPEG_URL}...")
        response = requests.get(WINDOWS_FFMPEG_URL, stream=True)
        response.raise_for_status()
        
        with open(temp_zip, "wb") as f:
            for chunk in response.iter_content(chunk_size=8192):
                if chunk:
                    f.write(chunk)
                    
        print("Download completed. Extracting binaries...")
        logger.info("Extracting ffmpeg.exe and ffprobe.exe from zip archive...")
        
        # Extract only ffmpeg.exe and ffprobe.exe
        with zipfile.ZipFile(temp_zip, 'r') as zip_ref:
            extracted_count = 0
            for file_info in zip_ref.infolist():
                filename = Path(file_info.filename).name
                if filename in ("ffmpeg.exe", "ffprobe.exe"):
                    # Extract to config.FFMPEG_DIR directly, not using full paths
                    data = zip_ref.read(file_info.filename)
                    dest_file = config.FFMPEG_DIR / filename
                    with open(dest_file, "wb") as dest_f:
                        dest_f.write(data)
                    extracted_count += 1
                    print(f"Extracted {filename} to {config.FFMPEG_DIR}")
                    
        if extracted_count < 2:
            raise Exception("Failed to find ffmpeg.exe or ffprobe.exe inside the zip archive.")
            
        print("FFmpeg setup completed successfully!")
        logger.info("FFmpeg auto-setup successful.")
        return True
        
    except Exception as e:
        logger.error(f"Failed to auto-download and set up FFmpeg: {e}")
        print(f"Error setting up FFmpeg: {e}")
        print("Please manually download FFmpeg and place ffmpeg.exe and ffprobe.exe in the 'bin/' folder.")
        return False
    finally:
        # Clean up zip file
        if temp_zip.exists():
            try:
                os.remove(temp_zip)
            except Exception as e:
                logger.warning(f"Failed to remove temporary zip file {temp_zip}: {e}")

if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    setup_ffmpeg()
