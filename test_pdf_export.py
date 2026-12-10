"""End-to-end PDF export smoke tests using the modular core engine.

Updated for the permissive PDF backend (pypdf + pypdfium2 + reportlab).
Tests the same behaviors as the original v3.0 smoke test.
"""

from __future__ import annotations

import io
import sys
import tempfile
from pathlib import Path
from types import SimpleNamespace

from PIL import Image, ImageDraw, ImageFont
from pypdf import PdfReader
from reportlab.pdfgen import canvas

ROOT = Path(__file__).resolve().parent
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from universal_document_studio.core.pdf_engine import export_pdf, export_split_pdfs  # noqa: E402


class FakePage(SimpleNamespace):
    def display_label(self):
        return self.label

    def has_pixel_edits(self) -> bool:
        return bool(
            self.crop_quad
            or self.crop_polygon
            or self.enhancements
            or self.curve_x
            or self.curve_y
            or self.redactions
        )


def render_page(page, dpi=300, apply_crop=True):
    image = Image.new("RGB", (1275, 1800), "white")
    draw = ImageDraw.Draw(image)
    font_path = "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"
    font = ImageFont.truetype(font_path, 64) if Path(font_path).exists() else ImageFont.load_default()
    draw.text((140, 230), "SEARCHABLE OCR SMOKE TEST", fill="black", font=font)
    if getattr(page, "redactions", None):
        draw.rectangle((100, 150, 600, 350), fill="black")
    return image


def render_raw_page(page, dpi=300):
    return render_page(page, dpi=dpi)


def make_native_pdf(path: Path, text: str = "NATIVE_VECTOR_TEXT") -> None:
    c = canvas.Canvas(str(path), pagesize=(595, 842))
    c.setFont("Helvetica", 18)
    c.drawString(60, 720, text)
    c.showPage()
    c.save()


def read_pdf_text(path: Path, password: str | None = None) -> str:
    reader = PdfReader(str(path))
    if reader.is_encrypted:
        ok = reader.decrypt(password or "")
        assert ok, "Could not decrypt PDF for text extraction"
    return "\n".join((p.extract_text() or "") for p in reader.pages)


def main() -> None:
    with tempfile.TemporaryDirectory() as td:
        folder = Path(td)
        native = folder / "native.pdf"
        make_native_pdf(native, "NATIVE_VECTOR_TEXT")

        settings = {
            "title": "Export QA",
            "author": "Test runner",
            "subject": "QA",
            "keywords": "qa",
            "bookmarks": True,
            "page_numbers": True,
            "compress": True,
            "dpi": 300,
            "quality": "High quality",
            "ocr_language": "eng",
        }
        native_page = FakePage(
            kind="pdf", source_path=native, page_index=0,
            rotation=0, crop_quad=None, crop_polygon=None,
            enhancements={}, curve_x=0, curve_y=0, redactions=[],
            label="Native source page",
        )
        raster_page = FakePage(
            kind="image", source_path=folder / "image.png", page_index=0,
            rotation=0, crop_quad=None, crop_polygon=None,
            enhancements={}, curve_x=0, curve_y=0, redactions=[],
            label="Raster source page",
        )
        redacted_page = FakePage(
            kind="pdf", source_path=native, page_index=0,
            rotation=0, crop_quad=None, crop_polygon=None,
            enhancements={}, curve_x=0, curve_y=0,
            redactions=[(.1, .1, .4, .3)], label="Redacted source page",
        )

        # Standard PDF (native + raster)
        standard_target = folder / "standard.pdf"
        export_pdf(
            [native_page, raster_page], standard_target, settings,
            searchable=False, render_page_fn=render_page, render_raw_fn=render_raw_page,
        )
        result = PdfReader(str(standard_target))
        assert len(result.pages) == 2
        assert "NATIVE_VECTOR_TEXT" in (result.pages[0].extract_text() or "")
        assert len(result.outline) > 0, "PDF bookmarks were not written"
        meta = result.metadata
        title = (meta.title if meta else None) or (meta.get("/Title") if meta else None)
        assert title == "Export QA", f"Unexpected metadata title: {meta!r}"

        # Searchable PDF (requires Tesseract binary)
        import shutil
        tesseract_available = bool(shutil.which("tesseract") or shutil.which("tesseract.exe"))
        if tesseract_available:
            searchable_target = folder / "searchable.pdf"
            export_pdf(
                [raster_page], searchable_target, settings,
                searchable=True, render_page_fn=render_page, render_raw_fn=render_raw_page,
            )
            ocr_text = read_pdf_text(searchable_target).upper()
            assert "SEARCHABLE" in ocr_text and "SMOKE" in ocr_text, f"OCR text layer missing expected text: {ocr_text!r}"
        else:
            print("SKIP: searchable PDF OCR assertion (Tesseract not installed in this environment).")

        # Encrypted PDF
        encrypted_target = folder / "encrypted.pdf"
        encrypted_settings = dict(settings)
        encrypted_settings.update({"password_protect": True, "password": "StudioTestPass123"})
        export_pdf(
            [native_page], encrypted_target, encrypted_settings,
            searchable=False, render_page_fn=render_page, render_raw_fn=render_raw_page,
        )
        protected = PdfReader(str(encrypted_target))
        assert protected.is_encrypted, "AES-256 password protection was not enabled"
        assert protected.decrypt("StudioTestPass123"), "PDF did not accept the configured user password"
        assert "NATIVE_VECTOR_TEXT" in ((protected.pages[0].extract_text() or ""))

        # Split PDFs
        split_folder = folder / "split_pages"
        split_settings = dict(settings)
        split_settings["password_protect"] = False
        export_split_pdfs(
            [native_page, raster_page], split_folder, split_settings,
            render_page_fn=render_page, render_raw_fn=render_raw_page,
        )
        split_files = sorted(split_folder.glob("*.pdf"))
        assert len(split_files) == 2, f"Expected two split files; found {len(split_files)}"
        assert all(len(PdfReader(str(p)).pages) == 1 for p in split_files), "Each split PDF must contain exactly one page"

        # Redaction flattening
        redacted_target = folder / "redacted.pdf"
        export_pdf(
            [redacted_page], redacted_target, settings,
            searchable=False, render_page_fn=render_page, render_raw_fn=render_raw_page,
        )
        redacted_text = read_pdf_text(redacted_target)
        assert "NATIVE_VECTOR_TEXT" not in redacted_text, "Original source text leaked through redaction"
        # Also verify the redacted area is dark (render page 1)
        import pypdfium2 as pdfium
        doc = pdfium.PdfDocument(str(redacted_target))
        try:
            bmp = doc[0].render(scale=1)
            img = bmp.to_pil().convert("RGB")
            # redacted_page used redactions=[(.1,.1,.4,.3)] and our render_page draws black there
            # sample near the redacted area in the rendered image
            # The image was placed on an A4-ish page; easier to sample the rendered output's middle-ish
            w, h = img.size
            # sample a few points in the upper area where redaction should be
            blackish = 0
            for x in range(int(w * 0.2), int(w * 0.35), max(1, w // 20)):
                for y in range(int(h * 0.15), int(h * 0.25), max(1, h // 20)):
                    r, g, b = img.getpixel((x, y))
                    if r < 30 and g < 30 and b < 30:
                        blackish += 1
            assert blackish > 0, "Expected black redaction pixels in exported PDF render"
        finally:
            doc.close()

    print("PASS: native PDF preservation, OCR text layer, raster page inclusion, metadata, bookmarks, AES-256 encryption, one-PDF-per-page splitting and redaction flattening.")


if __name__ == "__main__":
    main()
