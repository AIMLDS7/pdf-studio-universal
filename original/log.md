# Universal Document Studio — Change Log

All dates use ISO 8601 format. This file is append-only in spirit: retain earlier entries and add a new section for each material release or fix.

## 2026-12-10 — Version 3.0 implementation

### Implemented

- Added eight-point polygon clipping for irregular crop boundaries. The polygon clip masks content outside the selected polygon and returns a tight rectangular canvas; it is distinct from four-point perspective correction.
- Added non-destructive per-page enhancement settings: automatic deskew, grayscale, adaptive black-and-white, denoising, local contrast enhancement, sharpening and light-background whitening.
- Added experimental parametric horizontal/vertical curvature correction for mild page bowing. It is explicitly not a full mesh-based book dewarping solution.
- Added rectangle-based page redaction. Redactions are burned into a rendered page image before export; pages with redactions are rasterised rather than copying the original PDF text/vector objects underneath.
- Added a safeguard in text extraction: pages containing redactions or pixel-level edits are OCR-processed from the visible rendering instead of reading original page text.
- Added searchable PDF output using Tesseract word boxes and an invisible PDF text layer through PyMuPDF.
- Added PDF/A-2b output through OCRmyPDF.
- Added text-only DOCX and TXT exports with OCR fallback for scanned pages. DOCX is explicitly labelled as text extraction, not layout-faithful reconstruction.
- Added PDF metadata fields (title, author, subject, keywords), per-page bookmarks and optional page numbering.
- Added export choices for 150/300/600 DPI, high/balanced/small image quality and PDF optimisation.
- Added OCR language-code input, for example `eng` or `eng+deu` (language traineddata must be installed).
- Added transactional temporary-file replacement for PDF and OCRmyPDF output.
- Added project persona, coding-agent instructions, Windows OCR installation guidance and this changelog.

### Tests executed

- `python -m py_compile universal_document_studio.py` — passed.
- `python test_document_processing.py` — passed for synthetic document-edge detection, perspective warp, polygon clipping, curvature correction, enhancement, redaction pixel burn-in and PyMuPDF invisible-text extraction.
- Tesseract 5.5.0 was available in the build environment.

### Not tested in this environment

- The PySide6 desktop GUI could not be launched because PySide6 is not installed and package installation was blocked by the environment's unavailable DNS/network. UI event handling, dialogs, drag-and-drop and actual Windows runtime therefore require manual verification on a Windows machine.
- OCRmyPDF and PDF/A conversion were not run because OCRmyPDF is not installed in the build environment.
- End-to-end searchable PDF generation through the full GUI export workflow was not run; the OCR text-layer primitive was smoke-tested separately.
- Windows LibreOffice import and the winget/uv installation script were not executed here.

### Known limitations

- The curvature correction is a low-order parametric bow adjustment, not 8–16-point mesh dewarping or book-page surface reconstruction.
- Eight-point mode performs polygon clipping, not an eight-point homography.
- Searchable OCR text placement should be checked on rotated, mixed-layout, multi-column and multilingual pages. Existing native text is retained, so image-only portions of mixed pages may not be OCRed.
- PDF/A output requires separately installed OCRmyPDF and Tesseract; archival users should independently validate conformance and receiving-body requirements.
- DOCX export extracts text into a new Word document and does not reconstruct original formatting, tables or layout faithfully.
- Redactions are rectangular and page-local. Users must inspect the exported PDF for residual copies elsewhere and verify the covered areas before sharing.
- Password-protected PDF support, workspace-wide full-text search, page-range splitting, a true manual mesh editor, robust automatic dewarping, and faithful DOCX/XLSX/PPTX reconstruction remain future work.

### Next actions

1. Install requirements on Windows 10/11 and run a complete GUI acceptance test.
2. Verify searchable text position using several known scanned samples and OCR languages.
3. Test redaction by attempting text extraction, copy/paste, object inspection and image extraction from exported PDFs.
4. Test PDF/A output with OCRmyPDF on representative samples and verify the result independently.
5. Refactor image/PDF operations into a dedicated processing module and add persistent project save/reopen support.
6. Implement true mesh-based page dewarping and workspace-wide search in a later release.


## 2026-12-10 — Version 3.0 follow-up: security, search and split export

This addendum records features implemented after the initial Version 3.0 log entry above. It supersedes the earlier future-work bullets for encrypted PDF import/export, workspace text search and one-PDF-per-page split export.

### Implemented

- Added password-protected PDF import. The user is prompted for the source PDF open password; it is retained only in the open session's page state and is excluded from dataclass representations and application logs.
- Added AES-256 user-password protection for standard PDF, searchable PDF and split-PDF exports. The export dialog enforces an 8-character minimum and requires confirmation; the password field is cleared from export settings after processing. PDF/A output does not offer encryption.
- Added workspace-wide case-insensitive substring search across loaded pages. Native PDF text is searched directly; scanned/image pages and pixel-edited pages use Tesseract OCR when installed. This is text search, not semantic search.
- Added split export that writes one PDF per page, with optional AES-256 protection. Custom page-range splitting is not implemented.
- Expanded export QA tests to cover native PDF preservation, OCR text-layer extraction, raster page creation, metadata, bookmarks, AES-256 encryption and source-text removal after redaction flattening.
- Updated the README to distinguish implemented features from future work and added the export test and packaging script to the project inventory.

### Tests executed

- `python -m py_compile universal_document_studio.py test_document_processing.py test_pdf_export.py` — passed.
- `python test_document_processing.py` — passed.
- `python test_pdf_export.py` — passed, including OCR text recognition with Tesseract 5.5.0 and AES-256 open-password verification.

### Not tested in this environment

- The PySide6 GUI was not launched. PySide6 is not installed in the build environment and the package index was unreachable, so Windows UI acceptance testing is still required.
- OCRmyPDF/PDF-A end-to-end execution was not tested because OCRmyPDF is not installed.
- Interactive password prompts, workspace search dialog behavior, split-folder naming/overwrite confirmation and Windows packaging were not GUI-tested.

### Known limitations

- The eight-point polygon operation is a polygon clip, not an eight-point perspective homography.
- Curvature correction is an experimental low-order parametric adjustment, not full mesh-based book-page dewarping.
- Workspace search uses case-insensitive substring matching; OCR accuracy and language availability depend on Tesseract traineddata.
- DOCX output is text extraction into a new document, not layout-faithful reconstruction. XLSX/PPTX reconstruction is not implemented.
- Redaction uses rectangular regions burned into rasterised page exports. Users must review every exported document and check for repeated or identifying information elsewhere.
- PDF/A requires external OCRmyPDF/Tesseract dependencies and independent conformance validation.

### Next actions

1. Install and launch the app on Windows 10/11 with the documented requirements.
2. Test encrypted source PDF import and AES-256 exports with representative PDFs and at least two PDF readers.
3. Run PDF/A output through OCRmyPDF and an independent PDF/A validator.
4. Exercise GUI interactions for crop handles, polygon handles, redaction selection, search results and export cancellation.
5. Implement a true calibrated mesh-based page dewarping engine and custom page-range splitting.


## 2026-12-10 — Version 3.0 follow-up: persistent project workspaces

### Implemented

- Added `.udsproj` project save and reopen actions, available from the File menu and toolbar, with Ctrl+S/Ctrl+O shortcuts.
- Added stable UUID page identifiers. Duplicating a page creates a new identifier; loading a project preserves saved identifiers and page order.
- Saved page-level rotation, four-point crop coordinates, polygon clip coordinates, enhancement options, experimental curvature settings and redaction rectangles.
- Added a sidecar asset directory for generated Office/TXT conversion PDFs that would otherwise be deleted when the application closes. Original PDF/image inputs remain external path references; missing inputs prompt the user to locate replacements.
- Project files intentionally exclude source-PDF passwords and export passwords. Encrypted sources prompt for their open password again when a project is reopened.
- Project JSON writes use a temporary file followed by atomic replacement.

### Tests executed

- `python -m py_compile universal_document_studio.py` — passed after project persistence changes.
- The existing image-processing and PDF-export test suites passed before this project-persistence addition. They do not launch or exercise the new Qt project dialogs.

### Not tested in this environment

- Project Save/Open UI, missing-source relocation prompts, encrypted-source reauthentication, sidecar asset portability and Ctrl+S/Ctrl+O behavior were not runtime-tested because PySide6 is unavailable in this environment.
- Project files created on Windows still require acceptance testing on Windows, especially with paths containing non-ASCII characters and source files on removable/network drives.

### Known limitations

- Original source files are referenced by absolute path rather than copied into the project. Keep the originals in place, or locate them when reopening if moved. Only generated temporary Office/TXT conversion PDFs are copied into the sidecar assets folder.
- Saving a project does not create an immutable audit trail and does not embed original source files.
- The current curvature correction remains parametric rather than mesh-based.

### Next actions

1. Exercise project save/reopen on Windows with PDFs, Office conversions, multipage images, redactions, and encrypted PDFs.
2. Add project schema migration tests before changing the project format.
3. Consider an explicit “collect source files into project folder” option for portable project handoff.


## 2026-12-10 — Verification update after project persistence

### Tests executed

- `python -m py_compile universal_document_studio.py test_document_processing.py test_pdf_export.py test_project_persistence.py` — passed.
- `python test_document_processing.py` — passed.
- `python test_pdf_export.py` — passed, including OCR text extraction, AES-256 encryption, one-page-per-PDF splitting and redaction flattening.
- `python test_project_persistence.py` — passed for stable page identifiers, copying generated temporary conversion files into the project sidecar assets directory, and retaining absolute references to original user files.

### Not tested

- Project Save/Open dialog interactions and `.udsproj` round-trip through the GUI remain untested because PySide6 is unavailable in this build environment. The headless test covers stable ID creation and source asset-reference behavior, not Qt dialogs or full project reopen.


## 2026-12-10 — Security hardening: transient export credentials

### Implemented

- Clear the export password and confirmation widgets immediately after reading accepted dialog settings.
- Defer storing export settings on the main window until the destination and required external tools have been validated.
- Clear the transient export password on file-dialog cancellation, overwrite cancellation, missing-tool exits and after processing.

### Tests executed

- `python -m py_compile universal_document_studio.py` — passed.

### Not tested

- GUI widget lifetime and cancellation paths require runtime verification with PySide6 on Windows. The credential lifecycle was reviewed in code but not interactively exercised in this environment.


## 2026-12-10 — Project asset portability fix

### Implemented

- Treat assets from the currently opened project's sidecar directory as managed generated assets. Saving or using Save As now carries those assets into the target project's sidecar rather than leaving an absolute reference to the previous project's sidecar.

### Tests executed

- `python -m py_compile universal_document_studio.py test_project_persistence.py` — passed.
- `python test_project_persistence.py` — passed for generated temp conversions, previously managed project assets, and external original-source references.

### Not tested

- Full Qt project Save/Open and Save As actions remain untested without PySide6.
