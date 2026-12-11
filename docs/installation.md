# Installation & Build (Windows)

## End-user install (planned Microsoft Store)

The intended end-user distribution is a Microsoft Store MSIX package.
This is **not yet published**. See `docs/release_checklist.md` and `log.md` for status.

## Developer setup (Windows 10/11 x64)

### Prerequisites

- Windows 10/11 64-bit
- Python 3.11+ (64-bit) recommended
- Git
- Optional: LibreOffice (for Office import)
- Optional: Tesseract OCR (for searchable PDF / OCR)
- Optional: OCRmyPDF + Ghostscript (for PDF/A)

### Install Python dependencies

```powershell
py -3.11 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install -r requirements-dev.txt
```

### Run from source

```powershell
$env:PYTHONPATH = "src"
python -m universal_document_studio
# or
python run_studio.py
```

### Run tests

```powershell
$env:PYTHONPATH = "src"
python -m pytest -q
python test_document_processing.py
python test_pdf_export.py
python test_project_persistence.py
```

### Optional external tools

Install Tesseract:
```powershell
winget install -e --id tesseract-ocr.tesseract
```

Install uv and OCRmyPDF (for PDF/A):
```powershell
winget install -e --id astral-sh.uv
uv tool install ocrmypdf
```

Install Ghostscript from the official installer if required by your OCRmyPDF workflow.

Install LibreOffice:
```powershell
winget install -e --id TheDocumentFoundation.LibreOffice
```

## Build (Windows)

See `packaging/windows/build.ps1` for the PyInstaller build and `packaging/windows/package-msix.ps1`
for MSIX packaging.

> **Note:** MSIX packaging requires Windows tooling (makeappx.exe / MSIX Packaging Tool / Windows SDK).
> The build scripts are provided for Windows execution and have not been validated in this Linux
> development environment.

## MSIX packaging prerequisites

- Windows 10/11 SDK (for `makeappx.exe`, `signtool.exe`)
- PyInstaller build output
- A valid Package.appxmanifest with Partner Center identity values
- A code-signing certificate for local testing (Store signing is handled by Microsoft for Store submissions)

## Known installation limitations

- No MSIX has been produced or tested in this environment.
- No Windows App Certification Kit (WACK) run has been performed.
- The permissive PDF backend (pypdfium2/pypdf) has automated test coverage but needs real-world Windows validation with complex/encrypted/scanned PDFs.
