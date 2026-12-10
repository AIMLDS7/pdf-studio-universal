"""Small UI dialogs: enhancement, curvature, search results, about."""

from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QCheckBox,
    QDialog,
    QDialogButtonBox,
    QGroupBox,
    QLabel,
    QListWidget,
    QListWidgetItem,
    QSlider,
    QVBoxLayout,
)

from ..config import APP_NAME, APP_VERSION


class EnhancementDialog(QDialog):
    def __init__(self, current: dict, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Page enhancement")
        self.setMinimumWidth(360)
        layout = QVBoxLayout(self)
        layout.addWidget(QLabel("Select optional corrections. The source file is never modified."))
        self.checks = {}
        options = [
            ("deskew", "Automatically straighten text baseline"),
            ("grayscale", "Convert to grayscale"),
            ("binarize", "Black-and-white document mode"),
            ("denoise", "Reduce image noise"),
            ("contrast", "Improve contrast"),
            ("sharpen", "Sharpen text and edges"),
            ("whiten_background", "Whiten light background / reduce shadows"),
        ]
        for key, label in options:
            check = QCheckBox(label)
            check.setChecked(bool(current.get(key, False)))
            self.checks[key] = check
            layout.addWidget(check)
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

    def values(self) -> dict:
        return {key: control.isChecked() for key, control in self.checks.items() if control.isChecked()}


class CurveCorrectionDialog(QDialog):
    def __init__(self, curve_x: float, curve_y: float, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Experimental curvature correction")
        self.setMinimumWidth(430)
        layout = QVBoxLayout(self)
        warning = QLabel(
            "Use for mild page bow only. Strong or irregular book curvature requires a dedicated "
            "mesh-dewarping workflow. Preview the result before export."
        )
        warning.setWordWrap(True)
        layout.addWidget(warning)
        self.sliders = {}
        for key, title, value in [("x", "Horizontal correction", curve_x), ("y", "Vertical correction", curve_y)]:
            group = QGroupBox(title)
            row = QVBoxLayout(group)
            slider = QSlider(Qt.Orientation.Horizontal)
            slider.setRange(-15, 15)
            slider.setValue(int(round(value * 100)))
            label = QLabel(f"{slider.value()}%")
            slider.valueChanged.connect(lambda v, target=label: target.setText(f"{v}%"))
            row.addWidget(slider)
            row.addWidget(label)
            self.sliders[key] = slider
            layout.addWidget(group)
        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok
            | QDialogButtonBox.StandardButton.Cancel
            | QDialogButtonBox.StandardButton.Reset
        )
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        reset = buttons.button(QDialogButtonBox.StandardButton.Reset)
        if reset:
            reset.clicked.connect(self.reset)
        layout.addWidget(buttons)

    def reset(self, *_):
        for slider in self.sliders.values():
            slider.setValue(0)

    def values(self) -> tuple[float, float]:
        return self.sliders["x"].value() / 100.0, self.sliders["y"].value() / 100.0


class SearchResultsDialog(QDialog):
    def __init__(self, results, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Document search results")
        self.resize(560, 360)
        layout = QVBoxLayout(self)
        layout.addWidget(QLabel(f"Found {len(results)} matching page(s). Double-click a result to open it."))
        self.list_widget = QListWidget()
        for row, label in results:
            item = QListWidgetItem(label)
            item.setData(Qt.ItemDataRole.UserRole, row)
            self.list_widget.addItem(item)
        self.list_widget.itemDoubleClicked.connect(self.accept)
        layout.addWidget(self.list_widget, 1)
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Open | QDialogButtonBox.StandardButton.Close)
        open_btn = buttons.button(QDialogButtonBox.StandardButton.Open)
        if open_btn:
            open_btn.clicked.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)
        if results:
            self.list_widget.setCurrentRow(0)

    def selected_row(self):
        item = self.list_widget.currentItem()
        return item.data(Qt.ItemDataRole.UserRole) if item else None


class AboutDialog(QDialog):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle(f"About {APP_NAME}")
        self.setMinimumWidth(520)
        layout = QVBoxLayout(self)
        title = QLabel(f"<h2>{APP_NAME}</h2>")
        title.setTextFormat(Qt.TextFormat.RichText)
        layout.addWidget(title)
        body = QLabel(
            f"<p><b>Version:</b> {APP_VERSION}</p>"
            "<p>Local-first desktop document workspace for importing, correcting, redacting, "
            "OCR-processing and exporting documents.</p>"
            "<p><b>Privacy:</b> Documents are processed locally. The application does not upload "
            "your documents automatically.</p>"
            "<p><b>License notice:</b> This application bundles third-party components. "
            "See THIRD_PARTY_NOTICES.md and docs/licensing_audit.md for details. "
            "PyMuPDF and PySide6 licensing must be reviewed before commercial redistribution.</p>"
            "<p><b>Support:</b> See README.md for installation and troubleshooting.</p>"
        )
        body.setWordWrap(True)
        body.setTextFormat(Qt.TextFormat.RichText)
        layout.addWidget(body)
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Close)
        buttons.rejected.connect(self.reject)
        buttons.accepted.connect(self.accept)
        layout.addWidget(buttons)
