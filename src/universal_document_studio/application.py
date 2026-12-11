"""Application bootstrap."""

from __future__ import annotations

import sys
from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication

from .config import APP_NAME, APP_ORGANIZATION, APP_VERSION
from .services.logging_service import configure_logging, get_logger
from .ui.main_window import DocumentStudio


def run(argv: list[str] | None = None) -> int:
    argv = list(sys.argv if argv is None else argv)
    configure_logging()
    log = get_logger(__name__)

    # High DPI is enabled by default in Qt6, but be explicit.
    try:
        QApplication.setHighDpiScaleFactorRoundingPolicy(
            Qt.HighDpiScaleFactorRoundingPolicy.PassThrough
        )
    except Exception:
        pass

    app = QApplication(argv)
    app.setApplicationName(APP_NAME)
    app.setOrganizationName(APP_ORGANIZATION)
    app.setApplicationVersion(APP_VERSION)

    window = DocumentStudio()
    window.show()

    # Open file/project passed as CLI argument (Windows "Open with" / file association).
    if len(argv) > 1:
        arg = Path(argv[1]).expanduser()
        if arg.exists() and arg.is_file():
            if arg.suffix.lower() == ".udsproj":
                window.open_project_path(arg)
            else:
                window.import_paths([arg])

    log.info("Application window shown")
    return app.exec()
