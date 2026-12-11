"""Page rendering.

Renders a DocumentPage to a PIL RGB image, applying non-destructive transforms.
This module is pure (no Qt) and safe to use from workers.

PDF rendering uses pypdfium2 (Apache-2.0/BSD-3-Clause) by default.
"""

from __future__ import annotations

from pathlib import Path

from PIL import Image, ImageOps

from ..config import MAX_IMAGE_DIMENSION
from .image_engine import (
    apply_redactions,
    curve_correct,
    enhance_document_image,
    perspective_warp,
    polygon_mask_crop,
)
from .page_model import DocumentPage


def _open_pdfium(path: Path, password: str | None = None):
    import pypdfium2 as pdfium

    try:
        return pdfium.PdfDocument(str(path), password=password or None)
    except Exception as exc:
        msg = str(exc).lower()
        if "password" in msg:
            if password:
                raise RuntimeError(f"Incorrect password for {Path(path).name}.") from exc
            raise RuntimeError(f"Password required to read {Path(path).name}.") from exc
        raise


def render_raw_page(page: DocumentPage, dpi: int = 150) -> Image.Image:
    """Render the source page at the given DPI without crop/enhancement/redaction."""
    if page.kind == "pdf":
        pdf = _open_pdfium(page.source_path, password=getattr(page, 'source_password', None))
        try:
            page_count = len(pdf)
            if page.page_index < 0 or page.page_index >= page_count:
                raise IndexError(
                    f"Page index {page.page_index} is out of range for {page.source_path.name} "
                    f"({page_count} page(s))."
                )
            pdf_page = pdf[page.page_index]
            scale = dpi / 72.0
            # Guard against extreme DPI / huge pages.
            w_pt, h_pt = pdf_page.get_size()
            max_dim = max(w_pt * scale, h_pt * scale)
            if max_dim > MAX_IMAGE_DIMENSION:
                scale = MAX_IMAGE_DIMENSION / max(w_pt, h_pt)
            bitmap = pdf_page.render(scale=scale)
            image = bitmap.to_pil().convert("RGB")
        finally:
            pdf.close()
    else:
        with Image.open(page.source_path) as source:
            frame_count = getattr(source, "n_frames", 1)
            if page.page_index < 0 or page.page_index >= frame_count:
                raise IndexError(
                    f"Frame index {page.page_index} is out of range for {page.source_path.name} "
                    f"({frame_count} frame(s))."
                )
            source.seek(page.page_index)
            image = ImageOps.exif_transpose(source.copy()).convert("RGB")

    if page.rotation:
        image = image.rotate(-page.rotation, expand=True, resample=Image.Resampling.BICUBIC)
    return image.convert("RGB")


def get_pdf_page_count(path: Path, password: str | None = None) -> int:
    pdf = _open_pdfium(Path(path), password=password)
    try:
        return len(pdf)
    finally:
        pdf.close()


def get_pdf_page_text(path: Path, page_index: int, password: str | None = None) -> str:
    """Extract text from a PDF page using pypdfium2."""
    pdf = _open_pdfium(Path(path), password=password)
    try:
        if page_index < 0 or page_index >= len(pdf):
            raise IndexError(f"Page index {page_index} out of range for {path.name}")
        page = pdf[page_index]
        textpage = page.get_textpage()
        try:
            # get_text_bounded or get_text_range; get_text_range() gives full text
            text = textpage.get_text_range() or ""
        finally:
            textpage.close()
        return text
    finally:
        pdf.close()


def render_page(page: DocumentPage, dpi: int = 150, apply_crop: bool = True) -> Image.Image:
    """Render the page with non-destructive transforms applied."""
    image = render_raw_page(page, dpi=dpi)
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
