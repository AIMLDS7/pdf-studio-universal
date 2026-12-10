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

## 2026-12-10 — Version 3.1.0 engineering audit + production-hardening pass (Linux sandbox)

### Scope / intent
This session performed the requested "first task" production assessment and implemented the highest-risk production blockers that are feasible in this Linux sandbox (no Windows GUI runtime, no Windows SDK/WACK, no Partner Center access, no Tesseract binary installed).

### 1) Inventory (source bundle)
Files inspected:
- `universal_document_studio.py` (1941 lines) — monolithic PySide6 app containing UI, image/PDF/OCR/export logic, and project persistence.
- `test_document_processing.py` (61 lines) — AST-extracted smoke test for image processing + invisible-text layer.
- `test_pdf_export.py` (125 lines) — AST-extracted smoke test for PDF export/searchable/encryption/split/redaction.
- `test_project_persistence.py` (71 lines) — AST-extracted smoke test for project sidecar asset handling and stable IDs.
- `PERSONA.md`, `AGENTS.md`, `log.md`, `README.md`, `requirements_document_studio.txt`, `VERSION.txt`, `SHA256SUMS.txt`.

Observed implemented functionality (code-level):
- Import PDF/image/Office/TXT (Office/TXT converted via LibreOffice/reportlab).
- Page reorder/rotate/duplicate/delete, thumbnail preview.
- 4-point perspective crop + auto-detect; 8-point polygon clip.
- Enhancements (deskew/grayscale/binarize/denoise/contrast/sharpen/whiten).
- Experimental curvature correction.
- Rectangular redactions burned into rendered pixels on export.
- PDF export with native-page preservation when no pixel edits; searchable OCR layer via Tesseract; PDF/A via OCRmyPDF subprocess; split PDF; JPG/PNG/TIFF; DOCX/TXT text extraction.
- AES-256 PDF password on standard/searchable/split exports.
- `.udsproj` save/open with sidecar assets for generated conversions; passwords not serialized.
- Workspace text search (native PDF text + OCR fallback).

### 2) Architecture evaluation (against requested production structure)
- **Original:** single 1941-line file mixing UI, processing, file IO, and persistence. Hard to test and package safely.
- **Gap:** no modular `core/ui/services` separation; no logging service; no settings persistence; no packaging/manifests/scripts; no CI; no licensing audit/SBOM; no security/privacy/terms docs; no background worker for export; no unsaved-change guard; no recent-projects/settings UI.
- **Decision:** modularize into `src/universal_document_studio/` package while preserving behavior and existing test intent. Kept a Windows-friendly launcher (`run_studio.py`). Did **not** blindly rewrite algorithms.

### 3) Missing/deficient items identified (initial)
- No MSIX manifest/assets/build scripts/CI.
- No formal dependency/licensing audit (PyMuPDF/Qt especially).
- No SECURITY.md, privacy policy, terms, third-party notices, SBOM.
- No structured logs / settings persistence.
- No export background worker (original used synchronous `processEvents()`).
- No dirty-state/recent-project UX.
- No pyproject.toml / clean requirements separation.
- Tests were AST-extraction hacks tied to monolith filename.
- No Windows runtime validation evidence.

### 4) Requirement-to-implementation matrix
Created `docs/requirement_matrix.md` mapping requested deliverables to status (Implemented/Tested/Blocked/Not tested).

### 5) Initial licensing & dependency risk assessment (RELEASE-CRITICAL)
- **PyMuPDF (`pymupdf`/`fitz`) = BLOCKER.** Dual licensed AGPL-3.0 or commercial. Current app uses it as core engine. Proprietary/Store distribution requires commercial Artifex license or replacement with permissive PDF stack.
- **PySide6/Qt = HIGH.** LGPL/commercial. Acceptable only with LGPL obligations (unmodified dynamic libs, notices, relinking considerations). MSIX implications must be validated.
- **opencv-python-headless = MEDIUM.** Apache-2.0 core but wheel bundles third-party components; release build must include wheel notices.
- **Pillow (HPND), numpy (BSD), pytesseract (Apache-2.0), python-docx (MIT), reportlab (BSD) = LOW/MEDIUM.** Include notices.
- **Tesseract (Apache-2.0) / OCRmyPDF (MPL-2.0) / LibreOffice (MPL/LGPL) = external tools, not bundled.** Good for licensing/risk if not bundled.
- **Ghostscript = AGPL/commercial.** Do not bundle.
Full details: `docs/licensing_audit.md`, `THIRD_PARTY_NOTICES.md`, `docs/sbom-python.json`.

### 6) Packaging blockers
- No Windows machine/SDK in this environment: cannot build/sign MSIX, cannot run WACK, cannot validate Desktop Bridge behavior.
- Partner Center identity/publisher values unknown (placeholders required).
- PyMuPDF license unresolved.
- PyInstaller build not executed here.
- External tool dependencies (LibreOffice/Tesseract/OCRmyPDF) cannot be bundled safely under current licenses; app must remain graceful when missing.
- File association / app identity / runFullTrust behavior untested inside MSIX.

### 7) Features requiring Windows runtime validation
- PySide6 GUI launch, dialogs, drag/drop, DPI scaling, keyboard nav.
- File Explorer open/save dialogs and .udsproj association.
- LibreOffice Office import on Windows paths.
- Tesseract OCR + OCRmyPDF/PDF-A end-to-end.
- Large PDF performance/memory.
- Printing/system integration (not implemented).
- MSIX install/uninstall/upgrade and data path behavior under `%LOCALAPPDATA%`.
- WACK certification.

### 8) Production engineering backlog (prioritised)
P0 (release blockers):
- Resolve PyMuPDF licensing (commercial license or replace with pypdfium2+pypdf/pikepdf stack).
- Windows runtime GUI validation + bug fixes.
- Build MSIX on Windows, run WACK, fix failures.
- Regenerate notices/SBOM from real Windows build.

P1:
- Add autosave/crash recovery for project workspaces.
- Move search to background worker; add cancellable import worker.
- Add custom page-range split.
- Improve accessibility (labels, tab order, screen-reader names, high-contrast testing).
- Add Windows integration tests (pytest-qt / smoke UI automation).

P2:
- True mesh dewarp (not parametric).
- Better OCR placement for mixed-layout pages.
- Optional telemetry/crash reporting (opt-in, privacy-reviewed).
- Localization.

### 9) Implemented in this session

**Architecture / code:**
- Created modular package: `src/universal_document_studio/` (`core/`, `ui/`, `services/`, `config.py`, `application.py`, `main.py`).
- Core modules: `image_engine.py`, `rendering.py`, `pdf_engine.py`, `ocr_engine.py`, `export_engine.py`, `redaction_engine.py`, `page_model.py`.
- Services: `logging_service.py` (rotating local log, no secrets), `settings_service.py`, `project_service.py` (validated schema, atomic writes), `file_service.py` (safe LibreOffice conversion, text-to-PDF).
- UI: refactored `main_window.py` to use core/services; added `document_viewer.py`, `export_dialog.py`, `dialogs.py`, `settings_dialog.py`, `crop_editor.py`, `page_thumbnail.py`.
- Added background export worker (`QThread` + signals) for PDF/searchable/PDF-A/split/image/TIFF/text exports.
- Added unsaved-changes guard, New workspace, recent projects, Settings dialog, About dialog, logs/data folder shortcuts, CLI file argument opening.
- Added safer PDF open/index guards in rendering (`render_raw_page` checks page/frame bounds).
- Added redaction validation helper and improved crop/polygon validation.
- Added backward-compatible launcher `run_studio.py` and package entry point.

**Tests (updated/added):**
- Updated smoke tests to import from modular package: `test_document_processing.py`, `test_pdf_export.py`, `test_project_persistence.py`.
- Added pytest suite: `tests/unit/test_image_engine.py`, `tests/unit/test_project_service.py`, `tests/unit/test_crop_validation.py`, `tests/unit/test_file_and_export.py`, `tests/unit/test_settings_and_model.py`, `tests/security/test_redaction_security.py`.
- Made OCR-dependent smoke assertion skip when Tesseract binary is unavailable.

**Packaging / release docs:**
- Added `pyproject.toml`, `requirements.txt`, `requirements-dev.txt`, `requirements-lock.txt` (best-effort; regenerate on Windows).
- Added MSIX template `packaging/msix/AppxManifest.xml` and placeholder assets.
- Added Windows scripts: `packaging/windows/build.ps1`, `package-msix.ps1`, `test-package.ps1`.
- Added GitHub Actions workflow `.github/workflows/windows-release.yml`.
- Added docs: `architecture.md`, `installation.md`, `privacy_policy.md`, `terms.md`, `licensing_audit.md`, `release_checklist.md`, `requirement_matrix.md`, `sbom-python.json`.
- Added `SECURITY.md`, `THIRD_PARTY_NOTICES.md`, `LICENSE`, `CHANGELOG.md`.
- Updated `README.md`, `PERSONA.md`, `AGENTS.md`.

### 10) Tests executed (this environment)
Environment: Linux sandbox (PUID 1000), Python 3.13.12, PyMuPDF/pymupdf 1.26.x installed, OpenCV/Pillow/numpy/reportlab/python-docx/pytest installed. **No Tesseract binary**, **no PySide6 GUI runtime used**, **no Windows SDK/WACK**.

Commands/results:
- `python -m pip install --quiet pymupdf opencv-python-headless pillow pytesseract numpy reportlab python-docx pytest` — passed.
- `python -m py_compile universal_document_studio.py` equivalent launcher / compile checks: `python -m py_compile run_studio.py` and compiled all `src/universal_document_studio/*.py` — **passed**.
- `PYTHONPATH=src python -m pytest -q tests` — **36 passed, 0 failed**.
- `python test_document_processing.py` — **passed** (Tesseract version unavailable in env; test handled gracefully).
- `python test_pdf_export.py` — **passed**; searchable OCR assertion **skipped** because Tesseract binary not installed. Native preservation, metadata/bookmarks, AES-256 encryption, split PDF, and redaction flattening assertions passed.
- `python test_project_persistence.py` — **passed**.

### 11) Not tested / blocked
- PySide6 GUI was **not launched** (no GUI session / PySide6 runtime not exercised here).
- Windows 10/11 runtime behavior, File Explorer dialogs, drag/drop, DPI scaling, accessibility tools — **not tested**.
- LibreOffice import end-to-end — **not tested**.
- OCRmyPDF/PDF-A end-to-end — **not tested** (ocrmypdf not installed).
- Tesseract OCR end-to-end — **not tested** (tesseract binary not installed).
- MSIX build/sign/install/uninstall/WACK — **not tested/blocked** (no Windows SDK).
- Microsoft Partner Center registration/submission — **blocked** (requires user account/identity action).

### 12) Known limitations / risks
- PyMuPDF AGPL licensing remains an unresolved commercial-distribution blocker.
- Export worker runs core rendering in a thread (safe for PIL/cv2/fitz) but GUI integration has not been runtime-validated on Windows.
- Search remains synchronous with `processEvents()`.
- No autosave/crash recovery.
- No custom page-range split.
- Curvature correction remains parametric/experimental.
- DOCX export remains text-only.
- `requirements-lock.txt` is best-effort and must be regenerated on Windows build machine.
- Store screenshots/assets are placeholders/plan only; no real Windows screenshots captured.

### 13) Next actions
1. Run full GUI acceptance test on Windows 11 x64 (import/crop/redact/OCR/export/project/reopen).
2. Resolve PyMuPDF licensing (purchase commercial license or plan migration to permissive PDF stack).
3. Build with PyInstaller on Windows and smoke-test the frozen exe.
4. Create real Partner Center identity values and update AppxManifest.xml.
5. Package MSIX, sign for local test, run WACK, fix issues.
6. Install Tesseract/OCRmyPDF/LibreOffice on Windows test VM and validate optional-tool workflows.
7. Add autosave/crash recovery and move search to worker.
8. Regenerate third-party notices/SBOM from the release build.

## 2026-12-10 — Version 3.1.1 follow-up: P0 PyMuPDF licensing blocker resolved in source

### Implemented
- Replaced PyMuPDF (`fitz`/`pymupdf`, AGPL/commercial) with a permissive PDF stack:
  - `pypdfium2` (Apache-2.0/BSD-3-Clause) for PDF rendering and text extraction.
  - `pypdf` (BSD-3-Clause) for PDF assembly/copy/split/metadata/bookmarks/encryption.
  - `cryptography` (Apache-2.0/BSD) for AES-256 encryption support in pypdf.
  - `reportlab` overlays for image pages and invisible OCR text layers.
- Removed all `fitz`/`pymupdf` imports from `src/` and `tests/`.
- Updated `pdf_engine.py`, `rendering.py`, `ocr_engine.py`, `export_engine.py`, `ui/main_window.py`.
- Updated dependencies (`pyproject.toml`, `requirements*.txt`), SBOM, licensing audit, THIRD_PARTY_NOTICES, LICENSE, README, privacy policy (md/html), build script hidden imports.
- Created hostable privacy policy HTML (`docs/privacy_policy.html`).
- Created Notion tracking page for critical release actions: https://www.notion.so/Universal-Document-Studio-Critical-Release-Actions-P0-P1-4320c06130fb81c495cff86fc649dcc8

### Tests executed
- `python -m py_compile` on all `src` modules and `run_studio.py` — PASS.
- `PYTHONPATH=src python -m pytest -q` — **36 passed, 0 failed**.
- `python test_document_processing.py` — PASS (Tesseract binary unavailable in env).
- `python test_pdf_export.py` — PASS (OCR assertion skipped: no Tesseract binary). Native preservation, metadata/bookmarks, AES-256 encryption, split PDF, redaction flattening passed.
- `python test_project_persistence.py` — PASS.

### Not tested / blocked (still external)
- Windows 11 GUI runtime acceptance (not run).
- PyInstaller frozen build / clean-VM smoke test (not run).
- MSIX packaging/signing/WACK (not run; no Windows SDK).
- Partner Center account/name/identity/listing submission (user action required).
- Public hosting of privacy policy URL (user action required; HTML prepared).
- Real-world PDF compatibility validation for the new pypdfium2/pypdf backend (complex scans, malformed PDFs, mixed encodings, large docs) on Windows.

### Known limitations
- New PDF backend is source-validated by automated tests but not field-validated on Windows with diverse real documents.
- OCR invisible-text overlay coordinate mapping should be visually validated on rotated/mixed-layout pages.
- PySide6 LGPL compliance artifacts must be packaged in the Windows release.
- Search remains synchronous.
- No autosave/crash recovery.

### Next actions
1. Run Windows 11 GUI acceptance test matrix (see docs/release_checklist.md).
2. Build frozen exe on Windows (`packaging/windows/build.ps1`) and smoke-test on clean VM.
3. Set real Partner Center identity in AppxManifest.xml, package MSIX, run WACK.
4. Regenerate third-party notices/SBOM from Windows build venv (`pip-licenses`) and run `pip-audit`.
5. Publish privacy policy HTML at a public URL and complete Store listing.
6. Add autosave/crash recovery and move search to background worker.

## 2026-12-10 — Senior audit fix: transactional non-PDF exports

### Implemented
- Corrected a reliability gap in image, multipage TIFF, TXT, and DOCX export: each now writes to a same-directory temporary file and atomically replaces the destination only after the complete output is written.
- Failed non-PDF exports clean up their temporary file and leave an existing destination untouched.
- Added unit assertions that successful PNG, TIFF, TXT, and DOCX exports do not leave temporary export artifacts.
- Updated the README security/privacy statement to accurately cover transactional writes for every supported export format.

### Tests executed
- `python -m py_compile` on the changed exporter and its test module — passed.
- `python test_document_processing.py` — passed.
- `python test_project_persistence.py` — passed.
- `python test_pdf_export.py` completed PDF generation and encryption/redaction checks but could not complete its rendered-pixel assertion because the active Python environment lacks required `pypdfium2`.
- `PYTHONPATH=src python -m pytest -q` could not run because the active Python environment lacks the development dependency `pytest`.

### Not tested
- The PySide6 GUI was not launched or interacted with on Windows in this environment.
- The complete pytest suite and pypdfium2-backed rendered PDF checks require installing the project's runtime/development dependencies.

## 2026-12-10 — Verification update: transactional export fix

### Tests executed
- Installed the declared `pypdfium2` runtime dependency and `pytest` development dependency into the active test environment.
- `python -m py_compile run_studio.py` plus all package modules and the changed test module — passed.
- `PYTHONPATH=src python -m pytest -q` — **36 passed**. One upstream pytest-plugin deprecation warning was emitted by `anyio`; it is not project code.
- `python test_document_processing.py` — passed. Tesseract remains unavailable, so its reported version is unavailable.
- `python test_pdf_export.py` — passed. The searchable-PDF OCR assertion was skipped because Tesseract is not installed; native preservation, rendered-redaction, metadata, bookmarks, AES-256 encryption, and split-export checks passed.
- `python test_project_persistence.py` — passed.
- Confirmed `PySide6` imports successfully. The Windows GUI was not launched or interactively exercised because this was a core-export change; GUI acceptance remains required before release.

### Remaining environment limitations
- Tesseract, OCRmyPDF, LibreOffice, MSIX packaging/WACK, and interactive Windows GUI acceptance were not run in this session.

## 2026-12-10 — Microsoft Store identity configured

### Implemented
- Replaced the MSIX manifest's placeholder identity values with the assigned Microsoft Partner Center package identity for the reserved product: package name `DarshitkumarGohel.PDFStudioUniversal`, publisher `CN=75301FE6-AEC5-4F6E-B21D-187944451EED`, and publisher display name `Darshitkumar Gohel`.
- The Store ID, package family name, and package SID shown in Partner Center were intentionally not added to the manifest because they are not manifest identity fields.

### Not tested
- The package has not yet been built, installed, or WACK-validated on Windows. The remaining Store submission checklist is unchanged.

## 2026-12-10 · Store submission preparation

### Implemented
- Product renamed to "PDF Studio Universal" (manifest DisplayName, app UI, docs, listing) to match the reserved Partner Center name. The Python package name, exe name, user data folder and `.udsproj` format are unchanged, so nothing breaks for existing projects.
- Final icon generated by `scripts/make_icons.py`; MSIX assets replaced; `packaging/windows/app.ico` passed to PyInstaller.
- Manifest template comment removed, MaxVersionTested raised to 10.0.26100.0.
- Privacy policy and terms filled with publisher Darshitkumar Gohel and support er.darshit7@gmail.com.
- Ready-to-paste Store listing in `store/listing/store_listing.md`, including certification notes and IARC answers.
- GitHub Pages support and privacy pages in `store/github-pages/pdf-studio-universal/`.
- Workflow `build-windows` job now: PyInstaller build, 20 s startup smoke test, unsigned Store MSIX, self-signed test MSIX with .cer, WACK (non-blocking), artifacts uploaded.
- `scripts/collect_licenses.py` copies third-party license texts (incl. PySide6 LGPL) into the build.
- Added `.gitignore`.

### Tests executed
- `PYTHONPATH=src pytest -q`: 37 passed (Linux, offscreen Qt).
- `test_project_persistence.py` and `test_pdf_export.py`: passed.
- Manifest XML and workflow YAML parse cleanly.

### Not tested
- Windows build, MSIX packaging and WACK have not run yet; they run on the first GitHub Actions push.
- GUI was not launched on Windows. Screenshots still to be captured from the installed test MSIX.
