# Architecture

## Overview

Universal Document Studio is a local-first Windows desktop document workstation.
The codebase is split into UI, core processing engines, and services.

```
src/universal_document_studio/
  main.py                # module entry point
  application.py         # QApplication bootstrap, logging, CLI arg handling
  config.py              # constants, paths, version, feature flags

  ui/
    main_window.py       # main window, menus, actions, import/export orchestration
    document_viewer.py   # QGraphicsView preview with crop/redaction overlays
    export_dialog.py     # export settings dialog
    dialogs.py           # enhancement/curve/search/about dialogs
    settings_dialog.py   # user preferences dialog
    crop_editor.py       # crop validation helpers
    page_thumbnail.py    # PIL->Qt thumbnail helpers

  core/
    page_model.py        # DocumentPage dataclass (non-destructive state)
    image_engine.py      # detect/warp/polygon/curve/enhance (pure functions)
    redaction_engine.py  # redaction validation + burn-in wrapper
    rendering.py         # render_raw_page/render_page pipeline
    pdf_engine.py        # PDF export, split, encryption, metadata, bookmarks
    ocr_engine.py        # Tesseract/OCRmyPDF discovery and OCR text layer
    export_engine.py     # image/TIFF/text extraction exports

  services/
    file_service.py      # LibreOffice conversion, text-to-PDF, safe file ops
    project_service.py   # .udsproj load/save, source reference management
    logging_service.py   # rotating local logs (no secrets)
    settings_service.py  # local JSON settings (no secrets)
```

## Design rules

- **UI is separate from processing.** Core modules do not import Qt.
- **Non-destructive edits.** Source files are never modified; transforms are stored in `DocumentPage`.
- **Background work.** Export runs in a `QThread` worker; UI shows progress/cancel.
- **No secrets in persistence.** Passwords are never serialized to project files or settings.
- **Atomic writes.** Project and PDF outputs use temp-file + replace.
- **Local-only.** No network calls for document processing.

## Data flow

1. Import: file -> (optional LibreOffice/text conversion) -> `DocumentPage` records.
2. Preview: `render_page()` applies rotation/crop/curve/polygon/enhancement/redaction.
3. Export: `pdf_engine` / `export_engine` produce output; redacted/edited pages are rasterized.
4. Project save: `project_service` writes `.udsproj` JSON + sidecar assets for generated temp conversions.

## Known architectural debts

- `ui/main_window.py` is still large and should be further split (import controller, export controller).
- Search is synchronous with `processEvents()` (should become a worker like export).
- No plugin system for import/export engines.
- PyMuPDF is a licensing blocker (see `docs/licensing_audit.md`).
- No automated GUI tests (Qt Test / Playwright-like desktop harness not set up).
