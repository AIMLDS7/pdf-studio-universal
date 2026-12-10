"""Settings dialog for user preferences (non-sensitive)."""

from __future__ import annotations

from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QFormLayout,
    QLabel,
    QLineEdit,
    QVBoxLayout,
)


class SettingsDialog(QDialog):
    def __init__(self, settings: dict, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Settings")
        self.setMinimumWidth(420)
        self._settings = dict(settings)
        layout = QVBoxLayout(self)

        form = QFormLayout()
        self.ocr_language = QLineEdit(str(settings.get("default_ocr_language", "eng")))
        self.ocr_language.setPlaceholderText("e.g. eng or eng+deu")

        self.dpi = QComboBox()
        self.dpi.addItems(["150", "300", "600"])
        self.dpi.setCurrentText(str(int(settings.get("default_dpi", 300))))

        self.quality = QComboBox()
        self.quality.addItems(["High quality", "Balanced", "Small file"])
        q = settings.get("default_quality", "Balanced")
        if q in {"High quality", "Balanced", "Small file"}:
            self.quality.setCurrentText(q)

        self.bookmarks = QCheckBox("Default: create bookmarks for each page")
        self.bookmarks.setChecked(bool(settings.get("default_bookmarks", True)))
        self.compress = QCheckBox("Default: compress/optimise PDF output")
        self.compress.setChecked(bool(settings.get("default_compress", True)))
        self.page_numbers = QCheckBox("Default: add page numbers")
        self.page_numbers.setChecked(bool(settings.get("default_page_numbers", False)))

        form.addRow("Default OCR language", self.ocr_language)
        form.addRow("Default render DPI", self.dpi)
        form.addRow("Default quality", self.quality)
        layout.addLayout(form)
        layout.addWidget(self.bookmarks)
        layout.addWidget(self.compress)
        layout.addWidget(self.page_numbers)

        note = QLabel(
            "Settings are stored locally on this device. Passwords and document contents are never stored."
        )
        note.setWordWrap(True)
        layout.addWidget(note)

        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

    def values(self) -> dict:
        out = dict(self._settings)
        out["default_ocr_language"] = self.ocr_language.text().strip() or "eng"
        out["default_dpi"] = int(self.dpi.currentText())
        out["default_quality"] = self.quality.currentText()
        out["default_bookmarks"] = self.bookmarks.isChecked()
        out["default_compress"] = self.compress.isChecked()
        out["default_page_numbers"] = self.page_numbers.isChecked()
        return out
