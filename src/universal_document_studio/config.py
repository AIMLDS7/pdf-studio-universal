"""Application configuration and constants."""

from __future__ import annotations

import os
import sys
from pathlib import Path

APP_NAME = "Universal Document Studio"
APP_DISPLAY_NAME = "Universal Document Studio"
APP_VERSION = "3.1.1"
# MSIX/Windows package version uses four numeric parts: Major.Minor.Build.Revision
APP_VERSION_TUPLE = (3, 1, 1, 0)
APP_VERSION_MSIX = ".".join(str(x) for x in APP_VERSION_TUPLE)
APP_ORGANIZATION = "Universal Document Studio"
APP_IDENTIFIER = "UniversalDocumentStudio"
APP_PUBLISHER_DISPLAY = "PLACEHOLDER_PUBLISHER_DISPLAY_NAME"
APP_IDENTITY_NAME = "PLACEHOLDER.IDENTITY.NAME"
APP_PUBLISHER_CN = "CN=PLACEHOLDER_PUBLISHER"

# Supported formats
PDF_EXTENSIONS = {".pdf"}
IMAGE_EXTENSIONS = {".png", ".jpg", ".jpeg", ".bmp", ".tif", ".tiff", ".gif", ".webp"}
OFFICE_EXTENSIONS = {
    ".doc", ".docx", ".odt", ".rtf",
    ".xls", ".xlsx", ".ods", ".csv",
    ".ppt", ".pptx", ".odp",
}
TEXT_EXTENSIONS = {".txt"}
SUPPORTED_EXTENSIONS = PDF_EXTENSIONS | IMAGE_EXTENSIONS | OFFICE_EXTENSIONS | TEXT_EXTENSIONS

# Project format
PROJECT_FORMAT = "universal-document-studio-project"
PROJECT_SCHEMA_VERSION = 1
PROJECT_EXTENSION = ".udsproj"

# Limits / defaults
DEFAULT_RENDER_DPI = 150
PREVIEW_DPI = 115
THUMBNAIL_DPI = 35
EXPORT_DEFAULT_DPI = 300
MAX_RECENT_FILES = 10
MAX_LOG_BYTES = 2 * 1024 * 1024  # 2 MB per log file
MAX_LOG_FILES = 5
OCR_CONFIDENCE_THRESHOLD = 25
OFFICE_CONVERSION_TIMEOUT_SECONDS = 240
OCRMYPDF_TIMEOUT_SECONDS = 1800
MAX_IMAGE_DIMENSION = 12000  # guard against decompression bombs / runaway memory

# Quality profiles
JPEG_QUALITY = {"High quality": 96, "Balanced": 90, "Small file": 75}
PDF_JPEG_QUALITY = {"High quality": 95, "Balanced": 88, "Small file": 72}


def is_windows() -> bool:
    return os.name == "nt" or sys.platform == "win32"


def is_frozen() -> bool:
    """True when running from a PyInstaller bundle."""
    return bool(getattr(sys, "frozen", False))


def app_base_dir() -> Path:
    """Directory containing the application (source or frozen bundle)."""
    if is_frozen():
        return Path(getattr(sys, "_MEIPASS", Path(sys.executable).resolve().parent))
    return Path(__file__).resolve().parent


def user_data_dir() -> Path:
    """Writable per-user data directory (settings, logs, cache)."""
    if is_windows():
        root = os.environ.get("LOCALAPPDATA") or os.environ.get("APPDATA")
        if root:
            return Path(root) / APP_IDENTIFIER
    # Linux/macOS fallback (useful for dev/test); on Windows we prefer LOCALAPPDATA.
    xdg = os.environ.get("XDG_DATA_HOME")
    if xdg:
        return Path(xdg) / APP_IDENTIFIER.lower()
    return Path.home() / ".local" / "share" / APP_IDENTIFIER.lower()


def user_cache_dir() -> Path:
    if is_windows():
        root = os.environ.get("LOCALAPPDATA")
        if root:
            return Path(root) / APP_IDENTIFIER / "Cache"
    xdg = os.environ.get("XDG_CACHE_HOME")
    if xdg:
        return Path(xdg) / APP_IDENTIFIER.lower()
    return Path.home() / ".cache" / APP_IDENTIFIER.lower()


def logs_dir() -> Path:
    return user_data_dir() / "logs"


def settings_path() -> Path:
    return user_data_dir() / "settings.json"


def ensure_user_dirs() -> None:
    for path in (user_data_dir(), logs_dir(), user_cache_dir()):
        path.mkdir(parents=True, exist_ok=True)
