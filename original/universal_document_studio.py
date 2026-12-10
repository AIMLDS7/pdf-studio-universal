from __future__ import annotations

"""Universal Document Studio 3.0

Desktop document editor for combining PDFs, office documents and images.
Features: page preview, crop, polygon clip, enhancements, experimental dewarp, redaction, OCR/PDF-A and multi-format export.

Office conversion requires LibreOffice. The application works locally/offline.
"""

import os
import json
import hashlib
import secrets
import uuid
import shutil
import subprocess
import sys
import tempfile
import traceback
from dataclasses import dataclass, field, replace
from pathlib import Path
from typing import Optional

import fitz  # PyMuPDF
import numpy as np
import cv2
from PIL import Image, ImageOps, ImageSequence

from PySide6.QtCore import Qt, QSize, QPointF, Signal
from PySide6.QtGui import (
    QAction, QColor, QFont, QImage, QPainter, QPen, QPixmap, QIcon,
)
from PySide6.QtWidgets import (
    QApplication, QComboBox, QDialog, QFileDialog, QFrame, QHBoxLayout, QInputDialog,
    QLabel, QMainWindow, QMessageBox, QPushButton, QSizePolicy, QSplitter,
    QStatusBar, QToolBar, QVBoxLayout, QWidget, QListWidget, QListWidgetItem,
    QAbstractItemView, QGraphicsView, QGraphicsScene, QGraphicsPixmapItem,
    QGraphicsPolygonItem, QGraphicsEllipseItem, QProgressDialog, QCheckBox,
    QLineEdit, QFormLayout, QDialogButtonBox, QSlider, QGroupBox, QSpinBox,
)

APP_NAME = "Universal Document Studio"
APP_VERSION = "3.0"
PDF_EXTENSIONS = {".pdf"}
IMAGE_EXTENSIONS = {".png", ".jpg", ".jpeg", ".bmp", ".tif", ".tiff", ".gif", ".webp"}
OFFICE_EXTENSIONS = {
    ".doc", ".docx", ".odt", ".rtf",
    ".xls", ".xlsx", ".ods", ".csv",
    ".ppt", ".pptx", ".odp",
}
TEXT_EXTENSIONS = {".txt"}
SUPPORTED_EXTENSIONS = PDF_EXTENSIONS | IMAGE_EXTENSIONS | OFFICE_EXTENSIONS | TEXT_EXTENSIONS


@dataclass
class DocumentPage:
    source_path: Path
    kind: str                    # "pdf" or "image"
    page_index: int = 0           # PDF page index or image frame index
    label: str = ""
    page_id: str = field(default_factory=lambda: str(uuid.uuid4()))
    rotation: int = 0             # additional clockwise rotation by user
    crop_quad: Optional[tuple] = None  # four normalized points: TL, TR, BR, BL
    crop_polygon: Optional[tuple] = None  # 8+ normalized points for irregular polygon clipping
    enhancements: dict = field(default_factory=dict)
    curve_x: float = 0.0  # experimental curvature correction, fraction of page width
    curve_y: float = 0.0  # experimental curvature correction, fraction of page height
    redactions: list = field(default_factory=list)  # normalized rectangles: x0,y0,x1,y1
    source_password: Optional[str] = field(default=None, repr=False, compare=False)  # memory-only credential

    def display_label(self) -> str:
        return self.label or f"{self.source_path.name} — page {self.page_index + 1}"


def find_libreoffice() -> Optional[str]:
    for executable in ("libreoffice", "soffice"):
        found = shutil.which(executable)
        if found:
            return found
    if os.name == "nt":
        roots = [os.environ.get("PROGRAMFILES", r"C:\Program Files"),
                 os.environ.get("PROGRAMFILES(X86)", r"C:\Program Files (x86)")]
        for root in roots:
            candidate = Path(root) / "LibreOffice" / "program" / "soffice.exe"
            if candidate.exists():
                return str(candidate)
    if sys.platform == "darwin":
        candidate = Path("/Applications/LibreOffice.app/Contents/MacOS/soffice")
        if candidate.exists():
            return str(candidate)
    return None


def convert_office_file(source: Path, destination_dir: Path, libreoffice: str) -> Path:
    """Convert an Office file to PDF using an isolated LibreOffice profile."""
    unique_dir = destination_dir / f"office_{abs(hash(str(source.resolve())))}"
    unique_dir.mkdir(parents=True, exist_ok=True)
    profile = unique_dir / "profile"
    command = [
        libreoffice,
        f"-env:UserInstallation={profile.as_uri()}",
        "--headless", "--convert-to", "pdf", "--outdir", str(unique_dir), str(source)
    ]
    result = subprocess.run(command, capture_output=True, text=True, timeout=240)
    converted = unique_dir / f"{source.stem}.pdf"
    if result.returncode != 0 or not converted.exists():
        detail = (result.stderr or result.stdout or "LibreOffice returned no details").strip()
        raise RuntimeError(f"Could not convert {source.name} to PDF.\n{detail}")
    return converted


def text_file_to_pdf(source: Path, destination: Path) -> Path:
    """Create a plain, paginated PDF from a UTF-8/Windows text file."""
    from reportlab.lib.pagesizes import A4
    from reportlab.pdfbase.pdfmetrics import stringWidth
    from reportlab.pdfgen import canvas

    try:
        text = source.read_text(encoding="utf-8-sig")
    except UnicodeDecodeError:
        text = source.read_text(encoding="cp1252", errors="replace")

    page_w, page_h = A4
    margin, font_size, line_h = 42, 9, 12
    pdf = canvas.Canvas(str(destination), pagesize=A4)
    pdf.setTitle(source.name)
    y = page_h - margin
    pdf.setFont("Courier", font_size)
    for raw in text.splitlines() or [""]:
        words = raw.expandtabs(4).split()
        line, wrapped = "", []
        if not words:
            wrapped = [""]
        else:
            for word in words:
                candidate = word if not line else line + " " + word
                if stringWidth(candidate, "Courier", font_size) <= page_w - 2 * margin:
                    line = candidate
                else:
                    if line:
                        wrapped.append(line)
                    line = word
            if line:
                wrapped.append(line)
        for value in wrapped:
            if y < margin:
                pdf.showPage()
                pdf.setFont("Courier", font_size)
                y = page_h - margin
            pdf.drawString(margin, y, value[:500])
            y -= line_h
    pdf.save()
    return destination


def order_quad(points: np.ndarray) -> np.ndarray:
    """Return points in TL, TR, BR, BL order."""
    pts = np.asarray(points, dtype=np.float32).reshape(4, 2)
    sums = pts.sum(axis=1)
    diffs = np.diff(pts, axis=1).reshape(-1)
    return np.array([
        pts[np.argmin(sums)],
        pts[np.argmin(diffs)],
        pts[np.argmax(sums)],
        pts[np.argmax(diffs)],
    ], dtype=np.float32)


def detect_document_quad(image: Image.Image) -> Optional[tuple]:
    """Detect the largest plausible four-corner page in an image.

    Returns normalized TL, TR, BR, BL points, or None when detection is uncertain.
    """
    rgb = np.asarray(image.convert("RGB"))
    h, w = rgb.shape[:2]
    if min(w, h) < 80:
        return None
    scale = min(1.0, 1400.0 / max(w, h))
    small = cv2.resize(rgb, None, fx=scale, fy=scale, interpolation=cv2.INTER_AREA) if scale < 1 else rgb
    gray = cv2.cvtColor(small, cv2.COLOR_RGB2GRAY)
    blur = cv2.GaussianBlur(gray, (5, 5), 0)
    edges = cv2.Canny(blur, 40, 130)
    edges = cv2.dilate(edges, np.ones((3, 3), np.uint8), iterations=2)
    contours, _ = cv2.findContours(edges, cv2.RETR_LIST, cv2.CHAIN_APPROX_SIMPLE)
    contours = sorted(contours, key=cv2.contourArea, reverse=True)[:30]
    sh, sw = small.shape[:2]
    for contour in contours:
        area = cv2.contourArea(contour)
        if area < (sw * sh * 0.08):
            continue
        perimeter = cv2.arcLength(contour, True)
        approx = cv2.approxPolyDP(contour, 0.02 * perimeter, True)
        if len(approx) == 4 and cv2.isContourConvex(approx):
            quad = order_quad(approx.reshape(4, 2).astype(np.float32))
            if scale < 1:
                quad /= scale
            quad[:, 0] = np.clip(quad[:, 0] / max(1, w - 1), 0, 1)
            quad[:, 1] = np.clip(quad[:, 1] / max(1, h - 1), 0, 1)
            return tuple((float(x), float(y)) for x, y in quad)
    return None


def perspective_warp(image: Image.Image, normalized_quad: tuple) -> Image.Image:
    """Flatten a four-corner quadrilateral into a rectangular RGB image."""
    rgb = np.asarray(image.convert("RGB"))
    h, w = rgb.shape[:2]
    src = np.array([[x * (w - 1), y * (h - 1)] for x, y in normalized_quad], dtype=np.float32)
    tl, tr, br, bl = src
    width_a = np.linalg.norm(br - bl)
    width_b = np.linalg.norm(tr - tl)
    height_a = np.linalg.norm(tr - br)
    height_b = np.linalg.norm(tl - bl)
    out_w = max(2, int(round(max(width_a, width_b))))
    out_h = max(2, int(round(max(height_a, height_b))))
    dst = np.array([[0, 0], [out_w - 1, 0], [out_w - 1, out_h - 1], [0, out_h - 1]], dtype=np.float32)
    transform = cv2.getPerspectiveTransform(src, dst)
    corrected = cv2.warpPerspective(
        rgb, transform, (out_w, out_h), flags=cv2.INTER_CUBIC,
        borderMode=cv2.BORDER_REPLICATE
    )
    return Image.fromarray(corrected, "RGB")


def polygon_mask_crop(image: Image.Image, normalized_points: tuple) -> Image.Image:
    """Clip to a user-defined polygon and return its tight rectangular canvas."""
    rgb = np.asarray(image.convert("RGB"))
    height, width = rgb.shape[:2]
    points = np.array([[x * (width - 1), y * (height - 1)] for x, y in normalized_points], dtype=np.float32)
    if len(points) < 4:
        raise ValueError("An irregular crop needs at least four points.")
    integer_points = np.round(points).astype(np.int32)
    if abs(cv2.contourArea(integer_points)) < 100:
        raise ValueError("The polygon crop area is too small.")
    mask = np.zeros((height, width), dtype=np.uint8)
    cv2.fillPoly(mask, [integer_points], 255)
    x, y, w, h = cv2.boundingRect(integer_points)
    cropped = rgb[y:y+h, x:x+w].copy()
    cropped_mask = mask[y:y+h, x:x+w]
    # White outside the selected polygon prevents transparent/black wedges in document exports.
    cropped[cropped_mask == 0] = 255
    return Image.fromarray(cropped, "RGB")


def curve_correct(image: Image.Image, curve_x: float = 0.0, curve_y: float = 0.0) -> Image.Image:
    """Apply a controlled, low-order inverse bow correction.

    This is an experimental manual correction for mild page curvature, not a
    replacement for calibrated book-page mesh dewarping.
    """
    if abs(curve_x) < 1e-6 and abs(curve_y) < 1e-6:
        return image
    rgb = np.asarray(image.convert("RGB"))
    h, w = rgb.shape[:2]
    xx, yy = np.meshgrid(np.arange(w, dtype=np.float32), np.arange(h, dtype=np.float32))
    nx = (xx / max(1, w - 1)) * 2.0 - 1.0
    ny = (yy / max(1, h - 1)) * 2.0 - 1.0
    # Displacement is strongest at the centre of the opposing axis and fades at edges.
    map_x = xx + (curve_x * w) * (1.0 - ny * ny)
    map_y = yy + (curve_y * h) * (1.0 - nx * nx)
    corrected = cv2.remap(rgb, map_x, map_y, cv2.INTER_CUBIC, borderMode=cv2.BORDER_REPLICATE)
    return Image.fromarray(corrected, "RGB")


def enhance_document_image(image: Image.Image, settings: dict) -> Image.Image:
    """Apply deterministic, non-destructive image enhancements to a rendered copy."""
    if not settings:
        return image
    rgb = np.asarray(image.convert("RGB"))
    work = rgb.copy()
    if settings.get("deskew"):
        gray_for_angle = cv2.cvtColor(work, cv2.COLOR_RGB2GRAY)
        _, binary_for_angle = cv2.threshold(gray_for_angle, 0, 255, cv2.THRESH_BINARY_INV + cv2.THRESH_OTSU)
        coords = np.column_stack(np.where(binary_for_angle > 0))
        if len(coords) > 100:
            angle = cv2.minAreaRect(coords)[-1]
            angle = -(90 + angle) if angle < -45 else -angle
            if 0.15 < abs(angle) < 15:
                h, w = work.shape[:2]
                matrix = cv2.getRotationMatrix2D((w / 2, h / 2), angle, 1.0)
                work = cv2.warpAffine(work, matrix, (w, h), flags=cv2.INTER_CUBIC,
                                      borderMode=cv2.BORDER_REPLICATE)
    if settings.get("grayscale") or settings.get("binarize"):
        gray = cv2.cvtColor(work, cv2.COLOR_RGB2GRAY)
        if settings.get("denoise"):
            gray = cv2.fastNlMeansDenoising(gray, None, h=10, templateWindowSize=7, searchWindowSize=21)
        if settings.get("contrast"):
            gray = cv2.createCLAHE(clipLimit=2.0, tileGridSize=(8, 8)).apply(gray)
        if settings.get("binarize"):
            gray = cv2.adaptiveThreshold(gray, 255, cv2.ADAPTIVE_THRESH_GAUSSIAN_C,
                                         cv2.THRESH_BINARY, 31, 11)
        work = cv2.cvtColor(gray, cv2.COLOR_GRAY2RGB)
    else:
        if settings.get("denoise"):
            work = cv2.fastNlMeansDenoisingColored(work, None, 5, 5, 7, 21)
        if settings.get("contrast"):
            lab = cv2.cvtColor(work, cv2.COLOR_RGB2LAB)
            l, a, b = cv2.split(lab)
            l = cv2.createCLAHE(clipLimit=2.0, tileGridSize=(8, 8)).apply(l)
            work = cv2.cvtColor(cv2.merge((l, a, b)), cv2.COLOR_LAB2RGB)
    if settings.get("whiten_background"):
        hsv = cv2.cvtColor(work, cv2.COLOR_RGB2HSV)
        low_saturation = hsv[:, :, 1] < 38
        bright = hsv[:, :, 2] > 170
        work[low_saturation & bright] = 255
    if settings.get("sharpen"):
        blurred = cv2.GaussianBlur(work, (0, 0), 1.2)
        work = cv2.addWeighted(work, 1.45, blurred, -0.45, 0)
    return Image.fromarray(np.clip(work, 0, 255).astype(np.uint8), "RGB")


def apply_redactions(image: Image.Image, rectangles: list) -> Image.Image:
    """Burn normalized redaction rectangles into pixels before export."""
    if not rectangles:
        return image
    from PIL import ImageDraw
    result = image.convert("RGB").copy()
    draw = ImageDraw.Draw(result)
    width, height = result.size
    for x0, y0, x1, y1 in rectangles:
        left = int(np.clip(min(x0, x1), 0, 1) * (width - 1))
        top = int(np.clip(min(y0, y1), 0, 1) * (height - 1))
        right = int(np.clip(max(x0, x1), 0, 1) * (width - 1))
        bottom = int(np.clip(max(y0, y1), 0, 1) * (height - 1))
        if right > left and bottom > top:
            draw.rectangle((left, top, right, bottom), fill=(0, 0, 0))
    return result


def find_ocrmypdf() -> Optional[str]:
    return shutil.which("ocrmypdf") or shutil.which("ocrmypdf.exe")


def find_tesseract() -> Optional[str]:
    return shutil.which("tesseract") or shutil.which("tesseract.exe")


class CropPreview(QGraphicsView):
    """Image preview with draggable crop controls and rectangle redaction selection."""
    redactionSelected = Signal(tuple)
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setScene(QGraphicsScene(self))
        self.setRenderHints(QPainter.RenderHint.Antialiasing | QPainter.RenderHint.SmoothPixmapTransform)
        self.setBackgroundBrush(QColor("#20242b"))
        self.setFrameShape(QFrame.Shape.NoFrame)
        self.setDragMode(QGraphicsView.DragMode.NoDrag)
        self.setMinimumSize(420, 420)
        self._image_item = None
        self._polygon_item = None
        self._handle_items = []
        self._image_size = (0, 0)
        self._points = None
        self._crop_mode = False
        self._drag_index = None
        self._redaction_mode = False
        self._redact_start = None
        self._redact_item = None

    def set_image(self, image: Image.Image, crop_mode=False, points=None):
        self.scene().clear()
        self._image_item = None
        self._polygon_item = None
        self._handle_items = []
        self._image_size = image.size
        self._crop_mode = crop_mode
        self._drag_index = None
        self._redaction_mode = False
        self._redact_start = None
        self._redact_item = None
        rgb = image.convert("RGB")
        data = rgb.tobytes("raw", "RGB")
        qimage = QImage(data, rgb.width, rgb.height, rgb.width * 3, QImage.Format.Format_RGB888).copy()
        pixmap = QPixmap.fromImage(qimage)
        self._image_item = self.scene().addPixmap(pixmap)
        self._image_item.setZValue(0)
        self.scene().setSceneRect(0, 0, rgb.width, rgb.height)
        if crop_mode:
            if points is None:
                points = ((0.02, 0.02), (0.98, 0.02), (0.98, 0.98), (0.02, 0.98))
            self.set_crop_points(points)
        else:
            self._points = None
        self.fitInView(self.sceneRect(), Qt.AspectRatioMode.KeepAspectRatio)

    def set_crop_points(self, points):
        # Public crop-point API accepts normalized [0, 1] coordinates.
        width, height = self._image_size
        self._points = [
            (float(x) * max(1, width - 1), float(y) * max(1, height - 1))
            for x, y in points
        ]
        self._redraw_overlay()

    def normalized_points(self):
        if not self._points:
            return None
        return tuple((x / max(1, self._image_size[0] - 1), y / max(1, self._image_size[1] - 1))
                     for x, y in self._points)

    def set_redaction_mode(self, enabled=True):
        self._crop_mode = False
        self._redaction_mode = enabled
        self._points = None
        self._redraw_overlay()

    def _redraw_overlay(self):
        if self._polygon_item is not None:
            self.scene().removeItem(self._polygon_item)
        for item in self._handle_items:
            self.scene().removeItem(item)
        self._handle_items = []
        if not self._crop_mode or not self._points:
            return
        from PySide6.QtGui import QPolygonF
        polygon = QPolygonF([QPointF(x, y) for x, y in self._points])
        pen = QPen(QColor("#20d6a0"), max(3, max(self._image_size) / 650))
        pen.setCosmetic(True)
        self._polygon_item = self.scene().addPolygon(polygon, pen)
        self._polygon_item.setZValue(5)
        radius = max(18, max(self._image_size) * 0.012)
        for idx, (x, y) in enumerate(self._points):
            handle = self.scene().addEllipse(
                x - radius, y - radius, radius * 2, radius * 2,
                QPen(QColor("#ffffff"), max(2, radius / 8)), QColor("#087f65")
            )
            handle.setZValue(10 + idx)
            self._handle_items.append(handle)

    def mousePressEvent(self, event):
        if self._redaction_mode and event.button() == Qt.MouseButton.LeftButton:
            self._redact_start = self.mapToScene(event.position().toPoint())
            if self._redact_item is not None:
                self.scene().removeItem(self._redact_item)
            self._redact_item = self.scene().addRect(0, 0, 1, 1, QPen(QColor("#ff3030"), 3), QColor(255, 0, 0, 70))
            self._redact_item.setZValue(20)
            event.accept()
            return
        if self._crop_mode and self._points and event.button() == Qt.MouseButton.LeftButton:
            scene_pos = self.mapToScene(event.position().toPoint())
            threshold = max(18, max(self._image_size) * 0.025)
            distances = [((scene_pos.x() - x) ** 2 + (scene_pos.y() - y) ** 2) ** 0.5
                         for x, y in self._points]
            nearest = int(np.argmin(distances))
            if distances[nearest] <= threshold:
                self._drag_index = nearest
                event.accept()
                return
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event):
        if self._redaction_mode and self._redact_start is not None:
            from PySide6.QtCore import QRectF
            current = self.mapToScene(event.position().toPoint())
            rect = QRectF(self._redact_start, current).normalized()
            if self._redact_item is not None:
                self._redact_item.setRect(rect)
            event.accept()
            return
        if self._drag_index is not None:
            pos = self.mapToScene(event.position().toPoint())
            x = float(np.clip(pos.x(), 0, self._image_size[0] - 1))
            y = float(np.clip(pos.y(), 0, self._image_size[1] - 1))
            self._points[self._drag_index] = (x, y)
            self._redraw_overlay()
            event.accept()
            return
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event):
        if self._redaction_mode and self._redact_start is not None:
            current = self.mapToScene(event.position().toPoint())
            x0, x1 = sorted((self._redact_start.x(), current.x()))
            y0, y1 = sorted((self._redact_start.y(), current.y()))
            width, height = self._image_size
            x0 = float(np.clip(x0, 0, width - 1))
            x1 = float(np.clip(x1, 0, width - 1))
            y0 = float(np.clip(y0, 0, height - 1))
            y1 = float(np.clip(y1, 0, height - 1))
            if x1 - x0 >= 4 and y1 - y0 >= 4:
                rect = (x0 / max(1, width - 1), y0 / max(1, height - 1),
                        x1 / max(1, width - 1), y1 / max(1, height - 1))
                self.redactionSelected.emit(rect)
            self._redact_start = None
            event.accept()
            return
        if self._drag_index is not None:
            self._drag_index = None
            event.accept()
            return
        super().mouseReleaseEvent(event)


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

    def values(self):
        return {key: control.isChecked() for key, control in self.checks.items() if control.isChecked()}


class CurveCorrectionDialog(QDialog):
    def __init__(self, curve_x: float, curve_y: float, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Experimental curvature correction")
        self.setMinimumWidth(430)
        layout = QVBoxLayout(self)
        warning = QLabel("Use for mild page bow only. Strong or irregular book curvature requires a dedicated mesh-dewarping workflow. Preview the result before export.")
        warning.setWordWrap(True)
        layout.addWidget(warning)
        self.sliders = {}
        self.labels = {}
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
            self.labels[key] = label
            layout.addWidget(group)
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel | QDialogButtonBox.StandardButton.Reset)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        buttons.button(QDialogButtonBox.StandardButton.Reset).clicked.connect(self.reset)
        layout.addWidget(buttons)

    def reset(self, *_):
        for slider in self.sliders.values():
            slider.setValue(0)

    def values(self):
        return self.sliders["x"].value() / 100.0, self.sliders["y"].value() / 100.0


class ExportOptionsDialog(QDialog):
    def __init__(self, page_count: int, parent=None, allow_password=True):
        super().__init__(parent)
        self.setWindowTitle("Export settings")
        self.setMinimumWidth(440)
        layout = QVBoxLayout(self)
        form = QFormLayout()
        self.title = QLineEdit("Document Studio export")
        self.author = QLineEdit("")
        self.subject = QLineEdit("")
        self.keywords = QLineEdit("")
        form.addRow("Title", self.title)
        form.addRow("Author", self.author)
        form.addRow("Subject", self.subject)
        form.addRow("Keywords", self.keywords)
        layout.addLayout(form)
        self.page_numbers = QCheckBox("Add page numbers to PDF output")
        self.bookmarks = QCheckBox("Create a bookmark for each page")
        self.bookmarks.setChecked(True)
        self.compress = QCheckBox("Optimise/compress PDF output")
        self.compress.setChecked(True)
        self.quality = QComboBox()
        self.quality.addItems(["High quality", "Balanced", "Small file"])
        self.resolution = QComboBox()
        self.resolution.addItems(["150 DPI", "300 DPI", "600 DPI"])
        self.ocr_language = QLineEdit("eng")
        self.ocr_language.setPlaceholderText("For example: eng or eng+deu")
        self.encrypt_pdf = QCheckBox("Password-protect exported PDF (AES-256)")
        self.password = QLineEdit()
        self.password.setEchoMode(QLineEdit.EchoMode.Password)
        self.password.setMaxLength(40)
        self.password.setEnabled(False)
        self.password_confirm = QLineEdit()
        self.password_confirm.setEchoMode(QLineEdit.EchoMode.Password)
        self.password_confirm.setMaxLength(40)
        self.password_confirm.setEnabled(False)
        self.encrypt_pdf.toggled.connect(self.password.setEnabled)
        self.encrypt_pdf.toggled.connect(self.password_confirm.setEnabled)
        self.encrypt_pdf.setEnabled(allow_password)
        form2 = QFormLayout()
        form2.addRow("Image quality", self.quality)
        form2.addRow("Render resolution", self.resolution)
        form2.addRow("OCR language codes", self.ocr_language)
        form2.addRow("PDF open password", self.password)
        form2.addRow("Confirm password", self.password_confirm)
        layout.addWidget(self.encrypt_pdf)
        layout.addWidget(self.page_numbers)
        layout.addWidget(self.bookmarks)
        layout.addWidget(self.compress)
        layout.addLayout(form2)
        note = QLabel(f"{page_count} pages will be exported. Searchable PDF needs Tesseract; PDF/A-2b needs OCRmyPDF and Tesseract.")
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

    def values(self):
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
        buttons.button(QDialogButtonBox.StandardButton.Open).clicked.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)
        if results:
            self.list_widget.setCurrentRow(0)

    def selected_row(self):
        item = self.list_widget.currentItem()
        return item.data(Qt.ItemDataRole.UserRole) if item else None


class DocumentStudio(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle(f"{APP_NAME} {APP_VERSION}")
        self.resize(1360, 850)
        self.setMinimumSize(1050, 680)
        self.temp_manager = tempfile.TemporaryDirectory(prefix="document_studio_")
        self.temp_dir = Path(self.temp_manager.name)
        self.libreoffice = find_libreoffice()
        self._crop_source_image = None
        self._crop_active = False
        self._crop_mode_type = "quad"
        self._export_settings = {}
        self.current_project_path: Optional[Path] = None
        self._build_ui()
        self._apply_styles()
        self.setAcceptDrops(True)

    def closeEvent(self, event):
        try:
            self.temp_manager.cleanup()
        finally:
            event.accept()

    def _build_ui(self):
        self.setStatusBar(QStatusBar(self))
        self.statusBar().showMessage("Ready — add PDF, Office, image or text files.")

        toolbar = QToolBar("Main tools", self)
        toolbar.setMovable(False)
        toolbar.setIconSize(QSize(18, 18))
        self.addToolBar(toolbar)
        self._add_action(toolbar, "Add files", self.add_files)
        self._add_action(toolbar, "Add folder", self.add_folder)
        self._add_action(toolbar, "Open project", self.open_project)
        self._add_action(toolbar, "Save project", self.save_project)
        toolbar.addSeparator()
        self._add_action(toolbar, "Rotate left", lambda: self.rotate_selected(-90))
        self._add_action(toolbar, "Rotate right", lambda: self.rotate_selected(90))
        self._add_action(toolbar, "Duplicate page", self.duplicate_page)
        self._add_action(toolbar, "Delete page", self.delete_selected)
        toolbar.addSeparator()
        self._add_action(toolbar, "Perspective crop", self.begin_crop)
        self._add_action(toolbar, "Auto detect", self.auto_detect_crop)
        self._add_action(toolbar, "Apply crop", self.apply_crop)
        self._add_action(toolbar, "Reset crop", self.reset_crop)
        toolbar.addSeparator()
        self._add_action(toolbar, "8-point polygon", self.begin_polygon_crop)
        self._add_action(toolbar, "Enhance page", self.enhance_selected_page)
        self._add_action(toolbar, "Curve correction", self.correct_curvature)
        self._add_action(toolbar, "Redact area", self.begin_redaction)
        self._add_action(toolbar, "Clear redactions", self.clear_redactions)
        toolbar.addSeparator()
        toolbar.addWidget(QLabel("Find in workspace:"))
        self.search_input = QLineEdit()
        self.search_input.setPlaceholderText("Search text across pages…")
        self.search_input.setMaximumWidth(230)
        self.search_input.returnPressed.connect(self.search_workspace)
        toolbar.addWidget(self.search_input)
        self._add_action(toolbar, "Find", self.search_workspace)

        splitter = QSplitter(Qt.Orientation.Horizontal)
        splitter.setChildrenCollapsible(False)
        left_panel = QWidget()
        left_layout = QVBoxLayout(left_panel)
        left_layout.setContentsMargins(12, 12, 8, 12)
        heading = QLabel("PAGES")
        heading.setObjectName("PanelHeading")
        left_layout.addWidget(heading)
        self.page_list = QListWidget()
        self.page_list.setIconSize(QSize(72, 92))
        self.page_list.setSpacing(5)
        self.page_list.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)
        self.page_list.setDragDropMode(QAbstractItemView.DragDropMode.InternalMove)
        self.page_list.setDefaultDropAction(Qt.DropAction.MoveAction)
        self.page_list.setMovement(QListWidget.Movement.Snap)
        self.page_list.setResizeMode(QListWidget.ResizeMode.Adjust)
        self.page_list.currentItemChanged.connect(self.on_page_selected)
        left_layout.addWidget(self.page_list, 1)
        page_buttons = QHBoxLayout()
        self._button(page_buttons, "Remove", self.delete_selected)
        self._button(page_buttons, "Duplicate", self.duplicate_page)
        left_layout.addLayout(page_buttons)

        right_panel = QWidget()
        right_layout = QVBoxLayout(right_panel)
        right_layout.setContentsMargins(8, 12, 12, 12)
        self.preview_title = QLabel("PREVIEW — select a page")
        self.preview_title.setObjectName("PanelHeading")
        right_layout.addWidget(self.preview_title)
        self.preview = CropPreview()
        self.preview.redactionSelected.connect(self._add_redaction)
        right_layout.addWidget(self.preview, 1)
        self.crop_help = QLabel(
            "Perspective crop: click the crop tool, then drag the four green corner handles "
            "onto the document corners. Use Auto detect as a starting point."
        )
        self.crop_help.setWordWrap(True)
        self.crop_help.setObjectName("Hint")
        right_layout.addWidget(self.crop_help)

        export_row = QHBoxLayout()
        export_row.addWidget(QLabel("Export as"))
        self.export_format = QComboBox()
        self.export_format.addItems(["PDF document", "Searchable PDF (OCR)", "PDF/A-2b (OCR)", "DOCX (text extraction)", "TXT (text extraction)", "Split PDF (one page/file)", "JPG images", "PNG images", "Multipage TIFF"])
        self.export_format.setMinimumWidth(170)
        export_row.addWidget(self.export_format)
        export_row.addStretch(1)
        export_button = QPushButton("Export document")
        export_button.setObjectName("PrimaryButton")
        export_button.clicked.connect(self.export_document)
        export_row.addWidget(export_button)
        right_layout.addLayout(export_row)

        splitter.addWidget(left_panel)
        splitter.addWidget(right_panel)
        splitter.setSizes([330, 1030])
        self.setCentralWidget(splitter)

        self._add_menu_actions()

    def _add_action(self, toolbar, text, callback):
        action = QAction(text, self)
        action.triggered.connect(callback)
        toolbar.addAction(action)
        return action

    def _button(self, layout, text, callback):
        button = QPushButton(text)
        button.clicked.connect(callback)
        layout.addWidget(button)
        return button

    def _add_menu_actions(self):
        file_menu = self.menuBar().addMenu("File")
        add_action = QAction("Add files…", self)
        add_action.triggered.connect(self.add_files)
        file_menu.addAction(add_action)
        folder_action = QAction("Add folder…", self)
        folder_action.triggered.connect(self.add_folder)
        file_menu.addAction(folder_action)
        file_menu.addSeparator()
        open_project_action = QAction("Open project…", self)
        open_project_action.setShortcut("Ctrl+O")
        open_project_action.triggered.connect(self.open_project)
        file_menu.addAction(open_project_action)
        save_project_action = QAction("Save project", self)
        save_project_action.setShortcut("Ctrl+S")
        save_project_action.triggered.connect(self.save_project)
        file_menu.addAction(save_project_action)
        save_as_action = QAction("Save project as…", self)
        save_as_action.triggered.connect(self.save_project_as)
        file_menu.addAction(save_as_action)
        file_menu.addSeparator()
        export_action = QAction("Export…", self)
        export_action.triggered.connect(self.export_document)
        file_menu.addAction(export_action)
        search_action = QAction("Find in workspace…", self)
        search_action.setShortcut("Ctrl+F")
        search_action.triggered.connect(self.search_workspace)
        file_menu.addAction(search_action)
        file_menu.addSeparator()
        exit_action = QAction("Exit", self)
        exit_action.triggered.connect(self.close)
        file_menu.addAction(exit_action)

        edit_menu = self.menuBar().addMenu("Edit")
        for title, callback in [
            ("Rotate left", lambda: self.rotate_selected(-90)),
            ("Rotate right", lambda: self.rotate_selected(90)),
            ("Duplicate page", self.duplicate_page),
            ("Delete page", self.delete_selected),
            ("Perspective crop", self.begin_crop),
            ("Apply crop", self.apply_crop),
            ("Reset crop", self.reset_crop),
            ("Eight-point polygon crop", self.begin_polygon_crop),
            ("Enhance selected page", self.enhance_selected_page),
            ("Experimental curve correction", self.correct_curvature),
            ("Redact selected area", self.begin_redaction),
            ("Clear redactions", self.clear_redactions),
        ]:
            action = QAction(title, self)
            action.triggered.connect(callback)
            edit_menu.addAction(action)

    def _apply_styles(self):
        self.setStyleSheet("""
            QMainWindow, QWidget { background: #f4f6f8; color: #202733; font-family: 'Segoe UI'; font-size: 10pt; }
            QToolBar { background: #ffffff; border: 0; border-bottom: 1px solid #dfe4ea; spacing: 5px; padding: 8px; }
            QToolButton { background: #ffffff; border: 1px solid #e1e6eb; border-radius: 6px; padding: 7px 10px; }
            QToolButton:hover { background: #edf7f4; border-color: #9acdbd; }
            QListWidget { background: #ffffff; border: 1px solid #e0e5eb; border-radius: 8px; padding: 6px; }
            QListWidget::item { padding: 7px; border-radius: 6px; }
            QListWidget::item:selected { background: #dff4ed; color: #145b49; border: 1px solid #9ed5c4; }
            QLabel#PanelHeading { color: #647181; font-weight: 700; letter-spacing: 1px; }
            QLabel#Hint { background: #eaf3f8; color: #40586c; border-radius: 6px; padding: 9px; }
            QPushButton { background: #ffffff; border: 1px solid #d8dfe6; border-radius: 6px; padding: 8px 12px; }
            QPushButton:hover { background: #f0f5f7; }
            QPushButton#PrimaryButton { background: #087f65; color: white; border: 0; font-weight: 600; padding: 10px 18px; }
            QPushButton#PrimaryButton:hover { background: #066b55; }
            QComboBox { background: white; border: 1px solid #d8dfe6; border-radius: 6px; padding: 7px; }
            QMenuBar { background: white; }
            QMenuBar::item { padding: 6px 10px; }
        """)

    # ---------- Import and page list ----------
    def add_files(self):
        paths, _ = QFileDialog.getOpenFileNames(
            self, "Select documents", str(Path.home()),
            "Supported files (*.pdf *.doc *.docx *.odt *.rtf *.xls *.xlsx *.ods *.csv *.ppt *.pptx *.odp *.png *.jpg *.jpeg *.bmp *.tif *.tiff *.gif *.webp *.txt);;All files (*.*)"
        )
        if paths:
            self.import_paths([Path(p) for p in paths])

    def add_folder(self):
        folder = QFileDialog.getExistingDirectory(self, "Select folder", str(Path.home()))
        if folder:
            paths = sorted([p for p in Path(folder).iterdir() if p.is_file()], key=lambda p: p.name.lower())
            self.import_paths(paths)

    def dragEnterEvent(self, event):
        if event.mimeData().hasUrls():
            event.acceptProposedAction()
        else:
            event.ignore()

    def dropEvent(self, event):
        paths = [Path(url.toLocalFile()) for url in event.mimeData().urls() if url.isLocalFile()]
        self.import_paths(paths)
        event.acceptProposedAction()

    def import_paths(self, paths):
        added = 0
        errors = []
        progress = QProgressDialog("Importing files…", "Cancel", 0, max(1, len(paths)), self)
        progress.setWindowTitle("Import documents")
        progress.setWindowModality(Qt.WindowModality.WindowModal)
        progress.show()
        for index, source in enumerate(paths):
            progress.setValue(index)
            QApplication.processEvents()
            if progress.wasCanceled():
                break
            if not source.exists() or not source.is_file():
                continue
            ext = source.suffix.lower()
            if ext not in SUPPORTED_EXTENSIONS:
                errors.append(f"Unsupported file: {source.name}")
                continue
            try:
                import_source = source
                if ext in OFFICE_EXTENSIONS:
                    if not self.libreoffice:
                        raise RuntimeError("LibreOffice is not installed. Install it to import Office documents.")
                    import_source = convert_office_file(source, self.temp_dir, self.libreoffice)
                elif ext in TEXT_EXTENSIONS:
                    import_source = text_file_to_pdf(source, self.temp_dir / f"text_{abs(hash(str(source.resolve())))}.pdf")

                if import_source.suffix.lower() == ".pdf":
                    source_password = None
                    with fitz.open(import_source) as pdf:
                        if pdf.needs_pass:
                            source_password, ok = QInputDialog.getText(
                                self, "PDF password required", f"Enter the opening password for {source.name}:",
                                QLineEdit.EchoMode.Password
                            )
                            if not ok:
                                raise RuntimeError("Password entry cancelled.")
                            if not pdf.authenticate(source_password):
                                raise RuntimeError("The supplied PDF password was not accepted.")
                        for page_index in range(pdf.page_count):
                            page = DocumentPage(
                                source_path=import_source, kind="pdf", page_index=page_index,
                                label=f"{source.name}  ·  Page {page_index + 1}",
                                source_password=source_password
                            )
                            self._add_page_item(page)
                            added += 1
                else:
                    with Image.open(import_source) as img:
                        frame_count = getattr(img, "n_frames", 1)
                        for frame_index in range(frame_count):
                            page = DocumentPage(
                                source_path=import_source, kind="image", page_index=frame_index,
                                label=f"{source.name}" + (f"  ·  Frame {frame_index + 1}" if frame_count > 1 else "")
                            )
                            self._add_page_item(page)
                            added += 1
            except Exception as exc:
                errors.append(f"{source.name}: {exc}")
        progress.setValue(max(1, len(paths)))
        if self.page_list.count() and self.page_list.currentRow() < 0:
            self.page_list.setCurrentRow(0)
        self.statusBar().showMessage(f"Imported {added} page(s). {self.page_list.count()} page(s) in workspace.")
        if errors:
            QMessageBox.warning(self, "Some files could not be imported", "\n\n".join(errors[:12]))

    # ---------- Project persistence ----------
    def _project_source_reference(self, source: Path, project_path: Path, assets_dir: Path) -> str:
        """Return a durable source reference; copy generated temp conversions beside the project."""
        source = source.resolve()
        managed_roots = [self.temp_dir.resolve()]
        if self.current_project_path:
            current_assets = self.current_project_path.parent / f"{self.current_project_path.stem}_assets"
            managed_roots.append(current_assets.resolve())
        is_managed = False
        for managed_root in managed_roots:
            try:
                source.relative_to(managed_root)
                is_managed = True
                break
            except ValueError:
                continue
        if not is_managed:
            return str(source)
        if not source.exists():
            raise FileNotFoundError(f"Temporary source is missing: {source}")
        digest = hashlib.sha256()
        with source.open("rb") as handle:
            for block in iter(lambda: handle.read(1024 * 1024), b""):
                digest.update(block)
        assets_dir.mkdir(parents=True, exist_ok=True)
        asset_name = f"{digest.hexdigest()[:20]}{source.suffix.lower()}"
        asset_path = assets_dir / asset_name
        if not asset_path.exists():
            shutil.copy2(source, asset_path)
        return os.path.relpath(asset_path, project_path.parent)

    def save_project(self, checked=False, force_dialog=False):
        pages = self.pages_in_order()
        if not pages:
            QMessageBox.information(self, "No pages", "Import documents before saving a project.")
            return
        if self.current_project_path and not force_dialog:
            target = self.current_project_path
        else:
            default_path = self.current_project_path or (Path.home() / "document_studio_project.udsproj")
            filename, _ = QFileDialog.getSaveFileName(
                self, "Save Document Studio project", str(default_path), "Document Studio project (*.udsproj)"
            )
            if not filename:
                return
            target = Path(filename).expanduser()
        if target.suffix.lower() != ".udsproj":
            target = target.with_suffix(".udsproj")
        assets_dir = target.parent / f"{target.stem}_assets"
        records = []
        temp_target = target.with_name(target.name + f".{os.getpid()}.partial")
        try:
            selected = self.current_page()
            for page in pages:
                source_ref = self._project_source_reference(page.source_path, target, assets_dir)
                records.append({
                    "page_id": page.page_id,
                    "source_path": source_ref,
                    "kind": page.kind,
                    "page_index": page.page_index,
                    "label": page.label,
                    "rotation": page.rotation,
                    "crop_quad": [list(point) for point in page.crop_quad] if page.crop_quad else None,
                    "crop_polygon": [list(point) for point in page.crop_polygon] if page.crop_polygon else None,
                    "enhancements": dict(page.enhancements),
                    "curve_x": page.curve_x,
                    "curve_y": page.curve_y,
                    "redactions": [list(rect) for rect in page.redactions],
                    # Intentionally do not serialise source_password or export passwords.
                })
            payload = {
                "project_format": "universal-document-studio-project",
                "schema_version": 1,
                "app_version": APP_VERSION,
                "selected_page_id": selected.page_id if selected else None,
                "pages": records,
            }
            target.parent.mkdir(parents=True, exist_ok=True)
            with temp_target.open("w", encoding="utf-8") as handle:
                json.dump(payload, handle, ensure_ascii=False, indent=2)
            os.replace(temp_target, target)
            self.current_project_path = target
            self.setWindowTitle(f"{APP_NAME} {APP_VERSION} — {target.name}")
            self.statusBar().showMessage(f"Project saved: {target}")
            QMessageBox.information(self, "Project saved", f"Saved {len(records)} page(s).\n\n{target}\n\nOriginal source files remain at their original locations. Generated Office/TXT conversion PDFs are stored in the adjacent assets folder.")
        except Exception as exc:
            QMessageBox.critical(self, "Could not save project", str(exc))
        finally:
            if temp_target.exists():
                temp_target.unlink(missing_ok=True)

    def save_project_as(self, checked=False):
        self.save_project(force_dialog=True)

    def open_project(self, checked=False):
        filename, _ = QFileDialog.getOpenFileName(
            self, "Open Document Studio project", str(Path.home()), "Document Studio project (*.udsproj);;JSON files (*.json)"
        )
        if not filename:
            return
        project_path = Path(filename).expanduser().resolve()
        try:
            with project_path.open("r", encoding="utf-8") as handle:
                payload = json.load(handle)
            if payload.get("project_format") != "universal-document-studio-project":
                raise ValueError("This file is not a Universal Document Studio project.")
            if payload.get("schema_version") != 1:
                raise ValueError(f"Unsupported project schema version: {payload.get('schema_version')}")
            page_records = payload.get("pages")
            if not isinstance(page_records, list) or not page_records:
                raise ValueError("The project does not contain any pages.")

            source_map = {}
            password_map = {}
            loaded_pages = []
            for record in page_records:
                raw_source = Path(record["source_path"])
                source_key = str(raw_source)
                if source_key in source_map:
                    source = source_map[source_key]
                else:
                    source = raw_source if raw_source.is_absolute() else (project_path.parent / raw_source).resolve()
                if not source.exists():
                    replacement, _ = QFileDialog.getOpenFileName(
                        self, f"Locate missing source: {source.name}", str(Path.home()),
                        "Supported files (*.pdf *.png *.jpg *.jpeg *.tif *.tiff *.bmp *.gif *.webp);;All files (*.*)"
                    )
                    if not replacement:
                        raise FileNotFoundError(f"Missing project source was not located: {source}")
                    source = Path(replacement).resolve()
                source_map[source_key] = source
                kind = record.get("kind")
                page_index = int(record.get("page_index", 0))
                source_password = None
                if kind == "pdf":
                    with fitz.open(source) as document:
                        if document.needs_pass:
                            cache_key = str(source)
                            source_password = password_map.get(cache_key)
                            if source_password is None:
                                source_password, ok = QInputDialog.getText(
                                    self, "PDF password required", f"Enter the opening password for {source.name}:",
                                    QLineEdit.EchoMode.Password
                                )
                                if not ok:
                                    raise RuntimeError(f"Password entry cancelled for {source.name}.")
                                if not document.authenticate(source_password):
                                    raise RuntimeError(f"Incorrect password for {source.name}.")
                                password_map[cache_key] = source_password
                            elif not document.authenticate(source_password):
                                raise RuntimeError(f"Stored session password is no longer valid for {source.name}.")
                        if page_index < 0 or page_index >= document.page_count:
                            raise ValueError(f"Invalid page index {page_index} in {source.name}.")
                elif kind == "image":
                    with Image.open(source) as image:
                        frame_count = getattr(image, "n_frames", 1)
                        if page_index < 0 or page_index >= frame_count:
                            raise ValueError(f"Invalid image frame {page_index} in {source.name}.")
                else:
                    raise ValueError(f"Unknown page source type: {kind!r}")

                quad = record.get("crop_quad")
                polygon = record.get("crop_polygon")
                loaded_pages.append(DocumentPage(
                    source_path=source,
                    kind=kind,
                    page_index=page_index,
                    label=str(record.get("label") or source.name),
                    page_id=str(record.get("page_id") or uuid.uuid4()),
                    rotation=int(record.get("rotation", 0)) % 360,
                    crop_quad=tuple(tuple(float(value) for value in point) for point in quad) if quad else None,
                    crop_polygon=tuple(tuple(float(value) for value in point) for point in polygon) if polygon else None,
                    enhancements=dict(record.get("enhancements") or {}),
                    curve_x=float(record.get("curve_x", 0.0)),
                    curve_y=float(record.get("curve_y", 0.0)),
                    redactions=[tuple(float(value) for value in rect) for rect in record.get("redactions", [])],
                    source_password=source_password,
                ))

            if self.page_list.count():
                answer = QMessageBox.question(
                    self, "Replace current workspace?",
                    "Opening this project replaces all pages currently in the workspace. Continue?",
                    QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No
                )
                if answer != QMessageBox.StandardButton.Yes:
                    return
            self.page_list.clear()
            for page in loaded_pages:
                self._add_page_item(page)
            selected_id = payload.get("selected_page_id")
            selected_row = next((i for i, page in enumerate(loaded_pages) if page.page_id == selected_id), 0)
            self.page_list.setCurrentRow(selected_row)
            self.current_project_path = project_path
            self.setWindowTitle(f"{APP_NAME} {APP_VERSION} — {project_path.name}")
            self.statusBar().showMessage(f"Opened project: {len(loaded_pages)} page(s).")
        except Exception as exc:
            QMessageBox.critical(self, "Could not open project", str(exc))

    def _add_page_item(self, page: DocumentPage, row: Optional[int] = None):
        item = QListWidgetItem(page.display_label())
        item.setData(Qt.ItemDataRole.UserRole, page)
        item.setSizeHint(QSize(0, 112))
        try:
            image = self.render_page(page, dpi=35, apply_crop=True)
            thumb = image.copy()
            thumb.thumbnail((72, 90), Image.Resampling.LANCZOS)
            qimage = QImage(thumb.tobytes("raw", "RGB"), thumb.width, thumb.height,
                            thumb.width * 3, QImage.Format.Format_RGB888).copy()
            item.setIcon(QIcon(QPixmap.fromImage(qimage)))
        except Exception:
            pass
        if row is None:
            self.page_list.addItem(item)
        else:
            self.page_list.insertItem(row, item)

    def current_page(self) -> Optional[DocumentPage]:
        item = self.page_list.currentItem()
        return item.data(Qt.ItemDataRole.UserRole) if item else None

    def pages_in_order(self) -> list[DocumentPage]:
        return [self.page_list.item(i).data(Qt.ItemDataRole.UserRole) for i in range(self.page_list.count())]

    def on_page_selected(self, current, previous=None):
        page = current.data(Qt.ItemDataRole.UserRole) if current else None
        if not page:
            self.preview_title.setText("PREVIEW — select a page")
            return
        self._crop_active = False
        self._crop_source_image = None
        try:
            image = self.render_page(page, dpi=115, apply_crop=True)
            self.preview.set_image(image, crop_mode=False)
            self.preview_title.setText(page.display_label())
            crop_note = " · Perspective corrected" if page.crop_quad else ""
            self.statusBar().showMessage(f"{image.width} × {image.height} px{crop_note}")
        except Exception as exc:
            QMessageBox.critical(self, "Preview error", f"Could not render this page.\n\n{exc}")

    # ---------- Rendering, rotation and crop ----------
    def render_raw_page(self, page: DocumentPage, dpi=150) -> Image.Image:
        if page.kind == "pdf":
            with fitz.open(page.source_path) as document:
                if document.needs_pass and not document.authenticate(page.source_password or ""):
                    raise RuntimeError(f"Password required to read {page.source_path.name}.")
                pdf_page = document.load_page(page.page_index)
                scale = dpi / 72.0
                pix = pdf_page.get_pixmap(matrix=fitz.Matrix(scale, scale), alpha=False, colorspace=fitz.csRGB)
                image = Image.frombytes("RGB", (pix.width, pix.height), pix.samples)
        else:
            with Image.open(page.source_path) as source:
                source.seek(page.page_index)
                image = ImageOps.exif_transpose(source.copy()).convert("RGB")
        if page.rotation:
            image = image.rotate(-page.rotation, expand=True, resample=Image.Resampling.BICUBIC)
        return image.convert("RGB")

    def render_page(self, page: DocumentPage, dpi=150, apply_crop=True) -> Image.Image:
        image = self.render_raw_page(page, dpi=dpi)
        if apply_crop and page.crop_quad:
            image = perspective_warp(image, page.crop_quad)
        if apply_crop and (page.curve_x or page.curve_y):
            image = curve_correct(image, page.curve_x, page.curve_y)
        if apply_crop and page.crop_polygon:
            image = polygon_mask_crop(image, page.crop_polygon)
        if apply_crop and page.enhancements:
            image = enhance_document_image(image, page.enhancements)
        if apply_crop and page.redactions:
            image = apply_redactions(image, page.redactions)
        return image

    def rotate_selected(self, degrees):
        page = self.current_page()
        if not page:
            return
        has_page_geometry = bool(page.crop_quad or page.crop_polygon or page.redactions or page.curve_x or page.curve_y)
        if has_page_geometry:
            answer = QMessageBox.question(
                self, "Reset page geometry?",
                "Rotating this page will clear its crop, curvature correction and redaction coordinates. Continue?",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No
            )
            if answer != QMessageBox.StandardButton.Yes:
                return
        page.rotation = (page.rotation + degrees) % 360
        page.crop_quad = None
        page.crop_polygon = None
        page.redactions = []
        page.curve_x = page.curve_y = 0.0
        self.on_page_selected(self.page_list.currentItem())
        self.statusBar().showMessage("Page rotated. Existing crop reset because the page orientation changed.")
        self._refresh_current_thumbnail()

    def _refresh_current_thumbnail(self):
        item = self.page_list.currentItem()
        page = self.current_page()
        if not item or not page:
            return
        try:
            image = self.render_page(page, dpi=35, apply_crop=True)
            image.thumbnail((72, 90), Image.Resampling.LANCZOS)
            qimage = QImage(image.tobytes("raw", "RGB"), image.width, image.height,
                            image.width * 3, QImage.Format.Format_RGB888).copy()
            item.setIcon(QIcon(QPixmap.fromImage(qimage)))
        except Exception:
            pass

    def begin_crop(self):
        self._crop_mode_type = "quad"
        page = self.current_page()
        if not page:
            QMessageBox.information(self, "Select a page", "Select a page before starting a crop.")
            return
        try:
            image = self.render_raw_page(page, dpi=150)
            points = page.crop_quad or ((0.01, 0.01), (0.99, 0.01), (0.99, 0.99), (0.01, 0.99))
            self._crop_source_image = image
            self._crop_active = True
            self.preview.set_image(image, crop_mode=True, points=points)
            self.preview_title.setText(f"CROP MODE — {page.display_label()}")
            self.statusBar().showMessage("Drag each green corner to the actual document corner. Then choose Apply crop.")
        except Exception as exc:
            QMessageBox.critical(self, "Crop error", str(exc))

    def begin_polygon_crop(self):
        page = self.current_page()
        if not page:
            QMessageBox.information(self, "Select a page", "Select a page before starting a polygon crop.")
            return
        try:
            image = self.render_raw_page(page, dpi=150)
            self._crop_source_image = image
            self._crop_active = True
            self._crop_mode_type = "polygon"
            # Eight vertices around the page; drag them to form an irregular crop boundary.
            points = page.crop_polygon or (
                (0.25, 0.01), (0.75, 0.01), (0.99, 0.25), (0.99, 0.75),
                (0.75, 0.99), (0.25, 0.99), (0.01, 0.75), (0.01, 0.25)
            )
            self.preview.set_image(image, crop_mode=True, points=points)
            self.preview_title.setText(f"8-POINT POLYGON CROP — {page.display_label()}")
            self.statusBar().showMessage("Move the eight handles around the content boundary. This clips the page; it does not perform perspective flattening.")
        except Exception as exc:
            QMessageBox.critical(self, "Polygon crop error", str(exc))

    def _confirm_clear_redactions(self, page, reason: str) -> bool:
        if not page.redactions:
            return True
        answer = QMessageBox.question(
            self, "Redaction coordinates will change",
            f"{reason} changes page geometry. Existing redaction rectangles must be cleared and repositioned. Continue?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No
        )
        if answer == QMessageBox.StandardButton.Yes:
            page.redactions.clear()
            return True
        return False

    def enhance_selected_page(self):
        page = self.current_page()
        if not page:
            return
        dialog = EnhancementDialog(page.enhancements, self)
        if dialog.exec() == QDialog.DialogCode.Accepted:
            new_settings = dialog.values()
            if bool(new_settings.get("deskew")) != bool(page.enhancements.get("deskew")):
                if not self._confirm_clear_redactions(page, "Changing automatic deskew"):
                    return
            page.enhancements = new_settings
            self.on_page_selected(self.page_list.currentItem())
            self._refresh_current_thumbnail()
            self.statusBar().showMessage("Enhancement settings applied non-destructively to this page.")

    def correct_curvature(self):
        page = self.current_page()
        if not page:
            return
        dialog = CurveCorrectionDialog(page.curve_x, page.curve_y, self)
        if dialog.exec() == QDialog.DialogCode.Accepted:
            new_x, new_y = dialog.values()
            if (new_x, new_y) != (page.curve_x, page.curve_y):
                if not self._confirm_clear_redactions(page, "Changing curvature correction"):
                    return
            page.curve_x, page.curve_y = new_x, new_y
            self.on_page_selected(self.page_list.currentItem())
            self._refresh_current_thumbnail()
            self.statusBar().showMessage("Experimental curvature correction applied. Review before export.")

    def begin_redaction(self):
        page = self.current_page()
        if not page:
            return
        image = self.render_page(page, dpi=150, apply_crop=True)
        self._crop_active = False
        self._crop_source_image = None
        self.preview.set_image(image, crop_mode=False)
        self.preview.set_redaction_mode(True)
        self.preview_title.setText(f"REDACTION MODE — {page.display_label()}")
        self.crop_help.setText("Drag a rectangle over content that must be permanently removed. Redactions are burned into exported page pixels; review the final export.")
        self.statusBar().showMessage("Drag a rectangle over confidential content. Each completed rectangle is added as a redaction.")

    def _add_redaction(self, normalized_rect):
        page = self.current_page()
        if not page:
            return
        page.redactions.append(tuple(float(v) for v in normalized_rect))
        image = self.render_page(page, dpi=150, apply_crop=True)
        self.preview.set_image(image, crop_mode=False)
        self.preview.set_redaction_mode(True)
        self.preview_title.setText(f"REDACTION MODE — {page.display_label()} ({len(page.redactions)} region(s))")
        self._refresh_current_thumbnail()

    def clear_redactions(self):
        page = self.current_page()
        if not page:
            return
        page.redactions.clear()
        self.on_page_selected(self.page_list.currentItem())
        self._refresh_current_thumbnail()
        self.statusBar().showMessage("All redaction regions cleared for this page.")

    def auto_detect_crop(self):
        if self._crop_active and self._crop_mode_type != "quad":
            QMessageBox.information(self, "Perspective mode required", "Automatic four-corner detection is available in Perspective crop mode.")
            return
        page = self.current_page()
        if not page:
            return
        try:
            if not self._crop_active or self._crop_source_image is None:
                self.begin_crop()
            if self._crop_source_image is None:
                return
            detected = detect_document_quad(self._crop_source_image)
            if detected is None:
                QMessageBox.information(
                    self, "No clear document boundary found",
                    "Automatic detection could not confidently identify four corners.\n\n"
                    "You can still position the four crop handles manually."
                )
                return
            self.preview.set_crop_points(detected)
            self.statusBar().showMessage("Document boundary detected. Adjust the handles if needed, then Apply crop.")
        except Exception as exc:
            QMessageBox.warning(self, "Auto detection failed", str(exc))

    def apply_crop(self):
        page = self.current_page()
        if not page or not self._crop_active:
            QMessageBox.information(self, "Crop not active", "Choose Perspective crop or 8-point polygon first.")
            return
        normalized = self.preview.normalized_points()
        if not normalized:
            return
        pts = np.array(normalized, dtype=np.float32)
        if self._crop_mode_type == "polygon":
            if len(normalized) < 8:
                QMessageBox.warning(self, "Invalid polygon", "The polygon crop requires eight control points.")
                return
            if not cv2.isContourConvex(pts) or abs(cv2.contourArea(pts)) < 0.01:
                QMessageBox.warning(self, "Invalid polygon", "The crop points must form a non-crossing convex polygon.")
                return
        else:
            if len(normalized) != 4:
                QMessageBox.warning(self, "Invalid perspective crop", "Perspective correction requires exactly four corner points.")
                return
            if abs(cv2.contourArea(pts)) < 0.01 or not cv2.isContourConvex(pts):
                QMessageBox.warning(self, "Invalid crop", "The four points must form a non-crossing convex quadrilateral with a useful area.")
                return
        if not self._confirm_clear_redactions(page, "Applying a new crop"):
            return
        if self._crop_mode_type == "polygon":
            page.crop_polygon = normalized
            page.crop_quad = None
        else:
            page.crop_quad = normalized
            page.crop_polygon = None
        self._crop_active = False
        self._crop_source_image = None
        self.on_page_selected(self.page_list.currentItem())
        self._refresh_current_thumbnail()
        self.statusBar().showMessage("Polygon crop applied." if self._crop_mode_type == "polygon" else "Perspective correction applied to this page.")

    def reset_crop(self):
        page = self.current_page()
        if not page:
            return
        if not self._confirm_clear_redactions(page, "Resetting crop geometry"):
            return
        page.crop_quad = None
        page.crop_polygon = None
        self._crop_active = False
        self._crop_source_image = None
        self.on_page_selected(self.page_list.currentItem())
        self._refresh_current_thumbnail()
        self.statusBar().showMessage("Perspective crop reset.")

    # ---------- Page organisation ----------
    def delete_selected(self):
        rows = sorted({self.page_list.row(item) for item in self.page_list.selectedItems()}, reverse=True)
        if not rows and self.page_list.currentRow() >= 0:
            rows = [self.page_list.currentRow()]
        for row in rows:
            self.page_list.takeItem(row)
        if self.page_list.count():
            self.page_list.setCurrentRow(min(rows[-1] if rows else 0, self.page_list.count() - 1))
        else:
            self.preview.set_image(Image.new("RGB", (900, 1100), "#ffffff"))
            self.preview_title.setText("PREVIEW — add documents")
        self.statusBar().showMessage(f"{self.page_list.count()} page(s) remaining.")

    def duplicate_page(self):
        page = self.current_page()
        row = self.page_list.currentRow()
        if not page or row < 0:
            return
        clone = replace(page, page_id=str(uuid.uuid4()))
        clone.enhancements = dict(page.enhancements)
        clone.redactions = list(page.redactions)
        clone.label = page.display_label() + "  ·  Copy"
        self._add_page_item(clone, row + 1)
        self.page_list.setCurrentRow(row + 1)

    def search_workspace(self):
        query = self.search_input.text().strip()
        if not query:
            query, ok = QInputDialog.getText(self, "Find in workspace", "Search for text:")
            if not ok or not query.strip():
                return
            query = query.strip()
            self.search_input.setText(query)
        hits = []
        pages = self.pages_in_order()
        progress = QProgressDialog("Searching loaded pages…", "Cancel", 0, len(pages), self)
        progress.setWindowTitle("Search workspace")
        progress.setWindowModality(Qt.WindowModality.WindowModal)
        progress.show()
        ocr_available = bool(find_tesseract())
        try:
            for index, page in enumerate(pages):
                progress.setValue(index)
                QApplication.processEvents()
                if progress.wasCanceled():
                    break
                text = ""
                needs_ocr = bool(page.kind != "pdf" or page.redactions or page.crop_quad or page.crop_polygon or page.enhancements or page.curve_x or page.curve_y)
                if page.kind == "pdf" and not needs_ocr:
                    with fitz.open(page.source_path) as document:
                        if document.needs_pass and not document.authenticate(page.source_password or ""):
                            raise RuntimeError(f"Password required to search {page.source_path.name}.")
                        text = document.load_page(page.page_index).get_text("text") or ""
                if (not text.strip() or needs_ocr) and ocr_available:
                    import pytesseract
                    text = pytesseract.image_to_string(
                        self.render_page(page, dpi=200, apply_crop=True),
                        lang=self._export_settings.get("ocr_language", "eng")
                    )
                if query.casefold() in text.casefold():
                    hits.append((index, page.display_label()))
            progress.setValue(len(pages))
        except Exception as exc:
            progress.close()
            QMessageBox.warning(self, "Search failed", str(exc))
            return
        progress.close()
        if not hits:
            message = "No matches found."
            if not ocr_available:
                message += "\n\nScanned/image pages require Tesseract OCR; searchable native PDF text was still checked."
            QMessageBox.information(self, "Search results", message)
            return
        dialog = SearchResultsDialog(hits, self)
        if dialog.exec() == QDialog.DialogCode.Accepted:
            selected = dialog.selected_row()
            if selected is not None:
                self.page_list.setCurrentRow(selected)
        self.statusBar().showMessage(f"Found {len(hits)} matching page(s) for: {query}")

    # ---------- Export ----------
    def export_document(self):
        pages = self.pages_in_order()
        if not pages:
            QMessageBox.information(self, "Nothing to export", "Add at least one page first.")
            return
        fmt = self.export_format.currentText()
        allow_password = fmt in {"PDF document", "Searchable PDF (OCR)", "Split PDF (one page/file)"}
        options = ExportOptionsDialog(len(pages), self, allow_password=allow_password)
        if options.exec() != QDialog.DialogCode.Accepted:
            return
        selected_settings = options.values()
        # Do not leave credentials in a hidden, parent-owned dialog widget.
        options.password.clear()
        options.password_confirm.clear()
        options.deleteLater()
        if fmt in {"PDF document", "Searchable PDF (OCR)", "PDF/A-2b (OCR)"}:
            default_name = "document.pdf" if fmt != "PDF/A-2b (OCR)" else "document_pdfa.pdf"
            filename, _ = QFileDialog.getSaveFileName(self, "Save PDF", str(Path.home() / default_name), "PDF (*.pdf)")
            if not filename:
                selected_settings["password"] = ""
                return
            target = Path(filename)
            if target.suffix.lower() != ".pdf":
                target = target.with_suffix(".pdf")
        elif fmt == "Multipage TIFF":
            filename, _ = QFileDialog.getSaveFileName(self, "Save multipage TIFF", str(Path.home() / "document.tiff"), "TIFF (*.tif *.tiff)")
            if not filename:
                selected_settings["password"] = ""
                return
            target = Path(filename)
            if target.suffix.lower() not in {".tif", ".tiff"}:
                target = target.with_suffix(".tiff")
        elif fmt == "Split PDF (one page/file)":
            folder = QFileDialog.getExistingDirectory(self, "Choose folder for split PDFs", str(Path.home()))
            if not folder:
                selected_settings["password"] = ""
                return
            target = Path(folder)
        elif fmt in {"DOCX (text extraction)", "TXT (text extraction)"}:
            suffix = ".docx" if fmt.startswith("DOCX") else ".txt"
            filename, _ = QFileDialog.getSaveFileName(self, "Save extracted text", str(Path.home() / f"document{suffix}"), f"{suffix[1:].upper()} (*{suffix})")
            if not filename:
                selected_settings["password"] = ""
                return
            target = Path(filename)
            if target.suffix.lower() != suffix:
                target = target.with_suffix(suffix)
        else:
            folder = QFileDialog.getExistingDirectory(self, f"Choose folder for {fmt}", str(Path.home()))
            if not folder:
                selected_settings["password"] = ""
                return
            target = Path(folder)

        if fmt == "Split PDF (one page/file)" and target.exists():
            existing_split = list(target.glob("*.pdf"))
            if existing_split:
                answer = QMessageBox.question(self, "Overwrite split PDFs?",
                    f"The destination contains {len(existing_split)} PDF file(s). Existing files with matching names may be replaced. Continue?",
                    QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No)
                if answer != QMessageBox.StandardButton.Yes:
                    selected_settings["password"] = ""
                    return
        elif target.is_file() and target.exists():
            answer = QMessageBox.question(self, "Overwrite existing file?", f"{target.name} already exists. Replace it?",
                                          QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No)
            if answer != QMessageBox.StandardButton.Yes:
                return
        elif fmt in {"JPG images", "PNG images"}:
            target.mkdir(parents=True, exist_ok=True)

        if fmt == "PDF/A-2b (OCR)" and not find_ocrmypdf():
            QMessageBox.warning(self, "OCRmyPDF not installed", "Install OCRmyPDF and Tesseract to create PDF/A output. See the project README.")
            selected_settings["password"] = ""
            return
        if fmt == "Searchable PDF (OCR)" and not find_tesseract():
            QMessageBox.warning(self, "Tesseract not installed", "Install Tesseract OCR and add it to PATH to create searchable PDFs.")
            selected_settings["password"] = ""
            return

        self._export_settings = selected_settings
        progress = QProgressDialog("Exporting pages…", "Cancel", 0, len(pages), self)
        progress.setWindowTitle("Export document")
        progress.setWindowModality(Qt.WindowModality.WindowModal)
        progress.show()
        try:
            if fmt in {"PDF document", "Searchable PDF (OCR)", "PDF/A-2b (OCR)"}:
                if fmt == "PDF document":
                    self._export_pdf(pages, target, progress, self._export_settings)
                elif fmt == "Searchable PDF (OCR)":
                    self._export_pdf(pages, target, progress, self._export_settings, searchable=True)
                else:
                    with tempfile.TemporaryDirectory(prefix="uds_ocr_") as temp_name:
                        intermediate = Path(temp_name) / "pre_ocr.pdf"
                        self._export_pdf(pages, intermediate, progress, self._export_settings)
                        self._run_ocrmypdf(intermediate, target, pdfa=True)
            elif fmt == "Multipage TIFF":
                self._export_tiff(pages, target, progress)
            elif fmt == "Split PDF (one page/file)":
                self._export_split_pdfs(pages, target, progress)
            elif fmt in {"DOCX (text extraction)", "TXT (text extraction)"}:
                self._export_extracted_text(pages, target, docx=(fmt.startswith("DOCX")), progress=progress)
            else:
                self._export_images(pages, target, fmt, progress)
            progress.close()
            QMessageBox.information(self, "Export complete", f"Exported {len(pages)} page(s).\n\n{target}")
            self.statusBar().showMessage(f"Export complete: {target}")
        except Exception as exc:
            progress.close()
            QMessageBox.critical(self, "Export failed", f"The document could not be exported.\n\n{exc}")
            self.statusBar().showMessage("Export failed.")
        finally:
            # Do not keep an export password in application settings after the operation.
            self._export_settings["password"] = ""
            selected_settings["password"] = ""

    def _insert_ocr_text_layer(self, pdf_page, image: Image.Image, content_rect=None, language="eng"):
        """Place invisible Tesseract text spans over the supplied page rendering."""
        try:
            import pytesseract
            from pytesseract import Output
        except ImportError as exc:
            raise RuntimeError("Install pytesseract and Tesseract to create searchable PDFs.") from exc
        if not find_tesseract():
            raise RuntimeError("Tesseract OCR executable was not found. Install it and add it to PATH.")
        data = pytesseract.image_to_data(image.convert("RGB"), lang=language, output_type=Output.DICT, config="--psm 3")
        page_rect = content_rect or pdf_page.rect
        sx = page_rect.width / max(1, image.width)
        sy = page_rect.height / max(1, image.height)
        inserted = 0
        for i, raw_text in enumerate(data.get("text", [])):
            word = (raw_text or "").strip()
            try:
                confidence = float(data.get("conf", ["-1"])[i])
            except (ValueError, TypeError, IndexError):
                confidence = -1
            if not word or confidence < 25:
                continue
            x = page_rect.x0 + float(data["left"][i]) * sx
            y = page_rect.y0 + float(data["top"][i]) * sy
            width = max(1.0, float(data["width"][i]) * sx)
            height = max(1.0, float(data["height"][i]) * sy)
            # Invisible render mode keeps the page's appearance unchanged while retaining searchable text.
            font_size = max(4.0, min(28.0, height * 0.82))
            baseline = fitz.Point(x, min(page_rect.y1 - 1, y + height * 0.88))
            try:
                pdf_page.insert_text(baseline, word, fontsize=font_size, fontname="helv",
                                     render_mode=3, overlay=True)
                inserted += 1
            except Exception:
                continue
        return inserted

    def _run_ocrmypdf(self, source: Path, target: Path, pdfa=False):
        executable = find_ocrmypdf()
        if not executable:
            raise RuntimeError("OCRmyPDF executable was not found. Install it and restart the application.")
        if not find_tesseract():
            raise RuntimeError("Tesseract OCR executable was not found. Install Tesseract and add it to PATH.")
        target.parent.mkdir(parents=True, exist_ok=True)
        temp_target = target.with_name(target.stem + ".ocr_tmp" + target.suffix)
        try:
            if temp_target.exists():
                temp_target.unlink()
            command = [executable, "--skip-text", "--deskew", "--rotate-pages", "--optimize", "1"]
            language = self._export_settings.get("ocr_language", "eng")
            command += ["-l", language]
            command += ["--output-type", "pdfa-2" if pdfa else "pdf"]
            command += [str(source), str(temp_target)]
            result = subprocess.run(command, capture_output=True, text=True, timeout=1800)
            if result.returncode != 0 or not temp_target.exists():
                detail = (result.stderr or result.stdout or "OCRmyPDF returned no details").strip()
                raise RuntimeError(f"OCR/PDF-A conversion failed.\n{detail[-5000:]}")
            os.replace(temp_target, target)
        finally:
            if temp_target.exists():
                temp_target.unlink(missing_ok=True)

    def _extract_page_text(self, page: DocumentPage) -> str:
        text = ""
        # Never extract original PDF text when redactions exist: OCR only the flattened,
        # visibly redacted rendering to avoid leaking removed content into DOCX/TXT.
        if page.kind == "pdf" and not page.redactions and not (page.crop_quad or page.crop_polygon or page.enhancements or page.curve_x or page.curve_y):
            with fitz.open(page.source_path) as document:
                if document.needs_pass and not document.authenticate(page.source_password or ""):
                    raise RuntimeError(f"Password required to extract text from {page.source_path.name}.")
                text = document.load_page(page.page_index).get_text("text") or ""
        if not text.strip():
            try:
                import pytesseract
                if not find_tesseract():
                    raise RuntimeError("Tesseract executable not found")
                text = pytesseract.image_to_string(self.render_page(page, dpi=250, apply_crop=True), lang=self._export_settings.get("ocr_language", "eng"))
            except ImportError as exc:
                raise RuntimeError("Install pytesseract and Tesseract OCR to extract text from scanned pages.") from exc
        return text.strip()

    def _export_extracted_text(self, pages, target: Path, docx: bool, progress):
        page_texts = []
        for index, page in enumerate(pages):
            progress.setValue(index)
            QApplication.processEvents()
            if progress.wasCanceled():
                raise RuntimeError("Export cancelled by user.")
            page_texts.append((page.display_label(), self._extract_page_text(page)))
        if docx:
            try:
                from docx import Document as WordDocument
            except ImportError as exc:
                raise RuntimeError("Install python-docx to export DOCX text files.") from exc
            document = WordDocument()
            document.core_properties.title = self._export_settings.get("title", "Document")
            document.core_properties.author = self._export_settings.get("author", "")
            for index, (label, text) in enumerate(page_texts):
                if index:
                    document.add_page_break()
                document.add_heading(label, level=2)
                for paragraph in text.splitlines():
                    document.add_paragraph(paragraph)
            document.save(str(target))
        else:
            with target.open("w", encoding="utf-8") as handle:
                for index, (label, text) in enumerate(page_texts):
                    handle.write(f"===== {label} =====\n{text}\n\n")
        progress.setValue(len(pages))

    def _export_pdf(self, pages, target: Path, progress, settings=None, searchable=False):
        settings = settings or {}
        output = fitz.open()
        try:
            toc_entries = []
            for index, page in enumerate(pages):
                progress.setValue(index)
                QApplication.processEvents()
                if progress.wasCanceled():
                    raise RuntimeError("Export cancelled by user.")

                # Native PDF preservation is possible only when no pixel-level edits are needed.
                pixel_edits = bool(page.crop_quad or page.crop_polygon or page.enhancements or
                                   page.curve_x or page.curve_y or page.redactions)
                image_rect = None
                if page.kind == "pdf" and not pixel_edits:
                    with fitz.open(page.source_path) as source_doc:
                        if source_doc.needs_pass and not source_doc.authenticate(page.source_password or ""):
                            raise RuntimeError(f"Password required to export {page.source_path.name}.")
                        before = output.page_count
                        output.insert_pdf(source_doc, from_page=page.page_index, to_page=page.page_index)
                        dest_page = output.load_page(before)
                        if page.rotation:
                            dest_page.set_rotation((dest_page.rotation + page.rotation) % 360)
                else:
                    image = self.render_page(page, dpi=settings.get("dpi", 300), apply_crop=True)
                    image_rect = self._insert_image_page(output, image, compress=bool(settings.get("compress", True)), quality=settings.get("quality", "Balanced"))
                    dest_page = output.load_page(output.page_count - 1)

                if searchable:
                    has_text = bool(dest_page.get_text("text").strip())
                    # If the page contains native text, retain it rather than duplicating OCR.
                    if not has_text:
                        if pixel_edits or page.kind != "pdf":
                            ocr_image = self.render_page(page, dpi=settings.get("dpi", 300), apply_crop=True)
                        else:
                            ocr_image = self.render_raw_page(page, dpi=settings.get("dpi", 300))
                        self._insert_ocr_text_layer(
                            dest_page, ocr_image, content_rect=image_rect,
                            language=settings.get("ocr_language", "eng")
                        )

                if settings.get("page_numbers"):
                    rect = dest_page.rect
                    dest_page.insert_text(
                        fitz.Point(rect.width / 2 - 12, rect.height - 18),
                        str(index + 1), fontsize=9, color=(0.35, 0.35, 0.35), overlay=True
                    )
                if settings.get("bookmarks", True):
                    title = page.display_label().replace("\n", " ")[:120]
                    toc_entries.append([1, title, index + 1])

            metadata = {
                "title": settings.get("title") or "Universal Document Studio export",
                "author": settings.get("author") or "",
                "subject": settings.get("subject") or "",
                "keywords": settings.get("keywords") or "",
                "creator": f"{APP_NAME} {APP_VERSION}",
                "producer": f"{APP_NAME} {APP_VERSION} / PyMuPDF",
            }
            output.set_metadata(metadata)
            if toc_entries:
                output.set_toc(toc_entries)
            progress.setValue(len(pages))
            save_args = {"garbage": 4, "deflate": 1, "clean": 1}
            if settings.get("compress", True):
                save_args.update({"deflate_images": 1, "deflate_fonts": 1, "compression_effort": 100})
            if settings.get("password_protect") and settings.get("password"):
                save_args.update({
                    "encryption": fitz.PDF_ENCRYPT_AES_256,
                    "owner_pw": secrets.token_urlsafe(24),
                    "user_pw": settings["password"],
                    "permissions": fitz.PDF_PERM_PRINT | fitz.PDF_PERM_COPY,
                })
            target.parent.mkdir(parents=True, exist_ok=True)
            temp_target = target.with_name(f".{target.stem}.{os.getpid()}.partial.pdf")
            if temp_target.exists():
                temp_target.unlink()
            output.save(str(temp_target), **save_args)
            output.close()
            os.replace(temp_target, target)
        finally:
            if not output.is_closed:
                output.close()
            partial = target.with_name(f".{target.stem}.{os.getpid()}.partial.pdf")
            if partial.exists():
                partial.unlink(missing_ok=True)

    @staticmethod
    def _insert_image_page(output: fitz.Document, image: Image.Image, compress=True, quality="Balanced"):
        image = image.convert("RGB")
        img_w, img_h = image.size
        # Fit to A4 or A4 landscape without stretching the image.
        if img_w >= img_h:
            page_w, page_h = 842.0, 595.0
        else:
            page_w, page_h = 595.0, 842.0
        margin = 18.0
        scale = min((page_w - 2 * margin) / img_w, (page_h - 2 * margin) / img_h)
        draw_w, draw_h = img_w * scale, img_h * scale
        x0, y0 = (page_w - draw_w) / 2, (page_h - draw_h) / 2
        pdf_page = output.new_page(width=page_w, height=page_h)
        rect = fitz.Rect(x0, y0, x0 + draw_w, y0 + draw_h)
        import io
        buffer = io.BytesIO()
        if compress:
            jpeg_quality = {"High quality": 95, "Balanced": 88, "Small file": 72}.get(quality, 88)
            image.save(buffer, format="JPEG", quality=jpeg_quality, optimize=True)
        else:
            image.save(buffer, format="PNG", optimize=True)
        pdf_page.insert_image(rect, stream=buffer.getvalue())
        return rect

    def _export_split_pdfs(self, pages, folder: Path, progress):
        folder.mkdir(parents=True, exist_ok=True)
        for index, page in enumerate(pages, 1):
            if progress.wasCanceled():
                raise RuntimeError("Split export cancelled by user.")
            progress.setValue(index - 1)
            QApplication.processEvents()
            safe_stem = "".join(c if c.isalnum() or c in "-_" else "_" for c in Path(page.display_label()).stem).strip("_")
            target = folder / f"{index:04d}_{safe_stem or 'page'}.pdf"
            self._export_pdf([page], target, progress, self._export_settings)
        progress.setValue(len(pages))

    def _export_images(self, pages, folder: Path, fmt: str, progress):
        folder.mkdir(parents=True, exist_ok=True)
        extension = "jpg" if fmt == "JPG images" else "png"
        for index, page in enumerate(pages, 1):
            progress.setValue(index - 1)
            QApplication.processEvents()
            if progress.wasCanceled():
                raise RuntimeError("Export cancelled by user.")
            image = self.render_page(page, dpi=self._export_settings.get("dpi", 300), apply_crop=True)
            if extension == "jpg":
                image.save(folder / f"page_{index:04d}.jpg", quality={"High quality": 96, "Balanced": 90, "Small file": 75}.get(self._export_settings.get("quality"), 90), optimize=True, dpi=(self._export_settings.get("dpi", 300), self._export_settings.get("dpi", 300)))
            else:
                image.save(folder / f"page_{index:04d}.png", optimize=True, dpi=(self._export_settings.get("dpi", 300), self._export_settings.get("dpi", 300)))
        progress.setValue(len(pages))

    def _export_tiff(self, pages, target: Path, progress):
        frames = []
        for index, page in enumerate(pages):
            progress.setValue(index)
            QApplication.processEvents()
            if progress.wasCanceled():
                raise RuntimeError("Export cancelled by user.")
            frames.append(self.render_page(page, dpi=self._export_settings.get("dpi", 300), apply_crop=True).convert("RGB"))
        if not frames:
            raise RuntimeError("No pages to export.")
        frames[0].save(target, format="TIFF", save_all=True, append_images=frames[1:], compression="tiff_lzw", dpi=(self._export_settings.get("dpi", 300), self._export_settings.get("dpi", 300)))
        progress.setValue(len(pages))


def main():
    app = QApplication(sys.argv)
    app.setApplicationName(APP_NAME)
    app.setOrganizationName("Universal Document Studio")
    window = DocumentStudio()
    window.show()
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
