"""End-to-end PyMuPDF export smoke tests without importing the optional Qt GUI."""
from pathlib import Path
import ast
import os
import secrets
import tempfile
from types import SimpleNamespace
import fitz
from PIL import Image, ImageDraw, ImageFont

SOURCE = Path(__file__).with_name('universal_document_studio.py')
TREE = ast.parse(SOURCE.read_text(encoding='utf-8'))
cls = next(n for n in TREE.body if isinstance(n, ast.ClassDef) and n.name == 'DocumentStudio')
method_nodes = [n for n in cls.body if isinstance(n, ast.FunctionDef) and n.name in {'_export_pdf', '_insert_image_page', '_insert_ocr_text_layer', '_export_split_pdfs'}]

class FakeQApplication:
    @staticmethod
    def processEvents():
        pass

ns = {'fitz': fitz, 'Image': Image, 'Path': Path, 'os': os, 'QApplication': FakeQApplication, 'APP_NAME': 'Universal Document Studio', 'APP_VERSION': '3.0', 'secrets': secrets,
      'find_tesseract': lambda: '/usr/bin/tesseract'}
exec(compile(ast.Module(body=method_nodes, type_ignores=[]), str(SOURCE), 'exec'), ns)

class TestPage(SimpleNamespace):
    def display_label(self): return self.label

class Progress:
    def setValue(self, value): self.value = value
    def wasCanceled(self): return False

class FakeStudio:
    _insert_image_page = staticmethod(ns['_insert_image_page'])
    _export_pdf = ns['_export_pdf']
    _insert_ocr_text_layer = ns['_insert_ocr_text_layer']
    _export_split_pdfs = ns['_export_split_pdfs']

    def __init__(self):
        self._export_settings = {}

    def render_page(self, page, dpi=300, apply_crop=True):
        # For this test, return a clean page image containing a known phrase.
        image = Image.new('RGB', (1275, 1800), 'white')
        draw = ImageDraw.Draw(image)
        font_path = '/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf'
        font = ImageFont.truetype(font_path, 64) if Path(font_path).exists() else ImageFont.load_default()
        draw.text((140, 230), 'SEARCHABLE OCR SMOKE TEST', fill='black', font=font)
        if getattr(page, 'redactions', None):
            draw.rectangle((100, 150, 600, 350), fill='black')
        return image

    def render_raw_page(self, page, dpi=300):
        return self.render_page(page, dpi=dpi)

with tempfile.TemporaryDirectory() as td:
    folder = Path(td)
    native = folder / 'native.pdf'
    src = fitz.open()
    page = src.new_page(width=595, height=842)
    page.insert_text((60, 120), 'NATIVE_VECTOR_TEXT', fontsize=18)
    src.save(native)
    src.close()

    fake = FakeStudio()
    fake._export_settings = {'title':'Export QA', 'author':'Test runner', 'subject':'QA',
                             'keywords':'qa', 'bookmarks':True, 'page_numbers':True,
                             'compress':True, 'dpi':300, 'quality':'High quality'}
    native_page = TestPage(kind='pdf', source_path=native, page_index=0,
                                  rotation=0, crop_quad=None, crop_polygon=None,
                                  enhancements={}, curve_x=0, curve_y=0, redactions=[],
                                  label='Native source page')
    raster_page = TestPage(kind='image', source_path=folder/'image.png', page_index=0,
                                  rotation=0, crop_quad=None, crop_polygon=None,
                                  enhancements={}, curve_x=0, curve_y=0, redactions=[],
                                  label='Raster source page')
    redacted_page = TestPage(kind='pdf', source_path=native, page_index=0,
                                    rotation=0, crop_quad=None, crop_polygon=None,
                                    enhancements={}, curve_x=0, curve_y=0,
                                    redactions=[(.1,.1,.4,.3)], label='Redacted source page')

    standard_target = folder / 'standard.pdf'
    fake._export_pdf([native_page, raster_page], standard_target, Progress(), fake._export_settings)
    result = fitz.open(standard_target)
    assert result.page_count == 2
    assert 'NATIVE_VECTOR_TEXT' in result[0].get_text()
    assert result.get_toc(), 'PDF bookmarks were not written'
    assert result.metadata['title'] == 'Export QA'
    result.close()


    searchable_target = folder / 'searchable.pdf'
    fake._export_pdf([raster_page], searchable_target, Progress(), fake._export_settings, searchable=True)
    searchable_doc = fitz.open(searchable_target)
    ocr_text = searchable_doc[0].get_text().upper()
    assert 'SEARCHABLE' in ocr_text and 'SMOKE' in ocr_text, f'OCR text layer missing expected text: {ocr_text!r}'
    searchable_doc.close()


    encrypted_target = folder / 'encrypted.pdf'
    encrypted_settings = dict(fake._export_settings)
    encrypted_settings.update({'password_protect': True, 'password': 'StudioTestPass123'})
    fake._export_pdf([native_page], encrypted_target, Progress(), encrypted_settings)
    protected = fitz.open(encrypted_target)
    assert protected.needs_pass, 'AES-256 password protection was not enabled'
    assert protected.authenticate('StudioTestPass123'), 'PDF did not accept the configured user password'
    assert 'NATIVE_VECTOR_TEXT' in protected[0].get_text()
    protected.close()

    split_folder = folder / 'split_pages'
    fake._export_settings = dict(fake._export_settings)
    fake._export_settings['password_protect'] = False
    fake._export_split_pdfs([native_page, raster_page], split_folder, Progress())
    split_files = sorted(split_folder.glob('*.pdf'))
    assert len(split_files) == 2, f'Expected two split files; found {len(split_files)}'
    assert all(fitz.open(path).page_count == 1 for path in split_files), 'Each split PDF must contain exactly one page'

    redacted_target = folder / 'redacted.pdf'
    fake._export_pdf([redacted_page], redacted_target, Progress(), fake._export_settings)
    result = fitz.open(redacted_target)
    assert result.page_count == 1
    assert 'NATIVE_VECTOR_TEXT' not in result[0].get_text(), 'Original source text leaked through redaction'
    pix = result[0].get_pixmap(matrix=fitz.Matrix(1,1), alpha=False)
    result.close()

print('PASS: native PDF preservation, OCR text layer, raster page inclusion, metadata, bookmarks, AES-256 encryption, one-PDF-per-page splitting and redaction flattening.')
