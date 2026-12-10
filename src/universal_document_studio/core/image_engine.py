"""Image processing: perspective correction, polygon clip, enhancement, redaction.

All functions are pure (no UI, no global state) and operate on in-memory images.
They are safe to call from background workers.
"""

from __future__ import annotations

from typing import Optional

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageOps

from ..config import MAX_IMAGE_DIMENSION


def _validate_image_size(image: Image.Image) -> None:
    w, h = image.size
    if w <= 0 or h <= 0:
        raise ValueError("Image has invalid dimensions.")
    if max(w, h) > MAX_IMAGE_DIMENSION:
        raise ValueError(
            f"Image is too large ({w}x{h}). Maximum supported dimension is {MAX_IMAGE_DIMENSION}px."
        )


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
    _validate_image_size(image)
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
    _validate_image_size(image)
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
    # Guard against absurd output sizes from malformed quads.
    max_out = MAX_IMAGE_DIMENSION
    if max(out_w, out_h) > max_out:
        scale = max_out / max(out_w, out_h)
        out_w = max(2, int(out_w * scale))
        out_h = max(2, int(out_h * scale))
    dst = np.array([[0, 0], [out_w - 1, 0], [out_w - 1, out_h - 1], [0, out_h - 1]], dtype=np.float32)
    transform = cv2.getPerspectiveTransform(src, dst)
    corrected = cv2.warpPerspective(
        rgb, transform, (out_w, out_h), flags=cv2.INTER_CUBIC,
        borderMode=cv2.BORDER_REPLICATE
    )
    return Image.fromarray(corrected, "RGB")


def polygon_mask_crop(image: Image.Image, normalized_points: tuple) -> Image.Image:
    """Clip to a user-defined polygon and return its tight rectangular canvas."""
    _validate_image_size(image)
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
    _validate_image_size(image)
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
    _validate_image_size(image)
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
    _validate_image_size(image)
    result = image.convert("RGB").copy()
    draw = ImageDraw.Draw(result)
    width, height = result.size
    for rect in rectangles:
        if not rect or len(rect) != 4:
            continue
        x0, y0, x1, y1 = rect
        left = int(np.clip(min(x0, x1), 0, 1) * (width - 1))
        top = int(np.clip(min(y0, y1), 0, 1) * (height - 1))
        right = int(np.clip(max(x0, x1), 0, 1) * (width - 1))
        bottom = int(np.clip(max(y0, y1), 0, 1) * (height - 1))
        if right > left and bottom > top:
            draw.rectangle((left, top, right, bottom), fill=(0, 0, 0))
    return result


def normalize_image(image: Image.Image) -> Image.Image:
    """Apply EXIF orientation and convert to RGB."""
    return ImageOps.exif_transpose(image.copy()).convert("RGB")
