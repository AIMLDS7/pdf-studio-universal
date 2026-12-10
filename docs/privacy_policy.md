# PDF Studio Universal privacy policy

**Last updated:** 2026-12-10  
**Application:** PDF Studio Universal  
**Publisher:** Darshitkumar Gohel

## Summary

PDF Studio Universal is a local-first Windows desktop application for document
viewing, page organization, image correction, redaction, OCR, and export.
Your documents are processed on your device.

## Data processing

### Documents and files
- Documents, images, and files you open are processed **locally on your device**.
- The application does **not** automatically upload your documents, images, or
  exported files to any server.
- Original source files are **not modified** by the application.
- Exported files are saved only to locations you choose.

### Passwords
- PDF open passwords and export passwords are used only for the requested operation.
- Passwords are **not** written to project files, logs, or settings.
- Passwords may be held in memory during the active session for pages that require them.

### Project files
- `.udsproj` project files store page order, edit settings, crop/redaction coordinates,
  and references to source files.
- Project files do **not** store PDF passwords or export passwords.
- Project files may contain absolute paths to source files on your device.

### Logs and local data
- The app stores local settings and logs in your Windows user profile
  (`%LOCALAPPDATA%\UniversalDocumentStudio\`; for the Microsoft Store version, Windows keeps this inside the app's own package data folder, which is removed when you uninstall the app).
- Logs are intended for diagnostics and should not contain document contents or passwords.
- You can delete logs and settings by removing the app data folder.

## Data collection

The application itself does not include third-party advertising SDKs.

**Personal data collected by the app:** none by default.

**Telemetry / analytics:** none in the current desktop build unless explicitly added in a
future version and disclosed in an updated policy.

**Crash reports:** the app writes local diagnostic logs. It does not automatically send
crash reports to the publisher unless a future version adds that capability and discloses it.

## Internet access

The current version does not require internet access for core document processing.
Internet access may be used by Windows/Microsoft Store for installation, updates,
licensing, or if you open external links (such as documentation). The app does not
transmit your documents over the internet.

## Third-party components

The app uses third-party components such as PySide6/Qt, pypdfium2, pypdf, OpenCV, Pillow,
Tesseract (when installed), OCRmyPDF (when installed), and LibreOffice (when installed).
These components are used for local processing. See `THIRD_PARTY_NOTICES.md` for details.

## Children's privacy

The app is a general-purpose productivity tool and is not directed to children.

## Your choices

- You can choose which files to open and where to export.
- You can delete local logs/settings from `%LOCALAPPDATA%\UniversalDocumentStudio\`.
- You can uninstall the app through Windows Settings.

## Contact

Support/contact: er.darshit7@gmail.com or https://aimlds7.github.io/pdf-studio-universal/

## Changes to this policy

If the app's data practices change, this policy will be updated and the "Last updated"
date will be revised. Store listing/privacy URL will be updated before publishing a
version with changed data practices.
