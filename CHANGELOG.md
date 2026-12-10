# Changelog

All notable user-visible changes to PDF Studio Universal are documented here.

## [3.1.1] - 2026-12-10 (first Microsoft Store submission)

### Store preparation
- Renamed the product to PDF Studio Universal to match the name reserved in Partner Center.
- Final app icon and MSIX tile set replace the generated placeholders; the exe now carries the icon.
- Privacy policy, terms and Store listing completed with publisher, support and URL details.
- GitHub Actions now builds the exe, smoke-tests it, packages the Store MSIX plus a self-signed test MSIX, and runs WACK.
- Third-party license texts are collected into the shipped app folder.


### Changed
- **Replaced PyMuPDF (AGPL/commercial) with a permissive PDF stack**: pypdfium2 (rendering/text extraction) + pypdf (merge/split/encrypt/metadata/bookmarks) + cryptography (AES) + reportlab overlays.
- Removed all `fitz`/`pymupdf` imports from application source and tests.
- Updated packaging/build scripts, requirements, SBOM, licensing audit, and third-party notices.

### Security / licensing
- Resolves the P0 commercial-distribution blocker caused by PyMuPDF AGPL licensing (source-level resolution; Windows runtime validation still required).

### Tests
- `PYTHONPATH=src python -m pytest -q` — 36 passed.
- Smoke tests passed (PDF export/searchable-skip/encryption/split/redaction, image processing, project persistence).

## [3.1.0] - 2026-12-10 (engineering release, not Store-published)

### Added
- Modular codebase structure (`src/universal_document_studio/` with core/ui/services packages).
- Rotating local logging service (no document contents or passwords logged).
- Local settings persistence (recent projects, default export options).
- Unsaved-changes prompts when closing/opening/creating a workspace.
- Recent projects menu and "New workspace" action.
- Background export worker to keep the UI responsive during exports.
- Export of images and TIFF through the core export engine.
- Project schema validation and safer source-path handling.
- Security, privacy, licensing audit, SBOM, and Store-submission documentation.
- MSIX manifest template and Windows packaging/build scripts.
- GitHub Actions workflow for Windows test/build.

### Changed
- Export and rendering logic moved into testable core modules.
- Project save/load uses service-layer validation and atomic writes.
- OCR/Tesseract/OCRmyPDF discovery hardened with clearer error messages.

### Security
- Confirmed project files do not serialize passwords.
- Added redaction security test (exported text must not contain redacted source token).
- Documented PyMuPDF AGPL licensing blocker for commercial distribution.

### Known limitations
- Windows GUI runtime not tested in this environment.
- MSIX not built or WACK-validated in this environment.
- PyMuPDF AGPL/commercial licensing must be resolved before commercial distribution.
- Search is still synchronous (export uses background worker).
- No crash-recovery autosave yet.
- No custom page-range split UI.
- Curvature correction is experimental (not mesh dewarp).
- DOCX export is text extraction only.

## [3.0.0] - 2026-12-10

### Added
- Initial Version 3.0 workspace: import, preview, reorder, rotate, crop, polygon clip, enhancement, curvature correction, redaction, OCR/searchable PDF, PDF/A hook, export formats, encrypted PDF import/export, search, split PDF, project save/open.
- Smoke tests for image processing, PDF export, and project persistence.
