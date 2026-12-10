# Requirement-to-Implementation Matrix (v3.1.0 audit)

Legend: **Implemented** = present in code; **Tested** = automated or manual evidence exists; **Blocked** = cannot complete in this environment / requires external decision.

| Requirement | Status | Evidence / Notes |
|---|---|---|
| Inspect existing project & inventory | Implemented/Tested (analysis) | See `log.md` 2026-12-10 v3.1.0 entry |
| Modular architecture (ui/core/services) | Implemented | `src/universal_document_studio/` package created |
| Existing tests still pass | Tested (Linux) | `pytest -q` (36 passed), smoke tests passed |
| Image processing (detect/warp/polygon/curve/enhance/redact) | Implemented/Tested | `test_document_processing.py`, unit tests |
| PDF export (standard/searchable/split/encrypted/bookmarks) | Implemented/Tested (Linux) | `test_pdf_export.py`; searchable OCR skipped in env without Tesseract binary |
| Project save/load (.udsproj) | Implemented/Tested | `test_project_persistence.py`, unit tests |
| Password not stored in projects/logs | Implemented/Tested | unit test + code review; no password serialization |
| Redaction removes underlying text (rasterize) | Implemented/Tested | security test confirms token absent |
| Background worker for export | Implemented / Not runtime-tested | `ExportWorker` + QThread in main_window; no GUI runtime test |
| Settings persistence | Implemented | `services/settings_service.py` |
| Logging service (rotating, no secrets) | Implemented | `services/logging_service.py` |
| Unsaved-changes prompt | Implemented / Not runtime-tested | main_window close/open/new guards |
| Recent projects menu | Implemented / Not runtime-tested | settings + menu |
| CLI open file/project argument | Implemented / Not runtime-tested | `application.py` |
| PySide6 GUI runtime on Windows | **NOT TESTED** | No Windows/PySide6 runtime in this environment |
| Windows File Explorer dialogs | Implemented (Qt) / Not runtime-tested | QFileDialog used |
| Drag-and-drop import | Implemented / Not runtime-tested | dragEnterEvent/dropEvent |
| File associations (.udsproj) | Partially implemented | manifest declares extension; Windows registration not tested |
| MSIX manifest | Implemented (template) | `packaging/msix/AppxManifest.xml` (placeholders for Partner Center identity) |
| MSIX build scripts | Implemented (scripts only) | `packaging/windows/*.ps1`; not executed (no Windows SDK here) |
| WACK validation | **BLOCKED** | Requires Windows |
| PyInstaller build | Scripted / Not executed | build.ps1 provided |
| GitHub Actions Windows build | Implemented (workflow) | `.github/workflows/windows-release.yml`; not executed |
| Licensing audit | Implemented | `docs/licensing_audit.md` - **PyMuPDF AGPL blocker resolved in source (v3.1.1); Windows validation pending** |
| THIRD_PARTY_NOTICES | Implemented (starter) | must be regenerated from release build |
| SBOM | Implemented (source-level) | `docs/sbom-python.json` |
| SECURITY.md | Implemented | `SECURITY.md` |
| Privacy policy | Implemented (draft) | `docs/privacy_policy.md` - needs publisher contact/URL |
| Terms | Implemented (draft) | `docs/terms.md` |
| Store listing copy/assets | Partially implemented | `store/listing/` text; screenshots are plan-only (no real screenshots) |
| Microsoft Partner Center registration | **BLOCKED** | Requires user action / identity verification |
| Code signing | **BLOCKED** | Requires certificate / Store signing |
| OCRmyPDF/PDF-A end-to-end on Windows | **NOT TESTED** | no ocrmypdf installed in env |
| LibreOffice import on Windows | **NOT TESTED** | no Windows/LibreOffice runtime test here |
| Accessibility (screen reader / keyboard nav) | Partially implemented | keyboard shortcuts/menu labels exist; no accessibility audit |
| Crash recovery / autosave | **Not implemented** | backlog item |
| Custom page range split | **Not implemented** | known limitation |
| True mesh dewarp | **Not implemented** | known limitation |
| Faithful DOCX/XLSX/PPTX reconstruction | **Not implemented** | known limitation |
| i18n/translations | **Not implemented** | resources/translations placeholder only |
