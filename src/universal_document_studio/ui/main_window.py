"""Main application window."""

from __future__ import annotations

import os
import shutil
import sys
import tempfile
import uuid
from dataclasses import replace
from pathlib import Path
from typing import Optional

import cv2
from pypdf import PdfReader
import numpy as np
from PIL import Image

from PySide6.QtCore import QObject, QThread, QTimer, Qt, QSize, Signal
from PySide6.QtGui import QAction, QIcon, QImage, QPixmap
from PySide6.QtWidgets import (
    QAbstractItemView,
    QApplication,
    QComboBox,
    QDialog,
    QFileDialog,
    QHBoxLayout,
    QInputDialog,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMainWindow,
    QMessageBox,
    QProgressDialog,
    QPushButton,
    QSplitter,
    QStatusBar,
    QToolBar,
    QVBoxLayout,
    QWidget,
)

from ..config import (
    APP_NAME,
    APP_VERSION,
    IMAGE_EXTENSIONS,
    OFFICE_EXTENSIONS,
    PDF_EXTENSIONS,
    SUPPORTED_EXTENSIONS,
    TEXT_EXTENSIONS,
)
from ..core.image_engine import detect_document_quad
from ..core.ocr_engine import find_ocrmypdf, find_tesseract, ocr_image_to_text, run_ocrmypdf
from ..core.page_model import DocumentPage
from ..core.pdf_engine import export_pdf, export_split_pdfs
from ..core.export_engine import export_extracted_text, export_images, export_tiff
from ..core.rendering import render_page, render_raw_page
from ..services.file_service import convert_office_file, find_libreoffice, text_file_to_pdf
from ..services.logging_service import get_logger
from ..services.project_service import (
    ProjectError,
    build_project_payload,
    project_assets_dir,
    read_project_file,
    record_to_page,
    resolve_project_source_path,
    resolve_source_reference,
    write_project_file,
)
from ..services.autosave_service import clear_recovery, has_recovery, read_recovery_meta, recovery_project_path, write_recovery
from ..services.settings_service import add_recent_project, load_settings, save_settings
from .dialogs import AboutDialog, CurveCorrectionDialog, EnhancementDialog, SearchResultsDialog
from .document_viewer import CropPreview
from .export_dialog import ExportOptionsDialog
from .settings_dialog import SettingsDialog

log = get_logger(__name__)


class ExportWorker(QObject):
    progress = Signal(int, int)  # current, total
    finished = Signal(str)       # target path
    failed = Signal(str)

    def __init__(self, fn, *args, **kwargs):
        super().__init__()
        self._fn = fn
        self._args = args
        self._kwargs = kwargs
        self._cancelled = False

    def cancel(self):
        self._cancelled = True

    def is_cancelled(self) -> bool:
        return self._cancelled

    def run(self):
        try:
            def progress_cb(current, total):
                self.progress.emit(int(current), int(total))

            result = self._fn(
                *self._args,
                **self._kwargs,
                progress=progress_cb,
                is_cancelled=self.is_cancelled,
            )
            # result may be a Path or list
            if isinstance(result, list):
                target = str(result[0].parent) if result else ""
            else:
                target = str(result)
            self.finished.emit(target)
        except Exception as exc:
            log.exception("Export worker failed")
            self.failed.emit(str(exc))


class DocumentStudio(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle(f"{APP_NAME} {APP_VERSION}")
        self.resize(1360, 850)
        self.setMinimumSize(1050, 680)
        self.temp_manager = tempfile.TemporaryDirectory(prefix="document_studio_")
        self.temp_dir = Path(self.temp_manager.name)
        self.libreoffice = find_libreoffice()
        self._crop_source_image = None
        self._crop_active = False
        self._crop_mode_type = "quad"
        self._export_settings = {}
        self.current_project_path: Optional[Path] = None
        self._dirty = False
        self._settings = load_settings()
        self._worker_thread: Optional[QThread] = None
        self._worker: Optional[ExportWorker] = None
        self._progress_dialog: Optional[QProgressDialog] = None

        self._autosave_timer = QTimer(self)
        self._autosave_timer.setSingleShot(True)
        self._autosave_timer.setInterval(15000)  # 15s debounce
        self._autosave_timer.timeout.connect(self._write_recovery_snapshot)

        self._build_ui()
        self._apply_styles()
        self._refresh_recent_menu()
        self.setAcceptDrops(True)
        log.info("%s %s started. temp_dir=%s", APP_NAME, APP_VERSION, self.temp_dir)

        # Offer recovery after UI is ready.
        QTimer.singleShot(0, self._maybe_restore_recovery)

    # ---------- lifecycle / state ----------
    def closeEvent(self, event):
        if not self._confirm_discard_changes("close the application"):
            event.ignore()
            return
        self._autosave_timer.stop()
        if not self._dirty:
            clear_recovery()
        else:
            # User chose discard; remove stale recovery.
            clear_recovery()
        self._cleanup_worker()
        try:
            self.temp_manager.cleanup()
        except Exception as exc:
            log.debug("Temp cleanup failed: %s", exc)
        try:
            save_settings(self._settings)
        except Exception:
            pass
        event.accept()

    def _cleanup_worker(self):
        if self._worker_thread is not None:
            try:
                if self._worker_thread.isRunning():
                    self._worker_thread.quit()
                    self._worker_thread.wait(2000)
            except Exception:
                pass
        self._worker_thread = None
        self._worker = None

    def _mark_dirty(self, dirty: bool = True):
        self._dirty = dirty
        self._update_window_title()
        if dirty:
            self._schedule_autosave()
        else:
            self._autosave_timer.stop()

    def _schedule_autosave(self):
        if self.page_list.count() > 0:
            self._autosave_timer.start()

    def _write_recovery_snapshot(self):
        pages = self.pages_in_order()
        if not pages or not self._dirty:
            return
        try:
            selected = self.current_page()
            payload = build_project_payload(
                pages,
                project_path=recovery_project_path(),
                session_temp_dir=self.temp_dir,
                current_project_path=self.current_project_path,
                selected_page_id=selected.page_id if selected else None,
            )
            write_recovery(payload, original_project_path=str(self.current_project_path) if self.current_project_path else None)
        except Exception as exc:
            log.warning("Autosave recovery snapshot failed: %s", exc)

    def _maybe_restore_recovery(self):
        if not has_recovery():
            return
        meta = read_recovery_meta()
        original = meta.get("original_project_path") or "(unsaved project)"
        answer = QMessageBox.question(
            self,
            "Recover unsaved work?",
            f"A recovery snapshot was found from a previous session.\n\nOriginal project: {original}\n\nRestore it now?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
        )
        if answer == QMessageBox.StandardButton.Yes:
            try:
                self.open_project_path(recovery_project_path())
                # Mark as dirty/unsaved recovered workspace; keep original path hint.
                if original and original != "(unsaved project)":
                    self.current_project_path = Path(original)
                else:
                    self.current_project_path = None
                self._mark_dirty(True)
                self.statusBar().showMessage("Recovered unsaved workspace. Save the project to keep it.")
            except Exception as exc:
                log.exception("Recovery restore failed")
                QMessageBox.warning(self, "Recovery failed", f"Could not restore the recovery snapshot.\n\n{exc}")
        else:
            clear_recovery()

    def _update_window_title(self):
        name = self.current_project_path.name if self.current_project_path else "Untitled"
        star = " *" if self._dirty else ""
        self.setWindowTitle(f"{APP_NAME} {APP_VERSION} — {name}{star}")

    def _confirm_discard_changes(self, action: str) -> bool:
        if not self._dirty:
            return True
        answer = QMessageBox.question(
            self,
            "Unsaved changes",
            f"You have unsaved project changes. Do you want to save before you {action}?",
            QMessageBox.StandardButton.Save
            | QMessageBox.StandardButton.Discard
            | QMessageBox.StandardButton.Cancel,
        )
        if answer == QMessageBox.StandardButton.Save:
            self.save_project()
            return not self._dirty  # save succeeded if no longer dirty
        if answer == QMessageBox.StandardButton.Discard:
            return True
        return False

    # ---------- UI ----------
    def _build_ui(self):
        self.setStatusBar(QStatusBar(self))
        self.statusBar().showMessage("Ready — add PDF, Office, image or text files.")

        toolbar = QToolBar("Main tools", self)
        toolbar.setMovable(False)
        toolbar.setIconSize(QSize(18, 18))
        self.addToolBar(toolbar)
        self._add_action(toolbar, "Add files", self.add_files)
        self._add_action(toolbar, "Add folder", self.add_folder)
        self._add_action(toolbar, "Open project", self.open_project)
        self._add_action(toolbar, "Save project", self.save_project)
        toolbar.addSeparator()
        self._add_action(toolbar, "Rotate left", lambda: self.rotate_selected(-90))
        self._add_action(toolbar, "Rotate right", lambda: self.rotate_selected(90))
        self._add_action(toolbar, "Duplicate page", self.duplicate_page)
        self._add_action(toolbar, "Delete page", self.delete_selected)
        toolbar.addSeparator()
        self._add_action(toolbar, "Perspective crop", self.begin_crop)
        self._add_action(toolbar, "Auto detect", self.auto_detect_crop)
        self._add_action(toolbar, "Apply crop", self.apply_crop)
        self._add_action(toolbar, "Reset crop", self.reset_crop)
        toolbar.addSeparator()
        self._add_action(toolbar, "8-point polygon", self.begin_polygon_crop)
        self._add_action(toolbar, "Enhance page", self.enhance_selected_page)
        self._add_action(toolbar, "Curve correction", self.correct_curvature)
        self._add_action(toolbar, "Redact area", self.begin_redaction)
        self._add_action(toolbar, "Clear redactions", self.clear_redactions)
        toolbar.addSeparator()
        toolbar.addWidget(QLabel("Find:"))
        self.search_input = QLineEdit()
        self.search_input.setPlaceholderText("Search text across pages…")
        self.search_input.setMaximumWidth(230)
        self.search_input.returnPressed.connect(self.search_workspace)
        toolbar.addWidget(self.search_input)
        self._add_action(toolbar, "Find", self.search_workspace)

        splitter = QSplitter(Qt.Orientation.Horizontal)
        splitter.setChildrenCollapsible(False)
        left_panel = QWidget()
        left_layout = QVBoxLayout(left_panel)
        left_layout.setContentsMargins(12, 12, 8, 12)
        heading = QLabel("PAGES")
        heading.setObjectName("PanelHeading")
        left_layout.addWidget(heading)
        self.page_list = QListWidget()
        self.page_list.setIconSize(QSize(72, 92))
        self.page_list.setSpacing(5)
        self.page_list.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)
        self.page_list.setDragDropMode(QAbstractItemView.DragDropMode.InternalMove)
        self.page_list.setDefaultDropAction(Qt.DropAction.MoveAction)
        self.page_list.setMovement(QListWidget.Movement.Snap)
        self.page_list.setResizeMode(QListWidget.ResizeMode.Adjust)
        self.page_list.currentItemChanged.connect(self.on_page_selected)
        self.page_list.model().rowsMoved.connect(self._on_rows_moved)
        left_layout.addWidget(self.page_list, 1)
        page_buttons = QHBoxLayout()
        self._button(page_buttons, "Remove", self.delete_selected)
        self._button(page_buttons, "Duplicate", self.duplicate_page)
        left_layout.addLayout(page_buttons)

        right_panel = QWidget()
        right_layout = QVBoxLayout(right_panel)
        right_layout.setContentsMargins(8, 12, 12, 12)
        self.preview_title = QLabel("PREVIEW — select a page")
        self.preview_title.setObjectName("PanelHeading")
        right_layout.addWidget(self.preview_title)
        self.preview = CropPreview()
        self.preview.redactionSelected.connect(self._add_redaction)
        right_layout.addWidget(self.preview, 1)
        self.crop_help = QLabel(
            "Perspective crop: click the crop tool, then drag the four green corner handles "
            "onto the document corners. Use Auto detect as a starting point."
        )
        self.crop_help.setWordWrap(True)
        self.crop_help.setObjectName("Hint")
        right_layout.addWidget(self.crop_help)

        export_row = QHBoxLayout()
        export_row.addWidget(QLabel("Export as"))
        self.export_format = QComboBox()
        self.export_format.addItems([
            "PDF document",
            "Searchable PDF (OCR)",
            "PDF/A-2b (OCR)",
            "DOCX (text extraction)",
            "TXT (text extraction)",
            "Split PDF (one page/file)",
            "JPG images",
            "PNG images",
            "Multipage TIFF",
        ])
        self.export_format.setMinimumWidth(180)
        export_row.addWidget(self.export_format)
        export_row.addStretch(1)
        export_button = QPushButton("Export document")
        export_button.setObjectName("PrimaryButton")
        export_button.clicked.connect(self.export_document)
        export_row.addWidget(export_button)
        right_layout.addLayout(export_row)

        splitter.addWidget(left_panel)
        splitter.addWidget(right_panel)
        splitter.setSizes([330, 1030])
        self.setCentralWidget(splitter)

        self._add_menu_actions()

    def _add_action(self, toolbar, text, callback):
        action = QAction(text, self)
        action.triggered.connect(callback)
        toolbar.addAction(action)
        return action

    def _button(self, layout, text, callback):
        button = QPushButton(text)
        button.clicked.connect(callback)
        layout.addWidget(button)
        return button

    def _add_menu_actions(self):
        file_menu = self.menuBar().addMenu("&File")

        new_action = QAction("New workspace", self)
        new_action.setShortcut("Ctrl+N")
        new_action.triggered.connect(self.new_workspace)
        file_menu.addAction(new_action)

        add_action = QAction("Add files…", self)
        add_action.triggered.connect(self.add_files)
        file_menu.addAction(add_action)

        folder_action = QAction("Add folder…", self)
        folder_action.triggered.connect(self.add_folder)
        file_menu.addAction(folder_action)
        file_menu.addSeparator()

        open_project_action = QAction("Open project…", self)
        open_project_action.setShortcut("Ctrl+O")
        open_project_action.triggered.connect(self.open_project)
        file_menu.addAction(open_project_action)

        save_project_action = QAction("Save project", self)
        save_project_action.setShortcut("Ctrl+S")
        save_project_action.triggered.connect(self.save_project)
        file_menu.addAction(save_project_action)

        save_as_action = QAction("Save project as…", self)
        save_as_action.setShortcut("Ctrl+Shift+S")
        save_as_action.triggered.connect(self.save_project_as)
        file_menu.addAction(save_as_action)

        self.recent_menu = file_menu.addMenu("Recent projects")
        file_menu.addSeparator()

        export_action = QAction("Export…", self)
        export_action.setShortcut("Ctrl+E")
        export_action.triggered.connect(self.export_document)
        file_menu.addAction(export_action)
        file_menu.addSeparator()

        exit_action = QAction("Exit", self)
        exit_action.triggered.connect(self.close)
        file_menu.addAction(exit_action)

        edit_menu = self.menuBar().addMenu("&Edit")
        for title, callback, shortcut in [
            ("Rotate left", lambda: self.rotate_selected(-90), "Ctrl+["),
            ("Rotate right", lambda: self.rotate_selected(90), "Ctrl+]"),
            ("Duplicate page", self.duplicate_page, "Ctrl+D"),
            ("Delete page", self.delete_selected, "Delete"),
            ("Perspective crop", self.begin_crop, None),
            ("Apply crop", self.apply_crop, "Ctrl+Return"),
            ("Reset crop", self.reset_crop, None),
            ("Eight-point polygon crop", self.begin_polygon_crop, None),
            ("Enhance selected page", self.enhance_selected_page, None),
            ("Experimental curve correction", self.correct_curvature, None),
            ("Redact selected area", self.begin_redaction, None),
            ("Clear redactions", self.clear_redactions, None),
            ("Find in workspace…", self.search_workspace, "Ctrl+F"),
        ]:
            action = QAction(title, self)
            action.triggered.connect(callback)
            if shortcut:
                action.setShortcut(shortcut)
            edit_menu.addAction(action)

        tools_menu = self.menuBar().addMenu("&Tools")
        settings_action = QAction("Settings…", self)
        settings_action.triggered.connect(self.open_settings)
        tools_menu.addAction(settings_action)

        help_menu = self.menuBar().addMenu("&Help")
        about_action = QAction(f"About {APP_NAME}", self)
        about_action.triggered.connect(self.show_about)
        help_menu.addAction(about_action)

        open_logs_action = QAction("Open logs folder", self)
        open_logs_action.triggered.connect(self.open_logs_folder)
        help_menu.addAction(open_logs_action)

        open_data_action = QAction("Open app data folder", self)
        open_data_action.triggered.connect(self.open_data_folder)
        help_menu.addAction(open_data_action)

    def _apply_styles(self):
        self.setStyleSheet("""
            QMainWindow, QWidget { background: #f4f6f8; color: #202733; font-family: 'Segoe UI'; font-size: 10pt; }
            QToolBar { background: #ffffff; border: 0; border-bottom: 1px solid #dfe4ea; spacing: 5px; padding: 8px; }
            QToolButton { background: #ffffff; border: 1px solid #e1e6eb; border-radius: 6px; padding: 7px 10px; }
            QToolButton:hover { background: #edf7f4; border-color: #9acdbd; }
            QListWidget { background: #ffffff; border: 1px solid #e0e5eb; border-radius: 8px; padding: 6px; }
            QListWidget::item { padding: 7px; border-radius: 6px; }
            QListWidget::item:selected { background: #dff4ed; color: #145b49; border: 1px solid #9ed5c4; }
            QLabel#PanelHeading { color: #647181; font-weight: 700; letter-spacing: 1px; }
            QLabel#Hint { background: #eaf3f8; color: #40586c; border-radius: 6px; padding: 9px; }
            QPushButton { background: #ffffff; border: 1px solid #d8dfe6; border-radius: 6px; padding: 8px 12px; }
            QPushButton:hover { background: #f0f5f7; }
            QPushButton#PrimaryButton { background: #087f65; color: white; border: 0; font-weight: 600; padding: 10px 18px; }
            QPushButton#PrimaryButton:hover { background: #066b55; }
            QComboBox { background: white; border: 1px solid #d8dfe6; border-radius: 6px; padding: 7px; }
            QMenuBar { background: white; }
            QMenuBar::item { padding: 6px 10px; }
        """)

    def _refresh_recent_menu(self):
        self.recent_menu.clear()
        recents = self._settings.get("recent_projects", [])
        if not recents:
            empty = QAction("(No recent projects)", self)
            empty.setEnabled(False)
            self.recent_menu.addAction(empty)
            return
        for path_str in recents:
            action = QAction(path_str, self)
            action.triggered.connect(lambda checked=False, p=path_str: self.open_project_path(Path(p)))
            self.recent_menu.addAction(action)
        self.recent_menu.addSeparator()
        clear_action = QAction("Clear recent list", self)
        clear_action.triggered.connect(self._clear_recent)
        self.recent_menu.addAction(clear_action)

    def _clear_recent(self):
        self._settings["recent_projects"] = []
        save_settings(self._settings)
        self._refresh_recent_menu()

    def _remember_recent_project(self, path: Path):
        self._settings = add_recent_project(self._settings, str(path))
        save_settings(self._settings)
        self._refresh_recent_menu()

    def open_settings(self):
        dialog = SettingsDialog(self._settings, self)
        if dialog.exec() == QDialog.DialogCode.Accepted:
            self._settings = dialog.values()
            save_settings(self._settings)
            self.statusBar().showMessage("Settings saved.")

    def show_about(self):
        AboutDialog(self).exec()

    def open_logs_folder(self):
        from ..config import logs_dir, ensure_user_dirs
        ensure_user_dirs()
        self._open_folder(logs_dir())

    def open_data_folder(self):
        from ..config import user_data_dir, ensure_user_dirs
        ensure_user_dirs()
        self._open_folder(user_data_dir())

    def _open_folder(self, path: Path):
        path = Path(path)
        path.mkdir(parents=True, exist_ok=True)
        try:
            if sys.platform == "win32":
                os.startfile(str(path))  # type: ignore[attr-defined]
            elif sys.platform == "darwin":
                import subprocess
                subprocess.run(["open", str(path)], check=False)
            else:
                import subprocess
                subprocess.run(["xdg-open", str(path)], check=False)
        except Exception as exc:
            QMessageBox.information(self, "Folder location", f"Folder:\n{path}\n\n({exc})")

    def new_workspace(self):
        if not self._confirm_discard_changes("create a new workspace"):
            return
        self.page_list.clear()
        self.current_project_path = None
        self._crop_active = False
        self._crop_source_image = None
        self._export_settings = {}
        self._mark_dirty(False)
        clear_recovery()
        self.preview.set_image(Image.new("RGB", (900, 1100), "#ffffff"))
        self.preview_title.setText("PREVIEW — add documents")
        self.statusBar().showMessage("New workspace ready.")

    def _on_rows_moved(self, *args):
        # User reordered pages by drag/drop.
        if self.page_list.count() > 0:
            self._mark_dirty(True)

    # ---------- Import and page list ----------
    def add_files(self):
        paths, _ = QFileDialog.getOpenFileNames(
            self, "Select documents", str(Path.home()),
            "Supported files (*.pdf *.doc *.docx *.odt *.rtf *.xls *.xlsx *.ods *.csv *.ppt *.pptx *.odp "
            "*.png *.jpg *.jpeg *.bmp *.tif *.tiff *.gif *.webp *.txt);;All files (*.*)"
        )
        if paths:
            self.import_paths([Path(p) for p in paths])

    def add_folder(self):
        folder = QFileDialog.getExistingDirectory(self, "Select folder", str(Path.home()))
        if folder:
            paths = sorted([p for p in Path(folder).iterdir() if p.is_file()], key=lambda p: p.name.lower())
            self.import_paths(paths)

    def dragEnterEvent(self, event):
        if event.mimeData().hasUrls():
            event.acceptProposedAction()
        else:
            event.ignore()

    def dropEvent(self, event):
        paths = [Path(url.toLocalFile()) for url in event.mimeData().urls() if url.isLocalFile()]
        # If a single .udsproj is dropped, open it as a project.
        if len(paths) == 1 and paths[0].suffix.lower() == ".udsproj":
            self.open_project_path(paths[0])
            event.acceptProposedAction()
            return
        self.import_paths(paths)
        event.acceptProposedAction()

    def import_paths(self, paths):
        added = 0
        errors = []
        progress = QProgressDialog("Importing files…", "Cancel", 0, max(1, len(paths)), self)
        progress.setWindowTitle("Import documents")
        progress.setWindowModality(Qt.WindowModality.WindowModal)
        progress.setMinimumDuration(300)
        progress.show()
        try:
            for index, source in enumerate(paths):
                progress.setValue(index)
                QApplication.processEvents()
                if progress.wasCanceled():
                    break
                if not source.exists() or not source.is_file():
                    continue
                ext = source.suffix.lower()
                if ext == ".udsproj":
                    # Don't mix project open with import; offer to open.
                    errors.append(f"{source.name}: open .udsproj projects via File > Open project.")
                    continue
                if ext not in SUPPORTED_EXTENSIONS:
                    errors.append(f"Unsupported file: {source.name}")
                    continue
                try:
                    import_source = source
                    if ext in OFFICE_EXTENSIONS:
                        if not self.libreoffice:
                            raise RuntimeError(
                                "LibreOffice is not installed. Install LibreOffice to import Office documents, "
                                "or export the document as PDF first."
                            )
                        import_source = convert_office_file(source, self.temp_dir, self.libreoffice)
                    elif ext in TEXT_EXTENSIONS:
                        import_source = text_file_to_pdf(
                            source,
                            self.temp_dir / f"text_{abs(hash(str(source.resolve())))}_{os.getpid()}.pdf",
                        )

                    if import_source.suffix.lower() == ".pdf":
                        source_password = None
                        reader = PdfReader(str(import_source))
                        if reader.is_encrypted:
                            source_password, ok = QInputDialog.getText(
                                self, "PDF password required",
                                f"Enter the opening password for {source.name}:",
                                QLineEdit.EchoMode.Password,
                            )
                            if not ok:
                                raise RuntimeError("Password entry cancelled.")
                            if not reader.decrypt(source_password):
                                raise RuntimeError("The supplied PDF password was not accepted.")
                        page_count = len(reader.pages)
                        for page_index in range(page_count):
                            page = DocumentPage(
                                source_path=import_source, kind="pdf", page_index=page_index,
                                label=f"{source.name}  ·  Page {page_index + 1}",
                                source_password=source_password,
                            )
                            self._add_page_item(page)
                            added += 1
                    else:
                        with Image.open(import_source) as img:
                            frame_count = getattr(img, "n_frames", 1)
                            for frame_index in range(frame_count):
                                page = DocumentPage(
                                    source_path=import_source, kind="image", page_index=frame_index,
                                    label=f"{source.name}" + (f"  ·  Frame {frame_index + 1}" if frame_count > 1 else ""),
                                )
                                self._add_page_item(page)
                                added += 1
                except Exception as exc:
                    log.warning("Import failed for %s: %s", source, exc)
                    errors.append(f"{source.name}: {exc}")
        finally:
            progress.setValue(max(1, len(paths)))
            progress.close()

        if self.page_list.count() and self.page_list.currentRow() < 0:
            self.page_list.setCurrentRow(0)
        if added > 0:
            self._mark_dirty(True)
        self.statusBar().showMessage(f"Imported {added} page(s). {self.page_list.count()} page(s) in workspace.")
        if errors:
            QMessageBox.warning(self, "Some files could not be imported", "\n\n".join(errors[:12]))

    # ---------- Project persistence ----------
    def _project_source_reference(self, source: Path, project_path: Path, assets_dir: Path) -> str:
        """Compatibility wrapper around project_service.resolve_source_reference."""
        return resolve_source_reference(
            source,
            project_path=project_path,
            assets_dir=assets_dir,
            session_temp_dir=self.temp_dir,
            current_project_path=self.current_project_path,
        )

    def save_project(self, checked=False, force_dialog=False):
        pages = self.pages_in_order()
        if not pages:
            QMessageBox.information(self, "No pages", "Import documents before saving a project.")
            return
        if self.current_project_path and not force_dialog:
            target = self.current_project_path
        else:
            default_path = self.current_project_path or (Path.home() / "document_studio_project.udsproj")
            filename, _ = QFileDialog.getSaveFileName(
                self, "Save Document Studio project", str(default_path), "Document Studio project (*.udsproj)"
            )
            if not filename:
                return
            target = Path(filename).expanduser()
        if target.suffix.lower() != ".udsproj":
            target = target.with_suffix(".udsproj")

        try:
            selected = self.current_page()
            payload = build_project_payload(
                pages,
                project_path=target,
                session_temp_dir=self.temp_dir,
                current_project_path=self.current_project_path,
                selected_page_id=selected.page_id if selected else None,
            )
            write_project_file(target, payload)
            self.current_project_path = target
            self._mark_dirty(False)
            clear_recovery()
            self._remember_recent_project(target)
            self.statusBar().showMessage(f"Project saved: {target}")
            log.info("Project saved: %s (%d pages)", target, len(payload.get("pages", [])))
            QMessageBox.information(
                self,
                "Project saved",
                f"Saved {len(payload.get('pages', []))} page(s).\n\n{target}\n\n"
                "Original source files remain at their original locations. Generated Office/TXT conversion PDFs "
                "are stored in the adjacent assets folder. Passwords are never stored in project files.",
            )
        except Exception as exc:
            log.exception("Project save failed")
            QMessageBox.critical(self, "Could not save project", str(exc))

    def save_project_as(self, checked=False):
        self.save_project(force_dialog=True)

    def open_project(self, checked=False):
        if not self._confirm_discard_changes("open another project"):
            return
        filename, _ = QFileDialog.getOpenFileName(
            self, "Open Document Studio project", str(Path.home()),
            "Document Studio project (*.udsproj);;JSON files (*.json);;All files (*.*)"
        )
        if not filename:
            return
        self.open_project_path(Path(filename).expanduser())

    def open_project_path(self, project_path: Path):
        project_path = Path(project_path).expanduser().resolve()
        try:
            payload = read_project_file(project_path)
            page_records = payload.get("pages", [])
            if not isinstance(page_records, list) or not page_records:
                raise ProjectError("The project does not contain any pages.")

            source_map: dict[str, Path] = {}
            password_map: dict[str, str] = {}
            loaded_pages: list[DocumentPage] = []

            for record in page_records:
                raw_source = str(record.get("source_path", "")).strip()
                if not raw_source:
                    raise ProjectError("A project page is missing its source_path.")
                source_key = raw_source
                if source_key in source_map:
                    source = source_map[source_key]
                else:
                    source = resolve_project_source_path(raw_source, project_path)

                if not source.exists():
                    replacement, _ = QFileDialog.getOpenFileName(
                        self,
                        f"Locate missing source: {source.name}",
                        str(Path.home()),
                        "Supported files (*.pdf *.png *.jpg *.jpeg *.tif *.tiff *.bmp *.gif *.webp);;All files (*.*)",
                    )
                    if not replacement:
                        raise FileNotFoundError(f"Missing project source was not located: {source}")
                    source = Path(replacement).resolve()
                source_map[source_key] = source

                kind = record.get("kind")
                page_index = int(record.get("page_index", 0))
                source_password = None
                if kind == "pdf":
                    reader = PdfReader(str(source))
                    if reader.is_encrypted:
                        cache_key = str(source)
                        source_password = password_map.get(cache_key)
                        if source_password is None:
                            source_password, ok = QInputDialog.getText(
                                self,
                                "PDF password required",
                                f"Enter the opening password for {source.name}:",
                                QLineEdit.EchoMode.Password,
                            )
                            if not ok:
                                raise RuntimeError(f"Password entry cancelled for {source.name}.")
                            if not reader.decrypt(source_password):
                                raise RuntimeError(f"Incorrect password for {source.name}.")
                            password_map[cache_key] = source_password
                        else:
                            if not reader.decrypt(source_password):
                                raise RuntimeError(f"Stored session password is no longer valid for {source.name}.")
                    if page_index < 0 or page_index >= len(reader.pages):
                        raise ProjectError(f"Invalid page index {page_index} in {source.name}.")
                elif kind == "image":
                    with Image.open(source) as image:
                        frame_count = getattr(image, "n_frames", 1)
                        if page_index < 0 or page_index >= frame_count:
                            raise ProjectError(f"Invalid image frame {page_index} in {source.name}.")
                else:
                    raise ProjectError(f"Unknown page source type: {kind!r}")

                loaded_pages.append(record_to_page(record, source_path=source, source_password=source_password))

            if self.page_list.count() and not self._confirm_discard_changes("open this project"):
                return

            self.page_list.clear()
            for page in loaded_pages:
                self._add_page_item(page)

            selected_id = payload.get("selected_page_id")
            selected_row = next((i for i, p in enumerate(loaded_pages) if p.page_id == selected_id), 0)
            if self.page_list.count():
                self.page_list.setCurrentRow(max(0, min(selected_row, self.page_list.count() - 1)))

            self.current_project_path = project_path
            self._mark_dirty(False)
            self._remember_recent_project(project_path)
            self.statusBar().showMessage(f"Opened project: {len(loaded_pages)} page(s).")
            log.info("Project opened: %s (%d pages)", project_path, len(loaded_pages))
        except Exception as exc:
            log.exception("Project open failed: %s", project_path)
            QMessageBox.critical(self, "Could not open project", str(exc))

    # ---------- Page list / rendering ----------
    def _add_page_item(self, page: DocumentPage, row: Optional[int] = None):
        item = QListWidgetItem(page.display_label())
        item.setData(Qt.ItemDataRole.UserRole, page)
        item.setSizeHint(QSize(0, 112))
        try:
            image = self.render_page(page, dpi=35, apply_crop=True)
            thumb = image.copy()
            thumb.thumbnail((72, 90), Image.Resampling.LANCZOS)
            qimage = QImage(thumb.tobytes("raw", "RGB"), thumb.width, thumb.height,
                            thumb.width * 3, QImage.Format.Format_RGB888).copy()
            item.setIcon(QIcon(QPixmap.fromImage(qimage)))
        except Exception as exc:
            log.debug("Thumbnail generation failed for %s: %s", page.display_label(), exc)
        if row is None:
            self.page_list.addItem(item)
        else:
            self.page_list.insertItem(row, item)

    def current_page(self) -> Optional[DocumentPage]:
        item = self.page_list.currentItem()
        return item.data(Qt.ItemDataRole.UserRole) if item else None

    def pages_in_order(self) -> list[DocumentPage]:
        return [self.page_list.item(i).data(Qt.ItemDataRole.UserRole) for i in range(self.page_list.count())]

    def on_page_selected(self, current, previous=None):
        page = current.data(Qt.ItemDataRole.UserRole) if current else None
        if not page:
            self.preview_title.setText("PREVIEW — select a page")
            return
        self._crop_active = False
        self._crop_source_image = None
        try:
            image = self.render_page(page, dpi=115, apply_crop=True)
            self.preview.set_image(image, crop_mode=False)
            self.preview_title.setText(page.display_label())
            crop_note = " · Perspective corrected" if page.crop_quad else ""
            if page.crop_polygon:
                crop_note = " · Polygon clipped"
            self.statusBar().showMessage(f"{image.width} × {image.height} px{crop_note}")
        except Exception as exc:
            log.exception("Preview render failed")
            QMessageBox.critical(self, "Preview error", f"Could not render this page.\n\n{exc}")

    def render_raw_page(self, page: DocumentPage, dpi: int = 150) -> Image.Image:
        return render_raw_page(page, dpi=dpi)

    def render_page(self, page: DocumentPage, dpi: int = 150, apply_crop: bool = True) -> Image.Image:
        return render_page(page, dpi=dpi, apply_crop=apply_crop)

    def _refresh_current_thumbnail(self):
        item = self.page_list.currentItem()
        page = self.current_page()
        if not item or not page:
            return
        try:
            image = self.render_page(page, dpi=35, apply_crop=True)
            image.thumbnail((72, 90), Image.Resampling.LANCZOS)
            qimage = QImage(image.tobytes("raw", "RGB"), image.width, image.height,
                            image.width * 3, QImage.Format.Format_RGB888).copy()
            item.setIcon(QIcon(QPixmap.fromImage(qimage)))
        except Exception as exc:
            log.debug("Thumbnail refresh failed: %s", exc)

    # ---------- Page operations ----------
    def rotate_selected(self, degrees):
        page = self.current_page()
        if not page:
            return
        has_page_geometry = bool(page.crop_quad or page.crop_polygon or page.redactions or page.curve_x or page.curve_y)
        if has_page_geometry:
            answer = QMessageBox.question(
                self, "Reset page geometry?",
                "Rotating this page will clear its crop, curvature correction and redaction coordinates. Continue?",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No
            )
            if answer != QMessageBox.StandardButton.Yes:
                return
        page.rotation = (page.rotation + degrees) % 360
        page.crop_quad = None
        page.crop_polygon = None
        page.redactions = []
        page.curve_x = page.curve_y = 0.0
        self.on_page_selected(self.page_list.currentItem())
        self.statusBar().showMessage("Page rotated. Existing crop reset because the page orientation changed.")
        self._refresh_current_thumbnail()
        self._mark_dirty(True)

    def begin_crop(self):
        self._crop_mode_type = "quad"
        page = self.current_page()
        if not page:
            QMessageBox.information(self, "Select a page", "Select a page before starting a crop.")
            return
        try:
            image = self.render_raw_page(page, dpi=150)
            points = page.crop_quad or ((0.01, 0.01), (0.99, 0.01), (0.99, 0.99), (0.01, 0.99))
            self._crop_source_image = image
            self._crop_active = True
            self.preview.set_image(image, crop_mode=True, points=points)
            self.preview_title.setText(f"CROP MODE — {page.display_label()}")
            self.statusBar().showMessage("Drag each green corner to the actual document corner. Then choose Apply crop.")
        except Exception as exc:
            log.exception("Begin crop failed")
            QMessageBox.critical(self, "Crop error", str(exc))

    def begin_polygon_crop(self):
        page = self.current_page()
        if not page:
            QMessageBox.information(self, "Select a page", "Select a page before starting a polygon crop.")
            return
        try:
            image = self.render_raw_page(page, dpi=150)
            self._crop_source_image = image
            self._crop_active = True
            self._crop_mode_type = "polygon"
            # Eight vertices around the page; drag them to form an irregular crop boundary.
            points = page.crop_polygon or (
                (0.25, 0.01), (0.75, 0.01), (0.99, 0.25), (0.99, 0.75),
                (0.75, 0.99), (0.25, 0.99), (0.01, 0.75), (0.01, 0.25)
            )
            self.preview.set_image(image, crop_mode=True, points=points)
            self.preview_title.setText(f"8-POINT POLYGON CROP — {page.display_label()}")
            self.statusBar().showMessage(
                "Move the eight handles around the content boundary. This clips the page; it does not perform perspective flattening."
            )
        except Exception as exc:
            log.exception("Begin polygon crop failed")
            QMessageBox.critical(self, "Polygon crop error", str(exc))

    def _confirm_clear_redactions(self, page, reason: str) -> bool:
        if not page.redactions:
            return True
        answer = QMessageBox.question(
            self, "Redaction coordinates will change",
            f"{reason} changes page geometry. Existing redaction rectangles must be cleared and repositioned. Continue?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No
        )
        if answer == QMessageBox.StandardButton.Yes:
            page.redactions.clear()
            return True
        return False

    def enhance_selected_page(self):
        page = self.current_page()
        if not page:
            return
        dialog = EnhancementDialog(page.enhancements, self)
        if dialog.exec() == QDialog.DialogCode.Accepted:
            new_settings = dialog.values()
            if bool(new_settings.get("deskew")) != bool(page.enhancements.get("deskew")):
                if not self._confirm_clear_redactions(page, "Changing automatic deskew"):
                    return
            page.enhancements = new_settings
            self.on_page_selected(self.page_list.currentItem())
            self._refresh_current_thumbnail()
            self._mark_dirty(True)
            self.statusBar().showMessage("Enhancement settings applied non-destructively to this page.")

    def correct_curvature(self):
        page = self.current_page()
        if not page:
            return
        dialog = CurveCorrectionDialog(page.curve_x, page.curve_y, self)
        if dialog.exec() == QDialog.DialogCode.Accepted:
            new_x, new_y = dialog.values()
            if (new_x, new_y) != (page.curve_x, page.curve_y):
                if not self._confirm_clear_redactions(page, "Changing curvature correction"):
                    return
            page.curve_x, page.curve_y = new_x, new_y
            self.on_page_selected(self.page_list.currentItem())
            self._refresh_current_thumbnail()
            self._mark_dirty(True)
            self.statusBar().showMessage("Experimental curvature correction applied. Review before export.")

    def begin_redaction(self):
        page = self.current_page()
        if not page:
            return
        try:
            image = self.render_page(page, dpi=150, apply_crop=True)
        except Exception as exc:
            QMessageBox.critical(self, "Redaction error", str(exc))
            return
        self._crop_active = False
        self._crop_source_image = None
        self.preview.set_image(image, crop_mode=False)
        self.preview.set_redaction_mode(True)
        self.preview_title.setText(f"REDACTION MODE — {page.display_label()}")
        self.crop_help.setText(
            "Drag a rectangle over content that must be permanently removed. "
            "Redactions are burned into exported page pixels; review the final export."
        )
        self.statusBar().showMessage("Drag a rectangle over confidential content. Each completed rectangle is added as a redaction.")

    def _add_redaction(self, normalized_rect):
        page = self.current_page()
        if not page:
            return
        page.redactions.append(tuple(float(v) for v in normalized_rect))
        try:
            image = self.render_page(page, dpi=150, apply_crop=True)
        except Exception as exc:
            QMessageBox.critical(self, "Redaction error", str(exc))
            return
        self.preview.set_image(image, crop_mode=False)
        self.preview.set_redaction_mode(True)
        self.preview_title.setText(f"REDACTION MODE — {page.display_label()} ({len(page.redactions)} region(s))")
        self._refresh_current_thumbnail()
        self._mark_dirty(True)

    def clear_redactions(self):
        page = self.current_page()
        if not page:
            return
        if not page.redactions:
            self.statusBar().showMessage("No redactions to clear on this page.")
            return
        page.redactions.clear()
        self.on_page_selected(self.page_list.currentItem())
        self._refresh_current_thumbnail()
        self._mark_dirty(True)
        self.statusBar().showMessage("All redaction regions cleared for this page.")

    def auto_detect_crop(self):
        if self._crop_active and self._crop_mode_type != "quad":
            QMessageBox.information(self, "Perspective mode required", "Automatic four-corner detection is available in Perspective crop mode.")
            return
        page = self.current_page()
        if not page:
            return
        try:
            if not self._crop_active or self._crop_source_image is None:
                self.begin_crop()
            if self._crop_source_image is None:
                return
            detected = detect_document_quad(self._crop_source_image)
            if detected is None:
                QMessageBox.information(
                    self, "No clear document boundary found",
                    "Automatic detection could not confidently identify four corners.\n\n"
                    "You can still position the four crop handles manually."
                )
                return
            self.preview.set_crop_points(detected)
            self.statusBar().showMessage("Document boundary detected. Adjust the handles if needed, then Apply crop.")
        except Exception as exc:
            log.exception("Auto detect failed")
            QMessageBox.warning(self, "Auto detection failed", str(exc))

    def apply_crop(self):
        page = self.current_page()
        if not page or not self._crop_active:
            QMessageBox.information(self, "Crop not active", "Choose Perspective crop or 8-point polygon first.")
            return
        normalized = self.preview.normalized_points()
        if not normalized:
            return
        pts = np.array(normalized, dtype=np.float32)
        if self._crop_mode_type == "polygon":
            if len(normalized) < 8:
                QMessageBox.warning(self, "Invalid polygon", "The polygon crop requires eight control points.")
                return
            if not cv2.isContourConvex(pts) or abs(cv2.contourArea(pts)) < 0.01:
                QMessageBox.warning(self, "Invalid polygon", "The crop points must form a non-crossing convex polygon.")
                return
        else:
            if len(normalized) != 4:
                QMessageBox.warning(self, "Invalid perspective crop", "Perspective correction requires exactly four corner points.")
                return
            if abs(cv2.contourArea(pts)) < 0.01 or not cv2.isContourConvex(pts):
                QMessageBox.warning(self, "Invalid crop", "The four points must form a non-crossing convex quadrilateral with a useful area.")
                return
        if not self._confirm_clear_redactions(page, "Applying a new crop"):
            return
        if self._crop_mode_type == "polygon":
            page.crop_polygon = normalized
            page.crop_quad = None
            msg = "Polygon crop applied."
        else:
            page.crop_quad = normalized
            page.crop_polygon = None
            msg = "Perspective correction applied to this page."
        self._crop_active = False
        self._crop_source_image = None
        self.on_page_selected(self.page_list.currentItem())
        self._refresh_current_thumbnail()
        self._mark_dirty(True)
        self.statusBar().showMessage(msg)

    def reset_crop(self):
        page = self.current_page()
        if not page:
            return
        if not self._confirm_clear_redactions(page, "Resetting crop geometry"):
            return
        had_polygon = bool(page.crop_polygon)
        page.crop_quad = None
        page.crop_polygon = None
        self._crop_active = False
        self._crop_source_image = None
        self.on_page_selected(self.page_list.currentItem())
        self._refresh_current_thumbnail()
        self._mark_dirty(True)
        self.statusBar().showMessage("Polygon crop reset." if had_polygon else "Perspective crop reset.")

    def delete_selected(self):
        rows = sorted({self.page_list.row(item) for item in self.page_list.selectedItems()}, reverse=True)
        if not rows and self.page_list.currentRow() >= 0:
            rows = [self.page_list.currentRow()]
        if not rows:
            return
        for row in rows:
            self.page_list.takeItem(row)
        if self.page_list.count():
            self.page_list.setCurrentRow(min(rows[-1] if rows else 0, self.page_list.count() - 1))
        else:
            self.preview.set_image(Image.new("RGB", (900, 1100), "#ffffff"))
            self.preview_title.setText("PREVIEW — add documents")
        self._mark_dirty(True)
        self.statusBar().showMessage(f"{self.page_list.count()} page(s) remaining.")

    def duplicate_page(self):
        page = self.current_page()
        row = self.page_list.currentRow()
        if not page or row < 0:
            return
        clone = replace(page, page_id=str(uuid.uuid4()))
        clone.enhancements = dict(page.enhancements)
        clone.redactions = list(page.redactions)
        clone.label = page.display_label() + "  ·  Copy"
        self._add_page_item(clone, row + 1)
        self.page_list.setCurrentRow(row + 1)
        self._mark_dirty(True)

    # ---------- Search ----------
    def search_workspace(self):
        query = self.search_input.text().strip()
        if not query:
            query, ok = QInputDialog.getText(self, "Find in workspace", "Search for text:")
            if not ok or not query.strip():
                return
            query = query.strip()
            self.search_input.setText(query)

        pages = self.pages_in_order()
        if not pages:
            QMessageBox.information(self, "Search", "No pages are loaded.")
            return

        hits = []
        progress = QProgressDialog("Searching loaded pages…", "Cancel", 0, len(pages), self)
        progress.setWindowTitle("Search workspace")
        progress.setWindowModality(Qt.WindowModality.WindowModal)
        progress.setMinimumDuration(200)
        progress.show()

        ocr_available = bool(find_tesseract())
        ocr_language = (
            self._export_settings.get("ocr_language")
            or self._settings.get("default_ocr_language")
            or "eng"
        )
        try:
            for index, page in enumerate(pages):
                progress.setValue(index)
                QApplication.processEvents()
                if progress.wasCanceled():
                    break
                text = ""
                needs_ocr = bool(
                    page.kind != "pdf"
                    or page.redactions
                    or page.crop_quad
                    or page.crop_polygon
                    or page.enhancements
                    or page.curve_x
                    or page.curve_y
                )
                if page.kind == "pdf" and not needs_ocr:
                    reader = PdfReader(str(page.source_path))
                    if reader.is_encrypted:
                        if not reader.decrypt(getattr(page, 'source_password', None) or ""):
                            raise RuntimeError(f"Password required to search {page.source_path.name}.")
                    text = reader.pages[page.page_index].extract_text() or ""
                if (not text.strip() or needs_ocr) and ocr_available:
                    try:
                        text = ocr_image_to_text(
                            self.render_page(page, dpi=200, apply_crop=True),
                            language=ocr_language,
                        )
                    except Exception as ocr_exc:
                        # For search, OCR failure on one page shouldn't kill the whole search.
                        log.warning("OCR search failed on %s: %s", page.display_label(), ocr_exc)
                        if not text:
                            text = ""
                if query.casefold() in (text or "").casefold():
                    hits.append((index, page.display_label()))
            progress.setValue(len(pages))
        except Exception as exc:
            progress.close()
            log.exception("Search failed")
            QMessageBox.warning(self, "Search failed", str(exc))
            return
        finally:
            progress.close()

        if not hits:
            message = "No matches found."
            if not ocr_available:
                message += "\n\nScanned/image pages require Tesseract OCR; searchable native PDF text was still checked."
            QMessageBox.information(self, "Search results", message)
            return
        dialog = SearchResultsDialog(hits, self)
        if dialog.exec() == QDialog.DialogCode.Accepted:
            selected = dialog.selected_row()
            if selected is not None:
                self.page_list.setCurrentRow(int(selected))
        self.statusBar().showMessage(f"Found {len(hits)} matching page(s) for: {query}")

    # ---------- Export ----------
    def export_document(self):
        if self._worker_thread is not None and self._worker_thread.isRunning():
            QMessageBox.information(self, "Export in progress", "An export is already running. Please wait or cancel it.")
            return

        pages = self.pages_in_order()
        if not pages:
            QMessageBox.information(self, "Nothing to export", "Add at least one page first.")
            return

        fmt = self.export_format.currentText()
        allow_password = fmt in {"PDF document", "Searchable PDF (OCR)", "Split PDF (one page/file)"}
        defaults = {
            "title": "Document Studio export",
            "author": "",
            "subject": "",
            "keywords": "",
            "page_numbers": bool(self._settings.get("default_page_numbers", False)),
            "bookmarks": bool(self._settings.get("default_bookmarks", True)),
            "compress": bool(self._settings.get("default_compress", True)),
            "quality": self._settings.get("default_quality", "Balanced"),
            "dpi": int(self._settings.get("default_dpi", 300)),
            "ocr_language": self._settings.get("default_ocr_language", "eng"),
        }
        options = ExportOptionsDialog(len(pages), self, allow_password=allow_password, default_settings=defaults)
        if options.exec() != QDialog.DialogCode.Accepted:
            return
        selected_settings = options.values()
        options.clear_sensitive_fields()
        options.deleteLater()

        # Remember non-sensitive export defaults.
        self._settings["default_dpi"] = selected_settings.get("dpi", 300)
        self._settings["default_quality"] = selected_settings.get("quality", "Balanced")
        self._settings["default_ocr_language"] = selected_settings.get("ocr_language", "eng")
        self._settings["default_bookmarks"] = bool(selected_settings.get("bookmarks", True))
        self._settings["default_compress"] = bool(selected_settings.get("compress", True))
        self._settings["default_page_numbers"] = bool(selected_settings.get("page_numbers", False))
        save_settings(self._settings)

        target = None
        export_mode = None  # 'pdf', 'searchable', 'pdfa', 'tiff', 'split', 'docx', 'txt', 'images'

        if fmt in {"PDF document", "Searchable PDF (OCR)", "PDF/A-2b (OCR)"}:
            default_name = "document.pdf" if fmt != "PDF/A-2b (OCR)" else "document_pdfa.pdf"
            filename, _ = QFileDialog.getSaveFileName(self, "Save PDF", str(Path.home() / default_name), "PDF (*.pdf)")
            if not filename:
                selected_settings["password"] = ""
                return
            target = Path(filename)
            if target.suffix.lower() != ".pdf":
                target = target.with_suffix(".pdf")
            export_mode = {"PDF document": "pdf", "Searchable PDF (OCR)": "searchable", "PDF/A-2b (OCR)": "pdfa"}[fmt]
        elif fmt == "Multipage TIFF":
            filename, _ = QFileDialog.getSaveFileName(self, "Save multipage TIFF", str(Path.home() / "document.tiff"), "TIFF (*.tif *.tiff)")
            if not filename:
                selected_settings["password"] = ""
                return
            target = Path(filename)
            if target.suffix.lower() not in {".tif", ".tiff"}:
                target = target.with_suffix(".tiff")
            export_mode = "tiff"
        elif fmt == "Split PDF (one page/file)":
            folder = QFileDialog.getExistingDirectory(self, "Choose folder for split PDFs", str(Path.home()))
            if not folder:
                selected_settings["password"] = ""
                return
            target = Path(folder)
            export_mode = "split"
        elif fmt in {"DOCX (text extraction)", "TXT (text extraction)"}:
            suffix = ".docx" if fmt.startswith("DOCX") else ".txt"
            filename, _ = QFileDialog.getSaveFileName(self, "Save extracted text", str(Path.home() / f"document{suffix}"), f"{suffix[1:].upper()} (*{suffix})")
            if not filename:
                selected_settings["password"] = ""
                return
            target = Path(filename)
            if target.suffix.lower() != suffix:
                target = target.with_suffix(suffix)
            export_mode = "docx" if suffix == ".docx" else "txt"
        else:
            folder = QFileDialog.getExistingDirectory(self, f"Choose folder for {fmt}", str(Path.home()))
            if not folder:
                selected_settings["password"] = ""
                return
            target = Path(folder)
            export_mode = "images"

        # Overwrite confirmations
        try:
            if export_mode == "split":
                existing_split = list(target.glob("*.pdf"))
                if existing_split:
                    answer = QMessageBox.question(
                        self, "Overwrite split PDFs?",
                        f"The destination contains {len(existing_split)} PDF file(s). Existing files with matching names may be replaced. Continue?",
                        QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                    )
                    if answer != QMessageBox.StandardButton.Yes:
                        selected_settings["password"] = ""
                        return
            elif export_mode == "images":
                target.mkdir(parents=True, exist_ok=True)
            elif target.exists():
                answer = QMessageBox.question(
                    self, "Overwrite existing file?",
                    f"{target.name} already exists. Replace it?",
                    QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                )
                if answer != QMessageBox.StandardButton.Yes:
                    selected_settings["password"] = ""
                    return
        except Exception as exc:
            QMessageBox.warning(self, "Export target error", str(exc))
            selected_settings["password"] = ""
            return

        # Dependency checks
        if export_mode == "pdfa":
            if not find_ocrmypdf():
                QMessageBox.warning(self, "OCRmyPDF not installed", "Install OCRmyPDF and Tesseract to create PDF/A output. See the project README.")
                selected_settings["password"] = ""
                return
            if not find_tesseract():
                QMessageBox.warning(self, "Tesseract not installed", "OCRmyPDF requires Tesseract. Install Tesseract and add it to PATH.")
                selected_settings["password"] = ""
                return
        if export_mode == "searchable" and not find_tesseract():
            QMessageBox.warning(self, "Tesseract not installed", "Install Tesseract OCR and add it to PATH to create searchable PDFs.")
            selected_settings["password"] = ""
            return

        self._export_settings = dict(selected_settings)
        self._start_export_worker(pages, target, export_mode, fmt, dict(selected_settings))

    def _start_export_worker(self, pages, target: Path, export_mode: str, fmt: str, settings: dict):
        progress = QProgressDialog("Exporting pages…", "Cancel", 0, len(pages), self)
        progress.setWindowTitle("Export document")
        progress.setWindowModality(Qt.WindowModality.WindowModal)
        progress.setMinimumDuration(0)
        progress.setValue(0)
        self._progress_dialog = progress

        def do_export(*, progress=None, is_cancelled=None):
            # This runs in the worker thread. Do not touch Qt widgets.
            if export_mode == "pdf":
                return export_pdf(pages, target, settings, searchable=False, progress=progress, is_cancelled=is_cancelled)
            if export_mode == "searchable":
                return export_pdf(pages, target, settings, searchable=True, progress=progress, is_cancelled=is_cancelled)
            if export_mode == "pdfa":
                with tempfile.TemporaryDirectory(prefix="uds_ocr_") as temp_name:
                    intermediate = Path(temp_name) / "pre_ocr.pdf"
                    export_pdf(pages, intermediate, settings, searchable=False, progress=progress, is_cancelled=is_cancelled)
                    # OCRmyPDF step - no fine-grained progress, but we keep UI responsive.
                    if progress:
                        progress(len(pages), len(pages))
                    run_ocrmypdf(
                        intermediate,
                        target,
                        language=settings.get("ocr_language", "eng"),
                        pdfa=True,
                    )
                return target
            if export_mode == "tiff":
                return export_tiff(pages, target, settings=settings, progress=progress, is_cancelled=is_cancelled)
            if export_mode == "split":
                return export_split_pdfs(pages, target, settings, progress=progress, is_cancelled=is_cancelled)
            if export_mode in {"docx", "txt"}:
                return export_extracted_text(
                    pages, target, docx=(export_mode == "docx"),
                    settings=settings, progress=progress, is_cancelled=is_cancelled,
                )
            if export_mode == "images":
                return export_images(pages, target, fmt=fmt, settings=settings, progress=progress, is_cancelled=is_cancelled)
            raise RuntimeError(f"Unknown export mode: {export_mode}")

        worker = ExportWorker(do_export)
        thread = QThread(self)
        worker.moveToThread(thread)
        self._worker = worker
        self._worker_thread = thread

        thread.started.connect(worker.run)
        worker.progress.connect(self._on_export_progress)
        worker.finished.connect(self._on_export_finished)
        worker.failed.connect(self._on_export_failed)
        worker.finished.connect(thread.quit)
        worker.failed.connect(thread.quit)
        thread.finished.connect(worker.deleteLater)
        thread.finished.connect(thread.deleteLater)
        thread.finished.connect(self._on_export_thread_finished)

        progress.canceled.connect(worker.cancel)
        progress.show()

        log.info("Export started: mode=%s target=%s pages=%d", export_mode, target, len(pages))
        thread.start()

    def _on_export_progress(self, current: int, total: int):
        dlg = self._progress_dialog
        if dlg is None:
            return
        dlg.setMaximum(max(1, total))
        dlg.setValue(min(current, total))

    def _on_export_finished(self, target: str):
        dlg = self._progress_dialog
        if dlg is not None:
            dlg.close()
            dlg.deleteLater()
            self._progress_dialog = None
        # Clear sensitive settings
        self._export_settings["password"] = ""
        self.statusBar().showMessage(f"Export complete: {target}")
        QMessageBox.information(self, "Export complete", f"Exported successfully.\n\n{target}")
        log.info("Export finished: %s", target)

    def _on_export_failed(self, message: str):
        dlg = self._progress_dialog
        if dlg is not None:
            dlg.close()
            dlg.deleteLater()
            self._progress_dialog = None
        # Clear sensitive settings
        self._export_settings["password"] = ""
        if "cancelled" in (message or "").lower():
            self.statusBar().showMessage("Export cancelled.")
            log.info("Export cancelled")
            return
        log.error("Export failed: %s", message)
        QMessageBox.critical(self, "Export failed", f"The document could not be exported.\n\n{message}")
        self.statusBar().showMessage("Export failed.")

    def _on_export_thread_finished(self):
        self._worker = None
        self._worker_thread = None

    # ---------- Compatibility wrappers (used by legacy tests / internal) ----------
    def _insert_image_page(self, output, image, compress=True, quality="Balanced"):
        from ..core.pdf_engine import insert_image_page
        return insert_image_page(output, image, compress=compress, quality=quality)

    def _insert_ocr_text_layer(self, pdf_page, image: Image.Image, content_rect=None, language="eng"):
        from ..core.ocr_engine import insert_ocr_text_layer
        return insert_ocr_text_layer(pdf_page, image, content_rect=content_rect, language=language)

    def _export_pdf(self, pages, target: Path, progress, settings=None, searchable=False):
        # Legacy signature used by old tests: (pages, target, progress, settings, searchable=False)
        # progress here is a Qt-like object with setValue/wasCanceled in old code.
        settings = settings or {}
        def progress_cb(current, total):
            try:
                progress.setValue(current)
                QApplication.processEvents()
            except Exception:
                pass
        def cancelled():
            try:
                return bool(progress.wasCanceled())
            except Exception:
                return False
        return export_pdf(
            pages, target, settings, searchable=searchable,
            progress=progress_cb, is_cancelled=cancelled,
            render_page_fn=self.render_page, render_raw_fn=self.render_raw_page,
        )

    def _export_split_pdfs(self, pages, folder: Path, progress):
        def progress_cb(current, total):
            try:
                progress.setValue(current)
                QApplication.processEvents()
            except Exception:
                pass
        def cancelled():
            try:
                return bool(progress.wasCanceled())
            except Exception:
                return False
        return export_split_pdfs(
            pages, folder, self._export_settings,
            progress=progress_cb, is_cancelled=cancelled,
            render_page_fn=self.render_page, render_raw_fn=self.render_raw_page,
        )

    def _run_ocrmypdf(self, source: Path, target: Path, pdfa=False):
        return run_ocrmypdf(
            source, target,
            language=self._export_settings.get("ocr_language", "eng"),
            pdfa=pdfa,
        )

    def _extract_page_text(self, page: DocumentPage) -> str:
        from ..core.export_engine import extract_page_text
        return extract_page_text(page, settings=self._export_settings, render_page_fn=self.render_page)

    def _export_extracted_text(self, pages, target: Path, docx: bool, progress):
        def progress_cb(current, total):
            try:
                progress.setValue(current)
                QApplication.processEvents()
            except Exception:
                pass
        def cancelled():
            try:
                return bool(progress.wasCanceled())
            except Exception:
                return False
        return export_extracted_text(
            pages, target, docx=docx, settings=self._export_settings,
            progress=progress_cb, is_cancelled=cancelled, render_page_fn=self.render_page,
        )

    def _export_images(self, pages, folder: Path, fmt: str, progress):
        def progress_cb(current, total):
            try:
                progress.setValue(current)
                QApplication.processEvents()
            except Exception:
                pass
        def cancelled():
            try:
                return bool(progress.wasCanceled())
            except Exception:
                return False
        return export_images(
            pages, folder, fmt=fmt, settings=self._export_settings,
            progress=progress_cb, is_cancelled=cancelled, render_page_fn=self.render_page,
        )

    def _export_tiff(self, pages, target: Path, progress):
        def progress_cb(current, total):
            try:
                progress.setValue(current)
                QApplication.processEvents()
            except Exception:
                pass
        def cancelled():
            try:
                return bool(progress.wasCanceled())
            except Exception:
                return False
        return export_tiff(
            pages, target, settings=self._export_settings,
            progress=progress_cb, is_cancelled=cancelled, render_page_fn=self.render_page,
        )
