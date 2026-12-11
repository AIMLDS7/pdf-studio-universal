"""Headless tests for page identity and generated-source asset handling."""
from pathlib import Path
import ast
import hashlib
import os
import shutil
import tempfile
import uuid
from dataclasses import dataclass, field
from typing import Optional

SOURCE = Path(__file__).with_name("universal_document_studio.py")
TREE = ast.parse(SOURCE.read_text(encoding="utf-8"))

page_node = next(node for node in TREE.body if isinstance(node, ast.ClassDef) and node.name == "DocumentPage")
namespace = {"Path": Path, "Optional": Optional, "dataclass": dataclass, "field": field, "uuid": uuid}
exec(compile(ast.Module(body=[page_node], type_ignores=[]), str(SOURCE), "exec"), namespace)
DocumentPage = namespace["DocumentPage"]

studio_node = next(node for node in TREE.body if isinstance(node, ast.ClassDef) and node.name == "DocumentStudio")
source_method = next(node for node in studio_node.body if isinstance(node, ast.FunctionDef) and node.name == "_project_source_reference")
method_ns = {"Path": Path, "hashlib": hashlib, "os": os, "shutil": shutil}
exec(compile(ast.Module(body=[source_method], type_ignores=[]), str(SOURCE), "exec"), method_ns)

class FakeStudio:
    _project_source_reference = method_ns["_project_source_reference"]

    def __init__(self, temp_dir, current_project_path=None):
        self.temp_dir = temp_dir
        self.current_project_path = current_project_path

with tempfile.TemporaryDirectory() as td:
    root = Path(td)
    session_dir = root / "session_temp"
    session_dir.mkdir()
    generated_pdf = session_dir / "office_conversion.pdf"
    generated_pdf.write_bytes(b"synthetic generated PDF bytes")
    project_dir = root / "project_destination"
    project_dir.mkdir()
    project_file = project_dir / "sample.udsproj"
    asset_dir = project_dir / "sample_assets"

    studio = FakeStudio(session_dir)
    reference = studio._project_source_reference(generated_pdf, project_file, asset_dir)
    stored_asset = (project_dir / reference).resolve()
    assert stored_asset.exists(), "Generated source was not copied into the sidecar assets directory"
    assert stored_asset.read_bytes() == generated_pdf.read_bytes(), "Copied asset bytes differ from source"
    assert not Path(reference).is_absolute(), "Generated asset reference should be project-relative"

    # Re-saving an opened project or using Save As must carry managed assets forward.
    prior_project = project_dir / "prior.udsproj"
    prior_assets = project_dir / "prior_assets"
    prior_assets.mkdir()
    prior_conversion = prior_assets / "previous_conversion.pdf"
    prior_conversion.write_bytes(b"previous project conversion")
    studio.current_project_path = prior_project
    carried_reference = studio._project_source_reference(prior_conversion, project_file, asset_dir)
    carried_asset = (project_dir / carried_reference).resolve()
    assert carried_asset.exists() and carried_asset.read_bytes() == prior_conversion.read_bytes(), "Existing project assets were not carried into the new project"

    # Original user files remain references; they are not duplicated by this design.
    external_image = root / "external.png"
    external_image.write_bytes(b"original user image")
    external_reference = studio._project_source_reference(external_image, project_file, asset_dir)
    assert Path(external_reference).is_absolute(), "Original source should remain an absolute reference"

    first_page = DocumentPage(source_path=external_image, kind="image")
    second_page = DocumentPage(source_path=external_image, kind="image")
    assert first_page.page_id != second_page.page_id, "New pages must receive distinct stable IDs"

print("PASS: stable page IDs, project-relative generated assets and absolute original-source references.")
