# Third-Party Notices

Universal Document Studio uses third-party open-source software. This file is a
source-declared notice inventory. **Before any commercial/MSIX/Store distribution,
regenerate notices from the exact wheels/binaries included in the Windows release build.**

## Status update (2026-12-10)

**PyMuPDF (AGPL/commercial) has been removed** from the application runtime and tests.
The PDF engine now uses permissive libraries (pypdfium2, pypdf, cryptography, reportlab).

## Python dependencies (declared)

### PySide6 / Qt for Python
- Project: https://www.qt.io/qt-for-python
- License: LGPL-3.0-only / GPL-2.0-only / GPL-3.0-only / Commercial (see package metadata)
- Notes: Use unmodified wheels; include Qt/PySide6 license texts in packaged releases; comply with LGPL obligations.

### pypdfium2
- Project: https://github.com/pypdfium2-team/pypdfium2
- License: Apache-2.0 OR BSD-3-Clause
- Used for PDF rendering and text extraction.

### pypdf
- Project: https://github.com/py-pdf/pypdf
- License: BSD-3-Clause
- Used for PDF merge/split/metadata/bookmarks/encryption.

### cryptography
- Project: https://cryptography.io/
- License: Apache-2.0 OR BSD-3-Clause
- Used by pypdf for AES-256 PDF encryption.

### opencv-python-headless
- Project: https://github.com/opencv/opencv-python
- License: Apache-2.0 (OpenCV) / MIT (wrapper) + bundled third-party notices (verify release wheel).

### Pillow
- Project: https://python-pillow.org/
- License: HPND

### NumPy
- Project: https://numpy.org/
- License: BSD-3-Clause

### pytesseract
- Project: https://github.com/madmaze/pytesseract
- License: Apache-2.0

### python-docx
- Project: https://python-docx.readthedocs.io/
- License: MIT

### reportlab
- Project: https://www.reportlab.com/
- License: BSD-3-Clause (open-source package)

## Optional external tools (not bundled)

### Tesseract OCR — Apache-2.0
### OCRmyPDF — MPL-2.0
### LibreOffice — MPL-2.0 / LGPL-3.0+ (component-specific)
### Ghostscript (optional, external) — AGPL/commercial; do not bundle.

## Build/release action

For each release build:
1. Run `pip-licenses` (or equivalent) in the build venv.
2. Collect license texts for every bundled package/wheel.
3. Include Qt/PySide6 license files.
4. Review OpenCV wheel notices.
5. Update this file with exact versions.
