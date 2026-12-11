<#
Run basic package validation (WACK must be run separately on Windows).
#>
[CmdletBinding()]
param(
    [string]$Package = "dist\UniversalDocumentStudio.msix"
)

$ErrorActionPreference = "Stop"

if (-not (Test-Path $Package)) { throw "Package not found: $Package" }

Write-Host "==> Package exists: $Package" -ForegroundColor Cyan
Get-Item $Package | Select-Object FullName, Length, LastWriteTime

Write-Host ""
Write-Host "Manual validation required on Windows:" -ForegroundColor Yellow
Write-Host "  1. Install the MSIX on a clean Windows 11 VM."
Write-Host "  2. Run Windows App Certification Kit (WACK)."
Write-Host "  3. Launch app, import PDF/image/Office files, export PDF."
Write-Host "  4. Confirm no network access is required for core flows."
Write-Host "  5. Uninstall and confirm clean removal."
Write-Host ""
Write-Host "WACK (example):" -ForegroundColor Cyan
Write-Host "  & 'C:\Program Files (x86)\Windows Kits\10\App Certification Kit\appcert.exe' reset"
Write-Host "  & 'C:\Program Files (x86)\Windows Kits\10\App Certification Kit\appcert.exe' test -appxpackagepath '$Package' -reportoutputpath 'dist\wack-report.xml'"
