<# 
Build PDF Studio Universal for Windows (PyInstaller).
Run from the repository root in an elevated or normal PowerShell session.

Prerequisites:
  - Python 3.11+ x64
  - pip install -r requirements-dev.txt
  - Windows 10/11
#>
[CmdletBinding()]
param(
    [string]$Python = "python",
    [string]$Configuration = "Release"
)

$ErrorActionPreference = "Stop"
$Root = Resolve-Path (Join-Path $PSScriptRoot "..\..")
Set-Location $Root

Write-Host "==> Building PDF Studio Universal" -ForegroundColor Cyan

# Clean
if (Test-Path "build") { Remove-Item -Recurse -Force "build" }
if (Test-Path "dist") { Remove-Item -Recurse -Force "dist" }

# Verify
& $Python -m pip install --upgrade pip
& $Python -m pip install -r requirements-dev.txt
& $Python -m pip install pyinstaller

# Tests before build
$env:PYTHONPATH = "src"
& $Python -m pytest -q
if ($LASTEXITCODE -ne 0) { throw "Tests failed. Aborting build." }

# Build
# --noconsole for GUI app; --onedir is more reliable for MSIX than onefile.
& $Python -m PyInstaller `
    --noconfirm `
    --clean `
    --name "UniversalDocumentStudio" `
    --noconsole `
    --icon "packaging\windows\app.ico" `
    --onedir `
    --paths "src" `
    --collect-submodules "universal_document_studio" `
    --hidden-import "pytesseract" `
    --hidden-import "reportlab" `
    --hidden-import "docx" `
    --hidden-import "pypdf" `
    --hidden-import "pypdfium2" `
    --hidden-import "cryptography" `
    --add-data "README.md;." `
    --add-data "LICENSE;." `
    --add-data "THIRD_PARTY_NOTICES.md;." `
    --add-data "docs\privacy_policy.md;docs" `
    "run_studio.py"

if ($LASTEXITCODE -ne 0) { throw "PyInstaller build failed." }

# python-docx ships an unpacked copy of its Word template that contains a file named
# [Content_Types].xml. That name is reserved inside MSIX packages and makes makeappx fail.
# The app only uses templates\default.docx, so the unpacked folder is removed.
$DocxUnpacked = "dist\UniversalDocumentStudio\_internal\docx\templates\default-docx-template"
if (Test-Path $DocxUnpacked) { Remove-Item -Recurse -Force $DocxUnpacked }

# Ship third-party license texts (LGPL for PySide6/Qt and the rest) inside the app folder
& $Python scripts\collect_licenses.py "dist\UniversalDocumentStudio\licenses"
if ($LASTEXITCODE -ne 0) { throw "License collection failed." }

Write-Host "==> Build output: dist\UniversalDocumentStudio" -ForegroundColor Green
Write-Host "NOTE: Test the built exe on a clean Windows VM before packaging." -ForegroundColor Yellow
