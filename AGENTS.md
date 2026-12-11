# Maintainer and Coding-Agent Instructions

Before making changes, read `PERSONA.md` and `log.md`.

## Required rules

- Treat `PERSONA.md` as the project's engineering and product-quality contract.
- Treat `log.md` as the chronological source of truth for implemented work and verification status.
- Preserve the offline-first and non-destructive design.
- Do not claim a capability is complete unless it exists in the code and has a relevant test or a documented manual verification step.
- For every material change, update `log.md`, the README, and any affected requirements/docs/scripts.
- Run syntax checks and the relevant tests. For UI changes, explicitly state whether the GUI was launched and interacted with on Windows.
- Never replace the changelog with a summary. Append a new dated entry to `log.md`.
- Keep limitations visible, especially around OCR accuracy, PDF/A validation, text reconstruction, curvature correction, redaction review, Windows runtime validation, and licensing.

## Architecture rules

- Core processing logic lives in `src/universal_document_studio/core/` and must not import Qt.
- UI code lives in `src/universal_document_studio/ui/`.
- Services (logging, settings, project persistence, file ops) live in `src/universal_document_studio/services/`.
- Prefer small, testable functions over large UI-coupled methods.

## Security & privacy rules

- Never log document contents or passwords.
- Never serialize passwords into `.udsproj` or settings.
- Never use `shell=True` for user-controlled paths.
- Use atomic writes for project and export files.
- Redaction must rasterize/burn pixels; never overlay-only.

## Release & packaging rules

- Do not produce or claim a Store-ready MSIX without Windows validation and WACK.
- Do not distribute commercially until the PyMuPDF licensing blocker is resolved (commercial license or engine replacement).
- Regenerate THIRD_PARTY_NOTICES.md and SBOM from the actual build environment before release.
- Update the manifest identity values only from Microsoft Partner Center.

## Testing minimum

- `python -m py_compile` on changed modules.
- `PYTHONPATH=src python -m pytest -q` (or equivalent).
- Run smoke tests: `test_document_processing.py`, `test_pdf_export.py`, `test_project_persistence.py`.
- State environment limitations (e.g., no Windows GUI, no Tesseract binary).
