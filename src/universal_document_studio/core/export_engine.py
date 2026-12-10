"""Export engines for images, TIFF, and extracted text (DOCX/TXT).

PDF export lives in pdf_engine.py. This module keeps non-PDF export logic
separate and UI-agnostic.
"""

from __future__ import annotations

import os
from pathlib import Path
from typing import Callable, Optional

from PIL import Image

from ..config import JPEG_QUALITY
from ..services.logging_service import get_logger
from .ocr_engine import ocr_image_to_text
from .page_model import DocumentPage
from .rendering import render_page

log = get_logger(__name__)

ProgressCallback = Optional[Callable[[int, int], None]]
CancelCallback = Optional[Callable[[], bool]]


def _report_progress(progress: ProgressCallback, current: int, total: int) -> None:
    if progress:
        progress(current, total)


def _check_cancelled(is_cancelled: CancelCallback) -> None:
    if is_cancelled and is_cancelled():
        raise RuntimeError("Export cancelled by user.")


def _temporary_export_path(target: Path) -> Path:
    """Return a same-directory temporary path that preserves the output suffix.

    Keeping the suffix lets Pillow and python-docx select the intended format,
    while keeping the temporary file on the target filesystem makes
    :func:`os.replace` an atomic replacement on supported local filesystems.
    """
    return target.with_name(f".{target.stem}.{os.getpid()}.partial{target.suffix}")


def _replace_atomically(temp_target: Path, target: Path) -> None:
    """Atomically publish a completed export and remove a failed temporary file."""
    try:
        os.replace(temp_target, target)
    finally:
        try:
            if temp_target.exists():
                temp_target.unlink()
        except OSError:
            pass


def export_images(
    pages: list[DocumentPage],
    folder: Path,
    *,
    fmt: str = "PNG images",
    settings: Optional[dict] = None,
    progress: ProgressCallback = None,
    is_cancelled: CancelCallback = None,
    render_page_fn: Callable = render_page,
) -> list[Path]:
    """Export each page as an image file. Returns list of written paths."""
    settings = dict(settings or {})
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    extension = "jpg" if fmt == "JPG images" else "png"
    dpi = int(settings.get("dpi", 300))
    quality_name = settings.get("quality", "Balanced")
    outputs: list[Path] = []
    total = len(pages)
    for index, page in enumerate(pages, 1):
        _check_cancelled(is_cancelled)
        _report_progress(progress, index - 1, total)
        image = render_page_fn(page, dpi=dpi, apply_crop=True)
        target = folder / f"page_{index:04d}.{extension}"
        temp_target = _temporary_export_path(target)
        try:
            if extension == "jpg":
                image.save(
                    temp_target,
                    quality=JPEG_QUALITY.get(quality_name, 90),
                    optimize=True,
                    dpi=(dpi, dpi),
                )
            else:
                image.save(temp_target, optimize=True, dpi=(dpi, dpi))
            _replace_atomically(temp_target, target)
        except Exception:
            try:
                if temp_target.exists():
                    temp_target.unlink()
            except OSError:
                pass
            raise
        outputs.append(target)
    _report_progress(progress, total, total)
    log.info("Image export: %d %s file(s) to %s", len(outputs), extension.upper(), folder)
    return outputs


def export_tiff(
    pages: list[DocumentPage],
    target: Path,
    *,
    settings: Optional[dict] = None,
    progress: ProgressCallback = None,
    is_cancelled: CancelCallback = None,
    render_page_fn: Callable = render_page,
) -> Path:
    """Export pages as a multipage TIFF."""
    settings = dict(settings or {})
    target = Path(target)
    dpi = int(settings.get("dpi", 300))
    frames: list[Image.Image] = []
    total = len(pages)
    for index, page in enumerate(pages):
        _check_cancelled(is_cancelled)
        _report_progress(progress, index, total)
        frames.append(render_page_fn(page, dpi=dpi, apply_crop=True).convert("RGB"))
    if not frames:
        raise RuntimeError("No pages to export.")
    target.parent.mkdir(parents=True, exist_ok=True)
    temp_target = _temporary_export_path(target)
    try:
        frames[0].save(
            temp_target,
            format="TIFF",
            save_all=True,
            append_images=frames[1:],
            compression="tiff_lzw",
            dpi=(dpi, dpi),
        )
        _replace_atomically(temp_target, target)
    except Exception:
        try:
            if temp_target.exists():
                temp_target.unlink()
        except OSError:
            pass
        raise
    _report_progress(progress, total, total)
    log.info("TIFF export: %s (%d pages)", target.name, len(frames))
    return target


def extract_page_text(page: DocumentPage, *, settings: Optional[dict] = None,
                      render_page_fn: Callable = render_page) -> str:
    """Extract text from a page.

    Security: if the page has redactions or pixel edits, we OCR the rendered
    (flattened) image rather than reading original PDF text objects.
    """
    from .rendering import get_pdf_page_text

    settings = dict(settings or {})
    text = ""
    # Never extract original PDF text when redactions exist: OCR only the flattened,
    # visibly redacted rendering to avoid leaking removed content into DOCX/TXT.
    if page.kind == "pdf" and not page.redactions and not (
        page.crop_quad or page.crop_polygon or page.enhancements or page.curve_x or page.curve_y
    ):
        try:
            text = get_pdf_page_text(page.source_path, page.page_index, password=getattr(page, 'source_password', None)) or ""
        except Exception as exc:
            raise RuntimeError(f"Could not extract text from {page.source_path.name}: {exc}") from exc
    if not text.strip():
        ocr_image = render_page_fn(page, dpi=250, apply_crop=True)
        text = ocr_image_to_text(ocr_image, language=settings.get("ocr_language", "eng"))
    return text.strip()


def export_extracted_text(
    pages: list[DocumentPage],
    target: Path,
    *,
    docx: bool,
    settings: Optional[dict] = None,
    progress: ProgressCallback = None,
    is_cancelled: CancelCallback = None,
    render_page_fn: Callable = render_page,
) -> Path:
    """Export extracted text as DOCX or TXT.

    DOCX export is text extraction only (not layout-faithful reconstruction).
    """
    settings = dict(settings or {})
    target = Path(target)
    page_texts: list[tuple[str, str]] = []
    total = len(pages)
    for index, page in enumerate(pages):
        _check_cancelled(is_cancelled)
        _report_progress(progress, index, total)
        page_texts.append((page.display_label(), extract_page_text(page, settings=settings, render_page_fn=render_page_fn)))

    target.parent.mkdir(parents=True, exist_ok=True)
    temp_target = _temporary_export_path(target)
    if docx:
        try:
            from docx import Document as WordDocument
        except ImportError as exc:
            raise RuntimeError("python-docx is not installed. Install it to export DOCX text files.") from exc
        document = WordDocument()
        document.core_properties.title = settings.get("title", "Document")
        document.core_properties.author = settings.get("author", "")
        for index, (label, text) in enumerate(page_texts):
            if index:
                document.add_page_break()
            document.add_heading(label, level=2)
            for paragraph in text.splitlines():
                document.add_paragraph(paragraph)
        try:
            document.save(str(temp_target))
            _replace_atomically(temp_target, target)
        except Exception:
            try:
                if temp_target.exists():
                    temp_target.unlink()
            except OSError:
                pass
            raise
    else:
        try:
            with temp_target.open("w", encoding="utf-8") as handle:
                for index, (label, text) in enumerate(page_texts):
                    handle.write(f"===== {label} =====\n{text}\n\n")
            _replace_atomically(temp_target, target)
        except Exception:
            try:
                if temp_target.exists():
                    temp_target.unlink()
            except OSError:
                pass
            raise

    _report_progress(progress, total, total)
    log.info("Text export (%s): %s (%d pages)", "DOCX" if docx else "TXT", target.name, len(pages))
    return target
