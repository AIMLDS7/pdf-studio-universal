# PDF Studio Universal

Local-first Windows desktop document workspace for importing, organizing, correcting, redacting, OCR-processing, and exporting documents.

> **Release status (2026-12-10):** engineering release 3.1.1. The core processing logic and project/PDF tests pass in a Linux sandbox, but **Windows GUI runtime, MSIX packaging, WACK, and Microsoft Store submission have not been completed in this environment**. See `log.md` and `docs/requirement_matrix.md`.

## What works in this release

### Document workspace
- Import PDF, PNG/JPG/BMP/TIFF/GIF/WEBP, TXT, and Office formats (Office/TXT conversion requires local LibreOffice).
- Multi-page PDF and multi-frame image import.
- Thumbnail page list with reorder (drag/drop), duplicate, delete, rotate.
- Drag-and-drop file import.
- Open/save `.udsproj` project files (page order + non-destructive edits).
- Recent projects and unsaved-change prompts.

### Page correction (non-destructive)
- 4-point perspective crop with manual corner handles.
- Auto-detect document corners (best-effort heuristic).
- 8-point polygon clip (irregular edge clipping; not 8-point perspective transform).
- Enhancements: deskew, grayscale, B/W, denoise, contrast, sharpen, white background.
- Experimental manual curvature correction (mild bow only; not mesh dewarp).

### Redaction
- Manual rectangular redaction regions.
- Redactions are burned into rendered pixels on export; redacted pages are rasterized so original PDF text/vector objects are not copied underneath.
- Original source files are never modified.
- **Always review exported files before sharing.** Redaction is page-local/rectangular.

### Export
- PDF (preserves native PDF pages when no pixel edits are applied).
- Searchable PDF (Tesseract OCR invisible text layer for scanned/edited pages).
- PDF/A-2b via OCRmyPDF (optional external tool).
- Split PDF (one PDF per page).
- JPG / PNG / multipage TIFF.
- TXT and DOCX text extraction (DOCX is **not** layout-faithful reconstruction).
- Metadata, bookmarks, page numbers, DPI/quality settings.
- Optional AES-256 PDF open password (standard/searchable/split PDF; not PDF/A).

### Security / privacy
- Local-first processing. No automatic document upload.
- Passwords are not saved in project files, settings, or logs.
- Atomic temp-file writes for project and all supported export saves.

## Known limitations (honest)

- **Windows GUI runtime not tested here** (no Windows/PySide6 GUI session in this environment).
- **MSIX not built/WACK not run** here (Windows SDK required).
- **PyMuPDF AGPL blocker resolved in source**: the app now uses a permissive PDF stack (pypdfium2 + pypdf + cryptography + reportlab). This still requires real-world Windows validation before commercial distribution. See `docs/licensing_audit.md`.
- OCR quality depends on image quality and installed Tesseract language data.
- Searchable PDF OCR placement should be reviewed for complex layouts.
- PDF/A requires external OCRmyPDF + Tesseract and independent validation.
- Curvature correction is experimental and not true mesh/book dewarping.
- DOCX export is text extraction only; no XLSX/PPTX reconstruction.
- No custom page-range split UI (split is one-file-per-page).
- No autosave/crash-recovery yet.
- Office import depends on local LibreOffice.

## Project layout

```
src/universal_document_studio/   # application package
  core/                          # image/PDF/OCR/export engines (no Qt)
  ui/                            # PySide6 UI
  services/                      # logging/settings/project/file services
packaging/                       # MSIX manifest and Windows scripts
docs/                            # architecture, privacy, licensing, release checklist
tests/                           # unit/integration/security tests
.github/workflows/               # Windows CI
run_studio.py                    # dev launcher
```

## Developer quick start (Windows)

```powershell
py -3.11 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements-dev.txt
$env:PYTHONPATH = "src"
python -m universal_document_studio
```

## Tests

```powershell
$env:PYTHONPATH = "src"
python -m pytest -q
python test_document_processing.py
python test_pdf_export.py
python test_project_persistence.py
```

Linux/sandbox note: tests pass in this environment; the searchable-PDF OCR smoke assertion is skipped when the `tesseract` binary is not installed.

## Build / packaging

- PyInstaller build: `packaging/windows/build.ps1`
- MSIX packaging template: `packaging/windows/package-msix.ps1` + `packaging/msix/AppxManifest.xml`
- Validation checklist: `packaging/windows/test-package.ps1` and `docs/release_checklist.md`

These scripts are Windows-targeted and were **not executed** in this Linux environment.

## Licensing / Store readiness

Before commercial Microsoft Store distribution:
1. ~~Resolve the PyMuPDF AGPL/commercial licensing blocker.~~ **Done in source (v3.1.1):** replaced with permissive pypdfium2/pypdf/cryptography/reportlab stack. Validate on Windows with real PDFs.
2. Regenerate third-party notices/SBOM from the exact Windows build.
3. Run WACK and Windows runtime validation.
4. Complete Partner Center identity, privacy/support URLs, and listing assets.
5. Obtain/confirm PySide6 LGPL compliance artifacts for the packaged build.

See:
- `docs/licensing_audit.md`
- `THIRD_PARTY_NOTICES.md`
- `docs/release_checklist.md`
- `docs/privacy_policy.md`

## Documentation

- `docs/architecture.md`
- `docs/installation.md`
- `docs/privacy_policy.md`
- `docs/terms.md`
- `docs/licensing_audit.md`
- `SECURITY.md`
- `CHANGELOG.md`
- `log.md`
