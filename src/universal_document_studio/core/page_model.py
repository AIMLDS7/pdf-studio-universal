"""Page data model.

A DocumentPage describes one page/frame in the workspace. It stores only
non-destructive transformation state; the original source file is never modified.

Security note: source_password is intentionally excluded from repr/compare and
must never be serialized to project files or logs.
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass, field
from pathlib import Path
from typing import Optional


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

    def has_pixel_edits(self) -> bool:
        """True when the page cannot be preserved as native PDF vectors/text."""
        return bool(
            self.crop_quad
            or self.crop_polygon
            or self.enhancements
            or self.curve_x
            or self.curve_y
            or self.redactions
        )
