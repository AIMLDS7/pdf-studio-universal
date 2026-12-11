# Licensing & Redistribution Audit

**Project:** Universal Document Studio  
**Version audited:** 3.1.1 (source audit)  
**Date:** 2026-12-10  
**Status:** P0 PyMuPDF blocker RESOLVED in source (replaced with permissive stack). Remaining items require Windows release-build verification.

This document is an engineering audit aid, not legal advice. A qualified IP/commercial lawyer should review before commercial distribution.

## Summary

| Component | License | Risk | Status |
|---|---|---:|---|
| PyMuPDF (`fitz`/`pymupdf`) | AGPL-3.0 OR commercial | ~~CRITICAL~~ | **RESOLVED** — removed from application source/tests. No longer a runtime dependency. |
| pypdfium2 | Apache-2.0 OR BSD-3-Clause | LOW | Permissive. Used for PDF rendering/text extraction. Include notices. |
| pypdf | BSD-3-Clause | LOW | Permissive. Used for PDF merge/split/encryption/metadata/bookmarks. |
| cryptography | Apache-2.0 OR BSD-3-Clause | LOW | Permissive. Required by pypdf for AES encryption. |
| PySide6 / Qt for Python | LGPL-3.0 / GPL / commercial | HIGH | Acceptable for commercial distribution **only if LGPL obligations are met** (dynamic linking, notices, allow replacement of LGPL components). Confirm exact wheel licenses in Windows build. |
| Tesseract OCR (external) | Apache-2.0 | LOW | Not bundled. |
| OpenCV (`opencv-python-headless`) | Apache-2.0 (+ bundled third-party notices in wheel) | MEDIUM | Verify wheel NOTICE/LICENSE files in the actual Windows release build. |
| Pillow | HPND | LOW | Permissive. |
| numpy | BSD-3-Clause | LOW | Permissive. |
| python-docx | MIT | LOW | Permissive. |
| reportlab | BSD-3-Clause (open-source package) | LOW | Confirm open-source package used. |
| pytesseract | Apache-2.0 | LOW | Permissive. |
| ocrmypdf (external optional) | MPL-2.0 | MEDIUM | Not bundled. |
| Ghostscript (external optional) | AGPL/commercial | **CRITICAL if bundled** | Do not bundle. |
| LibreOffice (external optional) | MPL-2.0 / LGPL-3.0+ | HIGH if bundled | Do not bundle. |

## PyMuPDF blocker resolution (implemented)

**Previous state:** PyMuPDF (AGPL/commercial) was the core PDF engine.  
**Resolution:** Replaced with permissive stack:
- **pypdfium2** for PDF page rendering and text extraction.
- **pypdf** for PDF assembly, page copy, metadata, bookmarks, encryption (AES-256 via cryptography).
- **reportlab** for image-page generation and invisible OCR text overlays.

**Verification:** `python -m pytest -q` (36 passed) and smoke tests passed after migration. No `fitz`/`pymupdf` imports remain in `src/` or `tests/`.

**Remaining validation:** Real-world Windows runtime testing with complex/encrypted/scanned PDFs is still required. The new backend's text extraction and overlay positioning should be validated against representative documents.

## PySide6 / Qt (HIGH - still requires compliance)

- Use unmodified PySide6 wheels.
- Include LGPL/Qt license texts in the distributed package.
- Do not statically link or prevent relinking/replacement of LGPL components.
- Document third-party notices in the installer/MSIX.

## MSIX / full-trust notes

- `runFullTrust` is required for this packaged Win32 desktop app.
- External tools (LibreOffice/Tesseract/OCRmyPDF) are not bundled; this avoids major redistribution/license issues.
- Do not bundle Ghostscript/LibreOffice/OCRmyPDF binaries without separate license review.

## Release checklist (licensing)

- [x] PyMuPDF removed from app runtime dependency.
- [ ] Regenerate notices from the exact Windows build (`pip-licenses` / wheel LICENSE files).
- [ ] Include PySide6/Qt license files in package.
- [ ] Review OpenCV wheel NOTICE/LICENSE files from release build.
- [ ] Run `pip-audit` on release environment.
- [ ] Lawyer review before commercial Store submission (recommended).
