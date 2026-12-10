"""Structured application logging with rotation.

Rules:
- Never log document contents, OCR text, passwords, or user secrets.
- Log file lives under the per-user data directory, not the install directory.
- Logging must not crash the application if the log directory is unavailable.
"""

from __future__ import annotations

import logging
import logging.handlers
import os
from pathlib import Path
from typing import Optional

from ..config import MAX_LOG_BYTES, MAX_LOG_FILES, ensure_user_dirs, logs_dir

_CONFIGURED = False
_LOG_PATH: Optional[Path] = None


class _SafeFormatter(logging.Formatter):
    """Formatter that defensively avoids formatting failures."""

    def format(self, record: logging.LogRecord) -> str:
        try:
            return super().format(record)
        except Exception:
            # Last resort: never break the app because of logging.
            return f"{record.levelname}:{record.name}:{record.getMessage()}"


def configure_logging(*, level: Optional[int] = None, force: bool = False) -> Optional[Path]:
    """Configure root logging once. Returns the log file path when available."""
    global _CONFIGURED, _LOG_PATH
    if _CONFIGURED and not force:
        return _LOG_PATH

    if level is None:
        env = os.environ.get("UDS_LOG_LEVEL", "INFO").upper().strip()
        level = getattr(logging, env, logging.INFO)

    root = logging.getLogger()
    root.setLevel(level)
    # Clear existing handlers on force-reconfigure (useful in tests).
    if force:
        for h in list(root.handlers):
            root.removeHandler(h)
            try:
                h.close()
            except Exception:
                pass

    formatter = _SafeFormatter(
        fmt="%(asctime)s | %(levelname)s | %(name)s | %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
    )

    # Console handler (stderr) - safe for dev and packaged runs.
    console = logging.StreamHandler()
    console.setLevel(level)
    console.setFormatter(formatter)
    root.addHandler(console)

    # File handler - best effort.
    log_path = None
    try:
        ensure_user_dirs()
        log_path = logs_dir() / "uds.log"
        file_handler = logging.handlers.RotatingFileHandler(
            log_path,
            maxBytes=MAX_LOG_BYTES,
            backupCount=MAX_LOG_FILES,
            encoding="utf-8",
        )
        file_handler.setLevel(level)
        file_handler.setFormatter(formatter)
        root.addHandler(file_handler)
    except Exception:
        # Do not fail app startup because logging could not be configured.
        log_path = None

    _CONFIGURED = True
    _LOG_PATH = log_path
    logging.getLogger(__name__).debug("Logging configured. file=%s", log_path)
    return log_path


def get_logger(name: str) -> logging.Logger:
    """Return a named logger. Ensures logging is configured."""
    if not _CONFIGURED:
        configure_logging()
    return logging.getLogger(name)


def log_path() -> Optional[Path]:
    return _LOG_PATH
