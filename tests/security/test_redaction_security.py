from __future__ import annotations

import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

from PIL import Image, ImageDraw, ImageFont
from pypdf import PdfReader
from reportlab.pdfgen import canvas

from universal_document_studio.core.pdf_engine import export_pdf


class FakePage(SimpleNamespace):
    __test__ = False

    def display_label(self):
        return self.label

    def has_pixel_edits(self) -> bool:
        return bool(self.crop_quad or self.crop_polygon or self.enhancements or self.curve_x or self.curve_y or self.redactions)


def render_page(page, dpi=300, apply_crop=True):
    image = Image.new("RGB", (1275, 1800), "white")
    draw = ImageDraw.Draw(image)
    font_path = "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"
    font = ImageFont.truetype(font_path, 64) if Path(font_path).exists() else ImageFont.load_default()
    draw.text((140, 230), "TOP_SECRET_TOKEN", fill="black", font=font)
    if getattr(page, "redactions", None):
        draw.rectangle((100, 150, 900, 350), fill="black")
    return image


def render_raw_page(page, dpi=300):
    image = Image.new("RGB", (1275, 1800), "white")
    draw = ImageDraw.Draw(image)
    font_path = "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"
    font = ImageFont.truetype(font_path, 64) if Path(font_path).exists() else ImageFont.load_default()
    draw.text((140, 230), "TOP_SECRET_TOKEN", fill="black", font=font)
    return image


def make_pdf(path: Path, text: str) -> None:
    c = canvas.Canvas(str(path), pagesize=(595, 842))
    c.setFont("Helvetica", 18)
    c.drawString(60, 720, text)
    c.showPage()
    c.save()


class RedactionSecurityTests(unittest.TestCase):
    def test_redacted_export_does_not_contain_original_pdf_text(self):
        with tempfile.TemporaryDirectory() as td:
            folder = Path(td)
            native = folder / "native.pdf"
            make_pdf(native, "TOP_SECRET_TOKEN")

            redacted_page = FakePage(
                kind="pdf", source_path=native, page_index=0,
                rotation=0, crop_quad=None, crop_polygon=None,
                enhancements={}, curve_x=0, curve_y=0,
                redactions=[(.05, .05, .9, .3)],
                label="Redacted",
            )
            target = folder / "out.pdf"
            export_pdf([redacted_page], target, {"dpi": 200}, searchable=False,
                       render_page_fn=render_page, render_raw_fn=render_raw_page)

            reader = PdfReader(str(target))
            text = "\n".join((p.extract_text() or "") for p in reader.pages)
            self.assertNotIn("TOP_SECRET_TOKEN", text)

    def test_redacted_export_has_black_pixels_in_redacted_area(self):
        with tempfile.TemporaryDirectory() as td:
            folder = Path(td)
            native = folder / "native.pdf"
            make_pdf(native, "TOP_SECRET_TOKEN")

            redacted_page = FakePage(
                kind="pdf", source_path=native, page_index=0,
                rotation=0, crop_quad=None, crop_polygon=None,
                enhancements={}, curve_x=0, curve_y=0,
                redactions=[(.1, .1, .5, .3)],
                label="Redacted",
            )
            target = folder / "out.pdf"
            export_pdf([redacted_page], target, {"dpi": 150}, searchable=False,
                       render_page_fn=render_page, render_raw_fn=render_raw_page)

            import pypdfium2 as pdfium
            doc = pdfium.PdfDocument(str(target))
            try:
                img = doc[0].render(scale=1).to_pil().convert("RGB")
            finally:
                doc.close()
            # redaction was (.1,.1,.5,.3) in source-image normalized coords, rendered into the PDF.
            # Sample the middle of the redacted area in the exported page.
            sx = int(img.width * 0.3)
            sy = int(img.height * 0.2)
            pixel = img.getpixel((sx, sy))
            self.assertEqual(pixel, (0, 0, 0))


if __name__ == "__main__":
    unittest.main()
