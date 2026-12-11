# Release Checklist

## Pre-release (engineering)

- [ ] Run `python -m py_compile` on all source files.
- [ ] Run `pytest -q` (all unit/integration/security tests pass).
- [ ] Run smoke tests (`test_document_processing.py`, `test_pdf_export.py`, `test_project_persistence.py`).
- [ ] Run `pip-audit` / dependency vulnerability scan.
- [ ] Verify no secrets/passwords in logs, project files, or settings.
- [ ] Verify redaction: exported PDF text extraction does not contain redacted tokens.
- [ ] Confirm version numbers match (`config.py`, `pyproject.toml`, manifest, README, CHANGELOG).
- [ ] Update CHANGELOG.md and log.md.
- [ ] Regenerate THIRD_PARTY_NOTICES.md from the exact build environment.
- [ ] Regenerate SBOM from the exact build environment.
- [x] Resolve PyMuPDF licensing blocker (replaced with permissive pypdfium2/pypdf/cryptography stack in v3.1.1; validate on Windows).

## Windows validation (required before claiming release-ready)

- [ ] Build on clean Windows 11 x64 VM (no dev tools preinstalled).
- [ ] Install/run the packaged app.
- [ ] Test import: PDF, DOCX, PPTX, XLSX, PNG, JPG, TIFF, TXT.
- [ ] Test drag-and-drop import.
- [ ] Test perspective crop, auto-detect, polygon crop, enhancement, curvature, redaction.
- [ ] Test export: PDF, searchable PDF, PDF/A, split PDF, JPG, PNG, TIFF, DOCX text, TXT.
- [ ] Test encrypted PDF open and encrypted PDF export.
- [ ] Test project save/open/reopen including missing-source prompt.
- [ ] Test large PDF (100+ pages) for responsiveness and memory.
- [ ] Test cancel during import/export.
- [ ] Test offline mode.
- [ ] Test on Windows with no Python installed (packaged build).
- [ ] Run Windows App Certification Kit (WACK) and fix failures.
- [ ] Test MSIX install/uninstall/upgrade.

## Microsoft Store submission

- [ ] Register/verify Partner Center account.
- [ ] Reserve app name.
- [ ] Confirm publisher identity matches manifest.
- [ ] Update `AppxManifest.xml` with real Identity/Publisher/DisplayName.
- [ ] Create Store listing assets (icon, screenshots, descriptions).
- [ ] Publish privacy policy at public URL (host `docs/privacy_policy.html`).
- [ ] Publish support URL/email.
- [ ] Complete age rating questionnaire honestly.
- [ ] Configure pricing/markets.
- [ ] Upload MSIX.
- [ ] Review certification report and resolve issues.
