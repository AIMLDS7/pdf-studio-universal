"""Thumbnail rendering helpers for the page list."""

from __future__ import annotations

from PIL import Image
from PySide6.QtGui import QIcon, QImage, QPixmap


def pil_to_qicon(image: Image.Image, max_size: tuple[int, int] = (72, 90)) -> QIcon:
    thumb = image.copy()
    thumb.thumbnail(max_size, Image.Resampling.LANCZOS)
    if thumb.mode != "RGB":
        thumb = thumb.convert("RGB")
    qimage = QImage(
        thumb.tobytes("raw", "RGB"),
        thumb.width,
        thumb.height,
        thumb.width * 3,
        QImage.Format.Format_RGB888,
    ).copy()
    return QIcon(QPixmap.fromImage(qimage))


def pil_to_qpixmap(image: Image.Image) -> QPixmap:
    rgb = image.convert("RGB")
    qimage = QImage(
        rgb.tobytes("raw", "RGB"),
        rgb.width,
        rgb.height,
        rgb.width * 3,
        QImage.Format.Format_RGB888,
    ).copy()
    return QPixmap.fromImage(qimage)
