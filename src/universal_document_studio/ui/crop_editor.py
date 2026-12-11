"""Crop geometry validation helpers (UI-independent)."""

from __future__ import annotations

import numpy as np


def validate_quad_points(normalized_points) -> tuple[bool, str]:
    """Validate a 4-point perspective quad (normalized coordinates)."""
    if not normalized_points or len(normalized_points) != 4:
        return False, "Perspective correction requires exactly four corner points."
    pts = np.array(normalized_points, dtype=np.float32)
    if not np.isfinite(pts).all():
        return False, "Crop points contain invalid values."
    if (pts < 0).any() or (pts > 1).any():
        return False, "Crop points must be within the image bounds."
    area = abs(float(cv2_contour_area(pts)))
    if area < 0.01:
        return False, "The four points must form a quadrilateral with a useful area."
    if not cv2_is_contour_convex(pts):
        return False, "The four points must form a non-crossing convex quadrilateral."
    return True, ""


def validate_polygon_points(normalized_points, min_points: int = 4) -> tuple[bool, str]:
    """Validate a polygon crop (normalized coordinates)."""
    if not normalized_points or len(normalized_points) < min_points:
        return False, f"The polygon crop requires at least {min_points} control points."
    pts = np.array(normalized_points, dtype=np.float32)
    if not np.isfinite(pts).all():
        return False, "Crop points contain invalid values."
    if (pts < 0).any() or (pts > 1).any():
        return False, "Crop points must be within the image bounds."
    area = abs(float(cv2_contour_area(pts)))
    if area < 0.01:
        return False, "The crop points must form a polygon with a useful area."
    if not cv2_is_contour_convex(pts):
        return False, "The crop points must form a non-crossing convex polygon."
    return True, ""


def cv2_contour_area(pts: np.ndarray) -> float:
    import cv2
    return float(cv2.contourArea(pts.astype(np.float32)))


def cv2_is_contour_convex(pts: np.ndarray) -> bool:
    import cv2
    return bool(cv2.isContourConvex(pts.astype(np.float32)))
