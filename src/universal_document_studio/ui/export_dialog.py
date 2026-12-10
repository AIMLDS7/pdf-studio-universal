"""Export options dialog."""

from __future__ import annotations

from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QFormLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QVBoxLayout,
)


class ExportOptionsDialog(QDialog):
    def __init__(self, page_count: int, parent=None, allow_password: bool = True, default_settings: dict | None = None):
        super().__init__(parent)
        self.setWindowTitle("Export settings")
        self.setMinimumWidth(460)
        defaults = dict(default_settings or {})
        layout = QVBoxLayout(self)
        form = QFormLayout()
        self.title = QLineEdit(defaults.get("title", "Document Studio export"))
        self.author = QLineEdit(defaults.get("author", ""))
        self.subject = QLineEdit(defaults.get("subject", ""))
        self.keywords = QLineEdit(defaults.get("keywords", ""))
        form.addRow("Title", self.title)
        form.addRow("Author", self.author)
        form.addRow("Subject", self.subject)
        form.addRow("Keywords", self.keywords)
        layout.addLayout(form)

        self.page_numbers = QCheckBox("Add page numbers to PDF output")
        self.page_numbers.setChecked(bool(defaults.get("page_numbers", False)))
        self.bookmarks = QCheckBox("Create a bookmark for each page")
        self.bookmarks.setChecked(bool(defaults.get("bookmarks", True)))
        self.compress = QCheckBox("Optimise/compress PDF output")
        self.compress.setChecked(bool(defaults.get("compress", True)))
        self.quality = QComboBox()
        self.quality.addItems(["High quality", "Balanced", "Small file"])
        q = defaults.get("quality", "Balanced")
        if q in {"High quality", "Balanced", "Small file"}:
            self.quality.setCurrentText(q)
        self.resolution = QComboBox()
        self.resolution.addItems(["150 DPI", "300 DPI", "600 DPI"])
        dpi = int(defaults.get("dpi", 300))
        dpi_label = f"{dpi} DPI"
        if dpi_label in {"150 DPI", "300 DPI", "600 DPI"}:
            self.resolution.setCurrentText(dpi_label)
        self.ocr_language = QLineEdit(defaults.get("ocr_language", "eng"))
        self.ocr_language.setPlaceholderText("For example: eng or eng+deu")
        self.encrypt_pdf = QCheckBox("Password-protect exported PDF (AES-256)")
        self.encrypt_pdf.setChecked(False)  # never persist password; default off
        self.password = QLineEdit()
        self.password.setEchoMode(QLineEdit.EchoMode.Password)
        self.password.setMaxLength(256)
        self.password.setEnabled(False)
        self.password_confirm = QLineEdit()
        self.password_confirm.setEchoMode(QLineEdit.EchoMode.Password)
        self.password_confirm.setMaxLength(256)
        self.password_confirm.setEnabled(False)
        self.encrypt_pdf.toggled.connect(self.password.setEnabled)
        self.encrypt_pdf.toggled.connect(self.password_confirm.setEnabled)
        self.encrypt_pdf.setEnabled(allow_password)
        if not allow_password:
            self.encrypt_pdf.setToolTip("Encryption is not available for this export format.")

        layout.addWidget(self.encrypt_pdf)
        layout.addWidget(self.page_numbers)
        layout.addWidget(self.bookmarks)
        layout.addWidget(self.compress)
        form2 = QFormLayout()
        form2.addRow("Image quality", self.quality)
        form2.addRow("Render resolution", self.resolution)
        form2.addRow("OCR language codes", self.ocr_language)
        form2.addRow("PDF open password", self.password)
        form2.addRow("Confirm password", self.password_confirm)
        layout.addLayout(form2)

        note = QLabel(
            f"{page_count} page(s) will be exported. Searchable PDF needs Tesseract; "
            "PDF/A-2b needs OCRmyPDF and Tesseract. PDF/A export does not support password encryption."
        )
        note.setWordWrap(True)
        layout.addWidget(note)

        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        buttons.accepted.connect(self.validate_and_accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

    def validate_and_accept(self):
        if self.encrypt_pdf.isChecked():
            if len(self.password.text()) < 8:
                QMessageBox.warning(self, "Weak password", "Use a PDF password with at least 8 characters.")
                return
            if self.password.text() != self.password_confirm.text():
                QMessageBox.warning(self, "Password mismatch", "The two password entries do not match.")
                return
        self.accept()

    def values(self) -> dict:
        return {
            "title": self.title.text().strip(),
            "author": self.author.text().strip(),
            "subject": self.subject.text().strip(),
            "keywords": self.keywords.text().strip(),
            "page_numbers": self.page_numbers.isChecked(),
            "bookmarks": self.bookmarks.isChecked(),
            "compress": self.compress.isChecked(),
            "quality": self.quality.currentText(),
            "dpi": int(self.resolution.currentText().split()[0]),
            "ocr_language": self.ocr_language.text().strip() or "eng",
            "password_protect": self.encrypt_pdf.isChecked(),
            "password": self.password.text() if self.encrypt_pdf.isChecked() else "",
        }

    def clear_sensitive_fields(self) -> None:
        self.password.clear()
        self.password_confirm.clear()
        self.encrypt_pdf.setChecked(False)
