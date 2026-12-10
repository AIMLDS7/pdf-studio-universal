<#
Package the PyInstaller output as an MSIX.

Prerequisites:
  - Windows SDK installed (makeappx.exe, signtool.exe)
  - A built dist\UniversalDocumentStudio folder (run build.ps1 first)
  - Updated packaging\msix\AppxManifest.xml with real Partner Center identity
  - Visual assets in packaging\msix\Assets\
  - A signing certificate for local testing (Store submission uses Microsoft signing)

Used by .github/workflows/windows-release.yml. Without -CertThumbprint the output is
unsigned, which is what Partner Center expects (Microsoft signs Store packages).
#>
[CmdletBinding()]
param(
    [string]$BuildDir = "dist\UniversalDocumentStudio",
    [string]$Manifest = "packaging\msix\AppxManifest.xml",
    [string]$Output = "dist\UniversalDocumentStudio.msix",
    [string]$CertThumbprint = ""  # For local test signing only
)

$ErrorActionPreference = "Stop"
$Root = Resolve-Path (Join-Path $PSScriptRoot "..\..")
Set-Location $Root

if (-not (Test-Path $BuildDir)) { throw "Build dir not found: $BuildDir. Run build.ps1 first." }
if (-not (Test-Path $Manifest)) { throw "Manifest not found: $Manifest" }

# Prepare staging
$Stage = "build\msix_stage"
if (Test-Path $Stage) { Remove-Item -Recurse -Force $Stage }
New-Item -ItemType Directory -Force -Path $Stage | Out-Null
New-Item -ItemType Directory -Force -Path "$Stage\Assets" | Out-Null

# Copy app
Copy-Item -Recurse -Force $BuildDir "$Stage\UniversalDocumentStudio"

# Copy manifest and assets
Copy-Item -Force $Manifest "$Stage\AppxManifest.xml"
if (Test-Path "packaging\msix\Assets") {
    Copy-Item -Recurse -Force "packaging\msix\Assets\*" "$Stage\Assets\"
}

# Stop early on file names that MSIX reserves
$Reserved = Get-ChildItem -Recurse -File $Stage | Where-Object { $_.Name -in @("[Content_Types].xml", "AppxBlockMap.xml", "AppxSignature.p7x") -and $_.DirectoryName -ne (Resolve-Path $Stage).Path }
if ($Reserved) { throw "Reserved MSIX file names found in payload: $($Reserved.FullName -join ', ')" }

# Make sure the output folder exists
$OutDir = Split-Path -Parent $Output
if ($OutDir -and -not (Test-Path $OutDir)) { New-Item -ItemType Directory -Force -Path $OutDir | Out-Null }

# Find makeappx
$MakeAppx = Get-ChildItem "C:\Program Files (x86)\Windows Kits\10\bin\*\x64\makeappx.exe" -ErrorAction SilentlyContinue |
    Sort-Object FullName -Descending | Select-Object -First 1 -ExpandProperty FullName
if (-not $MakeAppx) { throw "makeappx.exe not found. Install Windows SDK." }

Write-Host "==> Packing MSIX with $MakeAppx" -ForegroundColor Cyan
& $MakeAppx pack /d $Stage /p $Output /o
if ($LASTEXITCODE -ne 0) { throw "makeappx failed." }

if ($CertThumbprint) {
    $SignTool = Get-ChildItem "C:\Program Files (x86)\Windows Kits\10\bin\*\x64\signtool.exe" -ErrorAction SilentlyContinue |
        Sort-Object FullName -Descending | Select-Object -First 1 -ExpandProperty FullName
    if (-not $SignTool) { throw "signtool.exe not found." }
    & $SignTool sign /fd SHA256 /sha1 $CertThumbprint $Output
    if ($LASTEXITCODE -ne 0) { throw "signtool failed." }
}

Write-Host "==> MSIX created: $Output" -ForegroundColor Green
Write-Host "Validate with: packaging\windows\test-package.ps1 -Package $Output" -ForegroundColor Yellow
