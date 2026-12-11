"""PDF export engine (permissive backend).

Uses pypdf + reportlab + pypdfium2 (all permissive licenses) instead of PyMuPDF.
This resolves the AGPL licensing blocker for commercial distribution.

Handles standard PDF, searchable PDF (OCR text layer), split PDF, and image-page
insertion. PDF/A conversion is delegated to ocr_engine.run_ocrmypdf.
"""

from __future__ import annotations

import io
import os
import secrets
from pathlib import Path
from typing import Callable, Optional

from PIL import Image
from pypdf import PdfReader, PdfWriter

from ..config import APP_NAME, APP_VERSION, PDF_JPEG_QUALITY
from ..services.logging_service import get_logger
from .ocr_engine import ocr_image_to_word_items
from .page_model import DocumentPage
from .rendering import render_page, render_raw_page, get_pdf_page_text

log = get_logger(__name__)

ProgressCallback = Optional[Callable[[int, int], None]]  # (current, total)
CancelCallback = Optional[Callable[[], bool]]


def _report_progress(progress: ProgressCallback, current: int, total: int) -> None:
    if progress:
        progress(current, total)


def _check_cancelled(is_cancelled: CancelCallback) -> None:
    if is_cancelled and is_cancelled():
        raise RuntimeError("Export cancelled by user.")


def _safe_unlink(path: Path) -> None:
    try:
        if path.exists():
            path.unlink()
    except OSError:
        pass


def _reader_for_page(page: DocumentPage) -> PdfReader:
    """Open a PDF reader, decrypting if needed."""
    reader = PdfReader(str(page.source_path))
    if reader.is_encrypted:
        password = getattr(page, 'source_password', None) or ""
        ok = reader.decrypt(password)
        if not ok:
            raise RuntimeError(f"Password required to export {page.source_path.name}.")
    return reader


def _make_image_page_pdf(image: Image.Image, *, compress: bool = True, quality: str = "Balanced") -> tuple[bytes, float, float, float, float]:
    """Create a single-page PDF containing the image. Returns (pdf_bytes, x0, y0, draw_w, draw_h)."""
    from reportlab.pdfgen import canvas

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

    buf = io.BytesIO()
    c = canvas.Canvas(buf, pagesize=(page_w, page_h))
    # Encode image
    img_buf = io.BytesIO()
    if compress:
        jpeg_quality = PDF_JPEG_QUALITY.get(quality, 88)
        image.save(img_buf, format="JPEG", quality=jpeg_quality, optimize=True)
        fmt = "JPEG"
    else:
        image.save(img_buf, format="PNG", optimize=True)
        fmt = "PNG"
    img_buf.seek(0)
    from reportlab.lib.utils import ImageReader
    c.drawImage(ImageReader(img_buf), x0, y0, width=draw_w, height=draw_h, preserveAspectRatio=True, anchor='c')
    c.showPage()
    c.save()
    return buf.getvalue(), x0, y0, draw_w, draw_h


def _make_text_overlay_pdf(
    page_width: float,
    page_height: float,
    items: list[dict],
) -> bytes:
    """Create a one-page transparent PDF with invisible text items.

    items: dicts with keys x, y (PDF bottom-left coords), text, fontsize.
    """
    from reportlab.pdfgen import canvas

    buf = io.BytesIO()
    c = canvas.Canvas(buf, pagesize=(page_width, page_height))
    # Invisible text render mode
    try:
        c.setTextRenderMode(3)
    except Exception:
        # Older reportlab fallback
        c._code.append("3 Tr")
    for item in items:
        text = item.get("text", "")
        if not text:
            continue
        x = float(item["x"])
        y = float(item["y"])
        fontsize = float(item.get("fontsize", 10))
        try:
            c.setFont("Helvetica", fontsize)
        except Exception:
            pass
        # drawString uses bottom-left origin
        try:
            c.drawString(x, y, text)
        except Exception:
            # Skip characters reportlab can't encode in Helvetica
            try:
                safe = text.encode("latin-1", errors="replace").decode("latin-1")
                c.drawString(x, y, safe)
            except Exception:
                continue
    c.showPage()
    c.save()
    return buf.getvalue()


def _make_page_number_overlay_pdf(page_width: float, page_height: float, label: str) -> bytes:
    from reportlab.pdfgen import canvas
    from reportlab.lib.colors import Color

    buf = io.BytesIO()
    c = canvas.Canvas(buf, pagesize=(page_width, page_height))
    c.setFont("Helvetica", 9)
    c.setFillColor(Color(0.35, 0.35, 0.35))
    # Center near bottom
    c.drawCentredString(page_width / 2.0, 18, label)
    c.showPage()
    c.save()
    return buf.getvalue()


class _PageInfo:
    """Tracks info needed for OCR overlay on a page."""

    def __init__(self, writer_page, page_width: float, page_height: float,
                 image_rect: tuple[float, float, float, float] | None = None):
        self.writer_page = writer_page
        self.page_width = page_width
        self.page_height = page_height
        # image_rect is (x0, y0_bottom_left, draw_w, draw_h) in PDF coords when page is an image page
        self.image_rect = image_rect


def insert_ocr_text_layer_pypdf(
    page_info: _PageInfo,
    image: Image.Image,
    language: str = "eng",
) -> int:
    """Place invisible OCR text over a pypdf page by merging a reportlab overlay.

    Returns number of words inserted.
    """
    try:
        import pytesseract
        from pytesseract import Output
    except ImportError as exc:
        raise RuntimeError("pytesseract is not installed. Install requirements to enable searchable PDFs.") from exc

    from .ocr_engine import configure_pytesseract, find_tesseract
    configure_pytesseract()
    if not find_tesseract():
        raise RuntimeError("Tesseract OCR was not found. Install Tesseract and add it to PATH.")

    data = pytesseract.image_to_data(image.convert("RGB"), lang=language, output_type=Output.DICT, config="--psm 3")

    if page_info.image_rect:
        x0, y0_bl, draw_w, draw_h = page_info.image_rect
        # image_rect is bottom-left based: x0,y0_bl is the bottom-left of the image on the page
        # image pixel (0,0) is top-left of image.
        sx = draw_w / max(1, image.width)
        sy = draw_h / max(1, image.height)
        def map_point(px, py, ph):
            # px,py,ph in image pixels; py is top of word
            pdf_x = x0 + px * sx
            # top of word in PDF from bottom: y0_bl + draw_h - py*sy
            # baseline approx at top + 0.88*height
            pdf_y_top = y0_bl + draw_h - (py * sy)
            pdf_baseline = pdf_y_top - (ph * sy * 0.88)
            return pdf_x, pdf_baseline
    else:
        # Native page: image was rendered from full page. Map image pixels to page points.
        sx = page_info.page_width / max(1, image.width)
        sy = page_info.page_height / max(1, image.height)
        def map_point(px, py, ph):
            pdf_x = px * sx
            pdf_y_top = page_info.page_height - (py * sy)
            pdf_baseline = pdf_y_top - (ph * sy * 0.88)
            return pdf_x, pdf_baseline

    items = []
    texts = data.get("text", [])
    for i, raw_text in enumerate(texts):
        word = (raw_text or "").strip()
        if not word:
            continue
        try:
            conf = float(data.get("conf", ["-1"])[i])
        except Exception:
            conf = -1
        if conf < 25:
            continue
        try:
            left = float(data["left"][i])
            top = float(data["top"][i])
            width = float(data["width"][i])
            height = float(data["height"][i])
        except Exception:
            continue
        pdf_x, pdf_baseline = map_point(left, top, height)
        fontsize = max(4.0, min(28.0, (height * sy) * 0.82))
        items.append({"x": pdf_x, "y": pdf_baseline, "text": word, "fontsize": fontsize})

    if not items:
        return 0

    overlay_pdf = _make_text_overlay_pdf(page_info.page_width, page_info.page_height, items)
    overlay_reader = PdfReader(io.BytesIO(overlay_pdf))
    overlay_page = overlay_reader.pages[0]
    page_info.writer_page.merge_page(overlay_page)
    return len(items)


def export_pdf(
    pages: list[DocumentPage],
    target: Path,
    settings: Optional[dict] = None,
    *,
    searchable: bool = False,
    progress: ProgressCallback = None,
    is_cancelled: CancelCallback = None,
    render_page_fn: Callable = render_page,
    render_raw_fn: Callable = render_raw_page,
) -> Path:
    """Export pages to a PDF file.

    - Preserves native PDF pages when no pixel edits are required.
    - Rasterizes pages that have crop/enhancement/curve/redaction edits.
    - Optionally adds an invisible OCR text layer (searchable PDF).
    - Optionally encrypts with AES-256 (when settings request it).
    - Writes atomically via a temp file in the destination directory.
    """
    settings = dict(settings or {})
    target = Path(target)
    writer = PdfWriter()
    temp_target = target.with_name(f".{target.stem}.{os.getpid()}.partial.pdf")
    page_infos: list[_PageInfo] = []
    try:
        total = len(pages)
        for index, page in enumerate(pages):
            _check_cancelled(is_cancelled)
            _report_progress(progress, index, total)

            pixel_edits = page.has_pixel_edits()
            image_rect = None
            writer_page = None

            if page.kind == "pdf" and not pixel_edits:
                reader = _reader_for_page(page)
                if page.page_index < 0 or page.page_index >= len(reader.pages):
                    raise IndexError(
                        f"Page index {page.page_index} out of range for {page.source_path.name} "
                        f"({len(reader.pages)} page(s))."
                    )
                src_page = reader.pages[page.page_index]
                # Copy page into writer (preserves native content)
                writer.add_page(src_page)
                writer_page = writer.pages[-1]
                if page.rotation:
                    try:
                        writer_page.rotate(page.rotation)
                    except Exception:
                        # fallback
                        current = int(getattr(writer_page, "rotation", 0) or 0)
                        writer_page.rotation = (current + int(page.rotation)) % 360
                # Get page size after rotation
                w = float(writer_page.mediabox.width)
                h = float(writer_page.mediabox.height)
                page_info = _PageInfo(writer_page, w, h, image_rect=None)
            else:
                image = render_page_fn(page, dpi=settings.get("dpi", 300), apply_crop=True)
                pdf_bytes, x0, y0, draw_w, draw_h = _make_image_page_pdf(
                    image,
                    compress=bool(settings.get("compress", True)),
                    quality=settings.get("quality", "Balanced"),
                )
                img_reader = PdfReader(io.BytesIO(pdf_bytes))
                writer.add_page(img_reader.pages[0])
                writer_page = writer.pages[-1]
                w = float(writer_page.mediabox.width)
                h = float(writer_page.mediabox.height)
                page_info = _PageInfo(writer_page, w, h, image_rect=(x0, y0, draw_w, draw_h))

            # Searchable OCR layer
            if searchable:
                has_text = False
                try:
                    if page.kind == "pdf" and not pixel_edits:
                        existing = writer_page.extract_text() or ""
                        has_text = bool(existing.strip())
                except Exception:
                    has_text = False

                if not has_text:
                    if pixel_edits or page.kind != "pdf":
                        ocr_image = render_page_fn(page, dpi=settings.get("dpi", 300), apply_crop=True)
                    else:
                        ocr_image = render_raw_fn(page, dpi=settings.get("dpi", 300))
                    try:
                        insert_ocr_text_layer_pypdf(
                            page_info,
                            ocr_image,
                            language=settings.get("ocr_language", "eng"),
                        )
                    except Exception as exc:
                        # Log but don't silently produce a "searchable" PDF with no text
                        log.warning("OCR text layer failed for page %s: %s", page.display_label(), exc)
                        raise

            # Page numbers overlay
            if settings.get("page_numbers"):
                overlay = _make_page_number_overlay_pdf(page_info.page_width, page_info.page_height, str(index + 1))
                overlay_reader = PdfReader(io.BytesIO(overlay))
                writer_page.merge_page(overlay_reader.pages[0])

            page_infos.append(page_info)

        # Bookmarks / outlines
        if settings.get("bookmarks", True):
            for index, page in enumerate(pages):
                title = page.display_label().replace("\n", " ")[:120]
                try:
                    writer.add_outline_item(title=title, page_number=index)
                except Exception:
                    # bookmark failure should not fail the export
                    log.debug("Could not add bookmark for page %s", index)

        # Metadata
        metadata = {
            "/Title": settings.get("title") or "Universal Document Studio export",
            "/Author": settings.get("author") or "",
            "/Subject": settings.get("subject") or "",
            "/Keywords": settings.get("keywords") or "",
            "/Creator": f"{APP_NAME} {APP_VERSION}",
            "/Producer": f"{APP_NAME} {APP_VERSION} / pypdf",
        }
        try:
            writer.add_metadata(metadata)
        except Exception:
            pass

        _report_progress(progress, total, total)

        # Encryption
        if settings.get("password_protect") and settings.get("password"):
            try:
                writer.encrypt(
                    user_password=settings["password"],
                    owner_password=secrets.token_urlsafe(24),
                    algorithm="AES-256",
                    permissions_flag=0b00001100,  # print + copy as a minimal permission set
                )
            except TypeError:
                # Older pypdf API fallback
                writer.encrypt(settings["password"], secrets.token_urlsafe(24), use_128bit=False)

        target.parent.mkdir(parents=True, exist_ok=True)
        _safe_unlink(temp_target)
        with temp_target.open("wb") as f:
            writer.write(f)
        os.replace(temp_target, target)
        log.info("PDF exported: %s (%d pages, searchable=%s)", target.name, len(pages), searchable)
        return target
    finally:
        try:
            writer.close()
        except Exception:
            pass
        _safe_unlink(temp_target)


def export_split_pdfs(
    pages: list[DocumentPage],
    folder: Path,
    settings: Optional[dict] = None,
    *,
    progress: ProgressCallback = None,
    is_cancelled: CancelCallback = None,
    render_page_fn: Callable = render_page,
    render_raw_fn: Callable = render_raw_page,
) -> list[Path]:
    """Export one PDF per page. Returns list of written paths."""
    settings = dict(settings or {})
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    outputs: list[Path] = []
    total = len(pages)
    for index, page in enumerate(pages, 1):
        _check_cancelled(is_cancelled)
        _report_progress(progress, index - 1, total)
        safe_stem = "".join(
            c if c.isalnum() or c in "-_" else "_"
            for c in Path(page.display_label()).stem
        ).strip("_")
        target = folder / f"{index:04d}_{safe_stem or 'page'}.pdf"
        export_pdf(
            [page],
            target,
            settings,
            searchable=False,
            progress=None,
            is_cancelled=is_cancelled,
            render_page_fn=render_page_fn,
            render_raw_fn=render_raw_fn,
        )
        outputs.append(target)
    _report_progress(progress, total, total)
    log.info("Split PDF export: %d files to %s", len(outputs), folder)
    return outputs
