"""Pure image/PDF smoke tests for Universal Document Studio processing helpers."""
from pathlib import Path
import ast
import tempfile
import cv2
import numpy as np
import fitz
import pytesseract
from PIL import Image, ImageDraw

SOURCE = Path(__file__).with_name('universal_document_studio.py')
TREE = ast.parse(SOURCE.read_text(encoding='utf-8'))
NAMES = {
    'order_quad', 'detect_document_quad', 'perspective_warp',
    'polygon_mask_crop', 'curve_correct', 'enhance_document_image', 'apply_redactions'
}
selected = [n for n in TREE.body if isinstance(n, ast.FunctionDef) and n.name in NAMES]
namespace = {'np': np, 'cv2': cv2, 'Image': Image, 'ImageDraw': ImageDraw,
             'ImageOps': __import__('PIL.ImageOps', fromlist=['ImageOps']), 'Optional': __import__('typing').Optional}
exec(compile(ast.Module(body=selected, type_ignores=[]), str(SOURCE), 'exec'), namespace)

# Synthetic page image with a dark border and text to imitate a photograph/scan.
img = Image.new('RGB', (900, 1200), '#b7b7b7')
d = ImageDraw.Draw(img)
d.polygon([(100, 110), (790, 70), (820, 1080), (125, 1120)], fill='white', outline='black', width=8)
d.text((220, 240), 'DOCUMENT STUDIO TEST', fill='black')
d.text((220, 310), 'CONFIDENTIAL SAMPLE TEXT', fill='black')

quad = namespace['detect_document_quad'](img)
assert quad is not None, 'auto document edge detection did not detect the synthetic page'
warped = namespace['perspective_warp'](img, quad)
assert warped.width > 300 and warped.height > 300

poly = ((.2,.02),(.8,.02),(.98,.2),(.98,.8),(.8,.98),(.2,.98),(.02,.8),(.02,.2))
poly_result = namespace['polygon_mask_crop'](img, poly)
assert poly_result.width > 100 and poly_result.height > 100

curved = namespace['curve_correct'](img, .04, -.03)
assert curved.size == img.size

enhanced = namespace['enhance_document_image'](img, {'grayscale': True, 'contrast': True, 'sharpen': True})
assert enhanced.mode == 'RGB' and enhanced.size == img.size

after_redact = namespace['apply_redactions'](img, [(0.15,0.15,0.6,0.4)])
assert after_redact.getpixel((300, 300)) == (0,0,0)

# Validate PyMuPDF invisible text insertion semantics and text extraction.
with tempfile.TemporaryDirectory() as td:
    pdf_path = Path(td) / 'ocr_hidden_layer_test.pdf'
    doc = fitz.open()
    page = doc.new_page(width=595, height=842)
    page.insert_text((60, 120), 'INVISIBLE_SEARCH_TOKEN', fontsize=16, render_mode=3)
    doc.save(pdf_path)
    doc.close()
    check = fitz.open(pdf_path)
    extracted = check[0].get_text()
    assert 'INVISIBLE_SEARCH_TOKEN' in extracted, 'invisible OCR text is not searchable'
    check.close()

print('PASS: auto-detection, perspective transform, polygon crop, curve correction, enhancement, redaction and invisible text extraction.')
print('Tesseract version:', pytesseract.get_tesseract_version())
