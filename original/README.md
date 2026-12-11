# Universal Document Studio 3.0

A local-first Windows desktop application for importing, arranging, correcting, redacting, OCR-processing and exporting documents.

## 1. Features in this release

### Import and page organisation

- PDF, Word, Excel, PowerPoint, OpenDocument, common image formats, multipage TIFF/GIF and TXT.
- Office/TXT documents are converted into PDF pages during import using LibreOffice.
- Page thumbnails and full-page preview.
- Drag pages to reorder; duplicate, delete and rotate pages.
- Import password-protected PDFs by entering their opening password. The password is held in memory only for the open application session.
- Save and reopen `.udsproj` workspaces, preserving page order, crop geometry, enhancements, curvature settings and redactions. Stable page IDs preserve page identity across saves.
- Search text across all loaded pages. Native PDF text is searched directly; scanned/image pages use Tesseract OCR when available. This is literal text matching, not semantic search.

### Crop and image correction

- Four-point perspective crop with draggable corner handles.
- Automatic four-corner page detection as a starting point for manual correction.
- Eight-point polygon clipping for irregular page edges. This clips the polygon to a rectangular output canvas; it does not perspective-flatten an eight-point shape.
- Optional per-page deskew, grayscale, adaptive black-and-white, denoising, contrast enhancement, sharpening and light-background whitening.
- Experimental manual low-order curvature correction for mild bowing. This is not a full book-page mesh dewarping system.

### Redaction

- Draw one or more redaction rectangles on a page.
- Redactions are burned into the rendered page pixels at export. Edited pages are rasterised into a new output PDF, so the original page objects and text layer are not copied underneath the redaction.
- The original source documents are never modified.
- DOCX/TXT text extraction uses OCR on the visibly redacted rendering when a page has redactions, rather than extracting the original underlying PDF text.

**Important:** Inspect every redaction in the exported file before sharing it. This feature implements rectangular black-pixel redaction, not semantic removal of related information elsewhere in a document (for example, duplicate names on another page or in metadata).

### Export

- Standard PDF, searchable PDF, PDF/A-2b, split PDF (one file per page), individual JPG files, individual PNG files, multipage TIFF, DOCX text extraction and TXT text extraction.
- Searchable PDF uses Tesseract to add an invisible text layer to scanned pages. Existing native PDF text is retained instead of being duplicated.
- PDF/A-2b uses OCRmyPDF's PDF/A conversion pipeline.
- Export settings include document title, author, subject, keywords, bookmarks, page numbers, image quality, render DPI and OCR language codes.
- Standard, searchable and split PDFs can be protected with an AES-256 open password. PDF/A export intentionally disables encryption.
- PDF compression/optimisation and JPEG quality profiles.
- Untouched PDF pages retain their native vector/text content during standard PDF export. Pages with crop, polygon clip, enhancement, curvature correction or redaction are rasterised at the selected resolution.

### Text extraction disclaimer

`DOCX (text extraction)` produces a Word document with page headings and extracted text. It is not a visual/layout-faithful reconstruction of the original Word, PDF, table or scanned document. Tables, columns, fonts, signatures, diagrams and complex layout may not be reconstructed correctly. Use PDF output when visual fidelity matters.

## 2. System requirements

- Windows 10/11, 64-bit.
- Python 3.10+ (Python 3.11+ recommended for the OCRmyPDF tooling).
- LibreOffice for Word/Excel/PowerPoint/OpenDocument/TXT import conversion.
- Tesseract OCR for searchable PDF, scanned-page text extraction and OCR text export.
- OCRmyPDF for PDF/A-2b output.
- Ghostscript may be required by some OCRmyPDF/PDF-A conversion configurations.

All processing is local. The application does not upload documents to a cloud service. Before distributing a packaged executable, review the licences of PyMuPDF (AGPL/commercial licensing), Qt/PySide6 and all bundled dependencies; a PyInstaller build does not remove third-party licence obligations.

## 3. Standard installation

1. Install 64-bit Python and LibreOffice.
2. Open PowerShell in the extracted project folder.
3. Install Python dependencies:

   ```powershell
   python -m pip install -r requirements_document_studio.txt
   ```

4. Launch:

   ```powershell
   python universal_document_studio.py
   ```

Or double-click `setup_and_run_document_studio_windows.bat`.

## 4. OCR and PDF/A setup on Windows

The application performs searchable-PDF OCR directly with Tesseract and PyMuPDF. PDF/A output additionally uses OCRmyPDF.

Install Tesseract and uv using Windows Package Manager (winget) from an Administrator or permitted PowerShell session:

```powershell
winget install -e --id tesseract-ocr.tesseract
winget install -e --id astral-sh.uv
```

Install Ghostscript separately from its official Windows installer when required by the OCRmyPDF setup. Then install OCRmyPDF as a uv-managed command-line tool:

```powershell
uv tool install ocrmypdf
```

Open a new terminal after installation and verify:

```powershell
tesseract --version
ocrmypdf --version
```

The app's export dialog accepts Tesseract language codes, such as `eng` or a combined language list such as `eng+deu`. Each requested language's traineddata must be installed with Tesseract.

Official installation instructions: <https://ocrmypdf.readthedocs.io/en/latest/installation.html>

## 5. Usage workflows

### Perspective correction

1. Import an image or PDF.
2. Select the affected page.
3. Choose **Perspective crop**.
4. Optionally select **Auto detect**.
5. Drag the four control points to the actual document corners in this order: top-left, top-right, bottom-right, bottom-left.
6. Choose **Apply crop** and inspect the preview.

### Eight-point polygon clipping

1. Select the page and choose **8-point polygon**.
2. Drag the eight handles around the irregular document boundary.
3. Choose **Apply crop**.
4. Inspect the result. The content inside the polygon is retained; the area outside it becomes white.

Use perspective crop—not polygon clipping—to flatten a tilted rectangular page.

### Enhancement

Select **Enhance page**, choose operations, and preview the page. These are non-destructive page settings; they do not overwrite the source image. Avoid aggressive whitening/binarisation on faint text, stamps, coloured annotations and signatures.

### Curvature correction

Choose **Curve correction** and adjust horizontal/vertical bow controls. This is experimental and suited only to mild, regular page curvature. For severe book curvature, use a dedicated mesh-based dewarping system or rescan the document.

### Redaction

Choose **Redact area**, then drag a rectangle over content to be removed. Multiple rectangles can be added. Export to PDF and inspect the result. Pages with redactions are flattened, so their original text/vector layer is not retained.

### Search text across workspace

Use the **Find in workspace** toolbar field or press **Ctrl+F**. Native PDF text is searched directly. Image pages and pages with pixel-level edits are OCR-searched when Tesseract is installed. Search currently performs case-insensitive substring matching, not semantic search. OCR search is slower and depends on the selected language traineddata.

### Project save and reopen

- Use **File → Save project** (Ctrl+S) or **File → Save project as** to save the workspace as a `.udsproj` JSON project.
- Page order, stable page IDs, rotations, crop settings, enhancements, curvature adjustments and redaction rectangles are saved. The original source documents are not modified.
- Original source files are referenced by absolute path. Generated Office/TXT conversion PDFs are copied into an adjacent `<project-name>_assets` folder so those converted pages remain available after the app closes. Keep that assets folder beside the project file.
- Source PDF passwords and export passwords are never saved. An encrypted source PDF asks for its opening password again when the project is reopened.
- If a referenced source file has moved, the app asks you to locate its replacement.

### Password protection

- Password-protected source PDFs prompt for an opening password during import. The password is kept in memory only and is not written to the project log or output metadata.
- Enable **Password-protect exported PDF (AES-256)** for standard PDF, searchable PDF or split-PDF output. The password must be 8–40 characters and is requested twice.
- PDF/A output does not offer password encryption.

### Searchable PDF

Select **Searchable PDF (OCR)**. Install Tesseract and set the correct OCR language(s). The output contains invisible searchable text over scanned content; text recognition is not guaranteed to be perfect.

### PDF/A-2b

Select **PDF/A-2b (OCR)**. OCRmyPDF and Tesseract must be installed and discoverable in PATH. For regulated or contractual archival submissions, independently validate the final file against the receiving organisation's PDF/A requirements.

## 6. Export notes and limitations

- Untouched PDF pages are copied natively. Pixel-edited pages are rasterised at the selected DPI and inserted into a new PDF.
- A searchable PDF has OCR text positioning derived from Tesseract word boxes. Verify text selection/search alignment on complex layouts, rotated pages and multilingual documents.
- Native PDF text is retained on pages where text is already present; mixed pages with both text and rasterised content may not receive OCR for the raster-only parts.
- PDF/A output depends on OCRmyPDF and its operating-system dependencies. The GUI does not replace independent archival compliance review.
- Large files and high DPI can require substantial RAM, disk space and processing time.
- Split export currently creates one PDF per page; custom page-range splitting and page-range naming rules remain future work.
- The current curvature correction is an experimental parametric bow adjustment, not a fully calibrated 8–16-point mesh or learned page-dewarping model.
- DOCX export is text extraction only, not faithful page-layout conversion. XLSX/PPTX reconstruction is not implemented.
- Project save/reopen, password-protected PDF import/export, text search across loaded pages and one-PDF-per-page splitting are implemented; GUI verification on Windows is still required.

## 7. Project files

- `universal_document_studio.py` — desktop application.
- `requirements_document_studio.txt` — Python dependencies.
- `setup_and_run_document_studio_windows.bat` — installs Python dependencies and launches the app.
- `install_ocr_windows.ps1` — installs Tesseract/uv with winget and OCRmyPDF with uv; Ghostscript installation remains manual where needed.
- `PERSONA.md` — project engineering persona and quality principles.
- `AGENTS.md` — persistent instructions for maintainers and coding agents.
- `log.md` — implementation history, tests and known limitations.
- `test_document_processing.py` — image-processing smoke tests.
- `test_pdf_export.py` — PDF export smoke tests covering native content, OCR text layer, metadata, bookmarks, AES-256 encryption, page splitting and redaction flattening.
- `test_project_persistence.py` — headless tests for stable page IDs and generated-source sidecar handling.
- `build_windows_exe.bat` — optional PyInstaller packaging script; LibreOffice, Tesseract and OCRmyPDF remain separate dependencies.
- `.udsproj` — JSON-based project file; generated conversion assets are stored in the adjacent `<project-name>_assets` folder.
