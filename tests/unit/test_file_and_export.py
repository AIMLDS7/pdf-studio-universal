from __future__ import annotations

import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from PIL import Image, ImageDraw

from universal_document_studio.core.export_engine import export_images, export_tiff, export_extracted_text
from universal_document_studio.services.file_service import sanitize_filename, text_file_to_pdf


class FakePage(SimpleNamespace):
    __test__ = False
    def display_label(self):
        return self.label

    def has_pixel_edits(self) -> bool:
        return False


def render_page(page, dpi=150, apply_crop=True):
    img = Image.new("RGB", (400, 300), "white")
    d = ImageDraw.Draw(img)
    d.text((20, 20), "HELLO", fill="black")
    return img


class FileAndExportTests(unittest.TestCase):
    def test_sanitize_filename(self):
        self.assertEqual(sanitize_filename('a/b:c*?"<>|.pdf'), "a_b_c______.pdf")
        self.assertEqual(sanitize_filename("", fallback="page"), "page")

    def test_text_file_to_pdf(self):
        with tempfile.TemporaryDirectory() as td:
            src = Path(td) / "in.txt"
            src.write_text("Hello world\nLine 2", encoding="utf-8")
            out = Path(td) / "out.pdf"
            text_file_to_pdf(src, out)
            self.assertTrue(out.exists())
            self.assertGreater(out.stat().st_size, 100)

    def test_export_images_png(self):
        with tempfile.TemporaryDirectory() as td:
            pages = [FakePage(label="p1"), FakePage(label="p2")]
            out_dir = Path(td) / "imgs"
            paths = export_images(pages, out_dir, fmt="PNG images", settings={"dpi": 72}, render_page_fn=render_page)
            self.assertEqual(len(paths), 2)
            self.assertTrue(all(p.exists() for p in paths))
            self.assertFalse(list(out_dir.glob("*.partial.*")))

    def test_failed_image_export_preserves_existing_destination(self):
        with tempfile.TemporaryDirectory() as td:
            out_dir = Path(td) / "imgs"
            out_dir.mkdir()
            target = out_dir / "page_0001.png"
            target.write_bytes(b"previous complete export")
            page = FakePage(label="p1")
            with patch.object(Image.Image, "save", side_effect=OSError("simulated write failure")):
                with self.assertRaises(OSError):
                    export_images([page], out_dir, fmt="PNG images", settings={"dpi": 72}, render_page_fn=render_page)
            self.assertEqual(target.read_bytes(), b"previous complete export")
            self.assertFalse(list(out_dir.glob("*.partial.*")))

    def test_export_tiff(self):
        with tempfile.TemporaryDirectory() as td:
            pages = [FakePage(label="p1"), FakePage(label="p2")]
            out = Path(td) / "out.tiff"
            result = export_tiff(pages, out, settings={"dpi": 72}, render_page_fn=render_page)
            self.assertTrue(result.exists())
            self.assertGreater(result.stat().st_size, 100)
            self.assertFalse(list(Path(td).glob("*.partial.*")))

    def test_export_txt_extraction(self):
        # Test text extraction from a native PDF page (no OCR needed).
        with tempfile.TemporaryDirectory() as td:
            from reportlab.pdfgen import canvas
            pdf = Path(td) / "src.pdf"
            c = canvas.Canvas(str(pdf), pagesize=(300, 200))
            c.setFont("Helvetica", 14)
            c.drawString(50, 120, "HELLO_NATIVE_TEXT")
            c.save()
            page = FakePage(
                kind="pdf", source_path=pdf, page_index=0, label="P1",
                rotation=0, crop_quad=None, crop_polygon=None, enhancements={}, curve_x=0, curve_y=0, redactions=[],
            )
            out = Path(td) / "out.txt"
            export_extracted_text([page], out, docx=False, settings={}, render_page_fn=render_page)
            content = out.read_text(encoding="utf-8")
            self.assertIn("HELLO_NATIVE_TEXT", content)
            self.assertFalse(list(Path(td).glob("*.partial.*")))

    def test_export_docx_extraction(self):
        with tempfile.TemporaryDirectory() as td:
            from reportlab.pdfgen import canvas
            pdf = Path(td) / "src.pdf"
            c = canvas.Canvas(str(pdf), pagesize=(300, 200))
            c.setFont("Helvetica", 14)
            c.drawString(50, 120, "HELLO_DOCX_TEXT")
            c.save()
            page = FakePage(
                kind="pdf", source_path=pdf, page_index=0, label="P1",
                rotation=0, crop_quad=None, crop_polygon=None, enhancements={}, curve_x=0, curve_y=0, redactions=[],
            )
            out = Path(td) / "out.docx"
            export_extracted_text([page], out, docx=True, settings={}, render_page_fn=render_page)
            self.assertTrue(out.exists())
            # Verify it's a real docx (zip) and contains our text
            from zipfile import ZipFile
            with ZipFile(out) as z:
                names = z.namelist()
                self.assertIn("word/document.xml", names)
                xml = z.read("word/document.xml").decode("utf-8", errors="ignore")
                self.assertIn("HELLO_DOCX_TEXT", xml)
            self.assertFalse(list(Path(td).glob("*.partial.*")))


if __name__ == "__main__":
    unittest.main()
