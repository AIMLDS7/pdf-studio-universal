# Microsoft Store Listing Draft — Universal Document Studio

> Draft only. Verify all claims against the actual tested build before submission.
> Do not publish claims for features that are not implemented/tested.

## App name (reserve in Partner Center)
Universal Document Studio

## Short description (plain language)
Organize, correct, redact, OCR, and export documents locally on your Windows PC.

## Description
Universal Document Studio is a local-first Windows desktop workspace for working with documents and scanned pages.

Import PDFs, images, and common document formats. Reorder pages, rotate, crop with perspective correction, apply image cleanup, add rectangular redactions, run OCR, and export to PDF, image, and text formats.

**Built for local work**
- Processes documents on your device.
- No automatic cloud upload of your files.
- Original source files are never modified.

**Key capabilities (current release)**
- Import PDF, image, and supported Office/text files (Office/text import requires local LibreOffice).
- Page thumbnail workspace with reorder, duplicate, rotate, and delete.
- Four-point perspective correction for scanned pages.
- Eight-point polygon clipping for irregular edges.
- Image enhancement: deskew, grayscale, black-and-white, denoise, contrast, sharpen, background whitening.
- Experimental manual curvature correction for mild page bowing.
- Rectangular redaction burned into exported page pixels.
- OCR/searchable PDF (requires local Tesseract).
- PDF/A-2b export via OCRmyPDF (requires local OCRmyPDF + Tesseract).
- PDF export with metadata, bookmarks, page numbers, quality settings, and optional AES-256 password.
- Split PDF (one page per file).
- Image export (JPG/PNG/TIFF) and text extraction (TXT/DOCX text extraction).

**Important notes**
- OCR accuracy depends on scan quality and installed language data.
- DOCX export extracts text only; it does not reconstruct original layout.
- Redaction is rectangular and page-local; always review exported files before sharing.
- PDF/A and Office import depend on optional external tools installed locally.

## Category
Productivity > Office tools / Document management (confirm exact Store category at submission)

## Keywords
PDF, document scanner, OCR, redact PDF, perspective crop, deskew, merge PDF, split PDF, searchable PDF, PDF/A, document workspace

## What's new (3.1.0)
- Modularized architecture for maintainability.
- Improved logging, settings persistence, and unsaved-change handling.
- Background export worker for better responsiveness.
- Security hardening and licensing audit documentation.
- Packaging/build scripts and MSIX manifest template prepared (Windows validation pending).

## Support contact
PLACEHOLDER_SUPPORT_EMAIL

## Website
PLACEHOLDER_WEBSITE_URL

## Privacy policy URL
PLACEHOLDER_PRIVACY_POLICY_URL (host docs/privacy_policy.md content publicly)

## Copyright / trademark
PLACEHOLDER_PUBLISHER_NAME
