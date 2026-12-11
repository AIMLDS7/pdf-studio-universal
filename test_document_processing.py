"""Image/PDF smoke tests for Universal Document Studio processing helpers.

Updated for the modular package structure (v3.1). Tests the same behaviors as
the original v3.0 smoke test.
"""

from __future__ import annotations

import sys
import tempfile
from pathlib import Path

import cv2
from pypdf import PdfReader
import numpy as np
import pytesseract
from PIL import Image, ImageDraw

# Allow running from the project root without installing the package.
ROOT = Path(__file__).resolve().parent
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from universal_document_studio.core.image_engine import (  # noqa: E402
    apply_redactions,
    curve_correct,
    detect_document_quad,
    enhance_document_image,
    perspective_warp,
    polygon_mask_crop,
)


def main() -> None:
    # Synthetic page image with a dark border and text to imitate a photograph/scan.
    img = Image.new("RGB", (900, 1200), "#b7b7b7")
    d = ImageDraw.Draw(img)
    d.polygon([(100, 110), (790, 70), (820, 1080), (125, 1120)], fill="white", outline="black", width=8)
    d.text((220, 240), "DOCUMENT STUDIO TEST", fill="black")
    d.text((220, 310), "CONFIDENTIAL SAMPLE TEXT", fill="black")

    quad = detect_document_quad(img)
    assert quad is not None, "auto document edge detection did not detect the synthetic page"
    warped = perspective_warp(img, quad)
    assert warped.width > 300 and warped.height > 300

    poly = ((.2, .02), (.8, .02), (.98, .2), (.98, .8), (.8, .98), (.2, .98), (.02, .8), (.02, .2))
    poly_result = polygon_mask_crop(img, poly)
    assert poly_result.width > 100 and poly_result.height > 100

    curved = curve_correct(img, .04, -.03)
    assert curved.size == img.size

    enhanced = enhance_document_image(img, {"grayscale": True, "contrast": True, "sharpen": True})
    assert enhanced.mode == "RGB" and enhanced.size == img.size

    after_redact = apply_redactions(img, [(0.15, 0.15, 0.6, 0.4)])
    assert after_redact.getpixel((300, 300)) == (0, 0, 0)

    # Validate invisible OCR text overlay semantics (reportlab + pypdf merge).
    with tempfile.TemporaryDirectory() as td:
        from reportlab.pdfgen import canvas
        from universal_document_studio.core.ocr_engine import build_invisible_text_overlay_pdf
        from pypdf import PdfWriter

        pdf_path = Path(td) / "ocr_hidden_layer_test.pdf"
        # Base page
        base_buf = __import__('io').BytesIO()
        c = canvas.Canvas(base_buf, pagesize=(595, 842))
        c.showPage()
        c.save()
        base_reader = PdfReader(__import__('io').BytesIO(base_buf.getvalue()))
        writer = PdfWriter()
        writer.add_page(base_reader.pages[0])

        # Invisible overlay
        overlay_bytes = build_invisible_text_overlay_pdf(
            595, 842,
            [{"x": 60, "y": 700, "text": "INVISIBLE_SEARCH_TOKEN", "fontsize": 16}],
        )
        overlay_reader = PdfReader(__import__('io').BytesIO(overlay_bytes))
        writer.pages[0].merge_page(overlay_reader.pages[0])
        with open(pdf_path, "wb") as f:
            writer.write(f)

        check = PdfReader(str(pdf_path))
        extracted = check.pages[0].extract_text() or ""
        assert "INVISIBLE_SEARCH_TOKEN" in extracted, f"invisible OCR text is not searchable: {extracted!r}"

    print("PASS: auto-detection, perspective transform, polygon crop, curve correction, enhancement, redaction and invisible text extraction.")
    try:
        print("Tesseract version:", pytesseract.get_tesseract_version())
    except Exception as exc:
        print("Tesseract version: unavailable ({})".format(exc))


if __name__ == "__main__":
    main()
