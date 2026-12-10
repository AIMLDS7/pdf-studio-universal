"""Redaction helpers.

Redaction is implemented as irreversible pixel burn-in on a rendered page image.
The export path must rasterize redacted pages so original PDF text/vector objects
are not copied into the output. This module provides the pixel operation and
small validation helpers.
"""

from __future__ import annotations

from .image_engine import apply_redactions

__all__ = ["apply_redactions", "validate_redaction_rect", "normalize_redaction_rect"]


def validate_redaction_rect(rect) -> bool:
    """Return True if rect is a valid normalized (x0,y0,x1,y1) with positive area."""
    if not rect or len(rect) != 4:
        return False
    try:
        x0, y0, x1, y1 = (float(v) for v in rect)
    except (TypeError, ValueError):
        return False
    if not all(0.0 <= v <= 1.0 for v in (x0, y0, x1, y1)):
        return False
    return abs(x1 - x0) > 0.001 and abs(y1 - y0) > 0.001


def normalize_redaction_rect(rect) -> tuple[float, float, float, float] | None:
    """Clamp/order a rect into normalized (left, top, right, bottom) or None."""
    if not rect or len(rect) != 4:
        return None
    try:
        x0, y0, x1, y1 = (float(v) for v in rect)
    except (TypeError, ValueError):
        return None
    left = max(0.0, min(1.0, min(x0, x1)))
    right = max(0.0, min(1.0, max(x0, x1)))
    top = max(0.0, min(1.0, min(y0, y1)))
    bottom = max(0.0, min(1.0, max(y0, y1)))
    if right - left <= 0.001 or bottom - top <= 0.001:
        return None
    return (left, top, right, bottom)
