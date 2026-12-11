"""Document preview widget with crop handles and redaction selection."""

from __future__ import annotations

from typing import Optional

import numpy as np
from PIL import Image
from PySide6.QtCore import QPointF, QRectF, Qt, Signal
from PySide6.QtGui import QColor, QImage, QPainter, QPen, QPixmap, QPolygonF
from PySide6.QtWidgets import QFrame, QGraphicsScene, QGraphicsView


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

    def set_image(self, image: Image.Image, crop_mode: bool = False, points=None):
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
        return tuple(
            (x / max(1, self._image_size[0] - 1), y / max(1, self._image_size[1] - 1))
            for x, y in self._points
        )

    def set_redaction_mode(self, enabled: bool = True):
        self._crop_mode = False
        self._redaction_mode = enabled
        self._points = None
        self._redraw_overlay()

    def has_image(self) -> bool:
        return self._image_item is not None

    def _redraw_overlay(self):
        if self._polygon_item is not None:
            self.scene().removeItem(self._polygon_item)
            self._polygon_item = None
        for item in self._handle_items:
            self.scene().removeItem(item)
        self._handle_items = []
        if not self._crop_mode or not self._points:
            return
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
                try:
                    self.scene().removeItem(self._redact_item)
                except Exception:
                    pass
            self._redact_item = self.scene().addRect(
                0, 0, 1, 1,
                QPen(QColor("#ff3030"), 3),
                QColor(255, 0, 0, 70),
            )
            self._redact_item.setZValue(20)
            event.accept()
            return
        if self._crop_mode and self._points and event.button() == Qt.MouseButton.LeftButton:
            scene_pos = self.mapToScene(event.position().toPoint())
            threshold = max(18, max(self._image_size) * 0.025)
            distances = [
                ((scene_pos.x() - x) ** 2 + (scene_pos.y() - y) ** 2) ** 0.5
                for x, y in self._points
            ]
            nearest = int(np.argmin(distances))
            if distances[nearest] <= threshold:
                self._drag_index = nearest
                event.accept()
                return
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event):
        if self._redaction_mode and self._redact_start is not None:
            current = self.mapToScene(event.position().toPoint())
            rect = QRectF(self._redact_start, current).normalized()
            if self._redact_item is not None:
                self._redact_item.setRect(rect)
            event.accept()
            return
        if self._drag_index is not None and self._points is not None:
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
                rect = (
                    x0 / max(1, width - 1),
                    y0 / max(1, height - 1),
                    x1 / max(1, width - 1),
                    y1 / max(1, height - 1),
                )
                self.redactionSelected.emit(rect)
            self._redact_start = None
            event.accept()
            return
        if self._drag_index is not None:
            self._drag_index = None
            event.accept()
            return
        super().mouseReleaseEvent(event)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if self._image_item is not None and not self._crop_mode:
            # Keep the preview fitted when not actively editing geometry.
            self.fitInView(self.sceneRect(), Qt.AspectRatioMode.KeepAspectRatio)
