from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from universal_document_studio.core.page_model import DocumentPage
from universal_document_studio.services.project_service import (
    ProjectError,
    build_project_payload,
    read_project_file,
    record_to_page,
    resolve_project_source_path,
    resolve_source_reference,
    write_project_file,
)


class ProjectServiceTests(unittest.TestCase):
    def test_build_payload_excludes_password(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            src = root / "img.png"
            src.write_bytes(b"fake")
            proj = root / "p.udsproj"
            page = DocumentPage(source_path=src, kind="image", label="x", source_password="TOPSECRET")
            payload = build_project_payload(
                [page], project_path=proj, session_temp_dir=root / "tmp", current_project_path=None,
                selected_page_id=page.page_id,
            )
            text = json.dumps(payload)
            self.assertNotIn("TOPSECRET", text)
            self.assertNotIn("source_password", text)

    def test_round_trip_write_read(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            src = root / "img.png"
            src.write_bytes(b"fake")
            proj = root / "p.udsproj"
            page = DocumentPage(source_path=src, kind="image", label="x", rotation=90,
                                redactions=[(0.1, 0.2, 0.3, 0.4)])
            payload = build_project_payload(
                [page], project_path=proj, session_temp_dir=root / "tmp", current_project_path=None,
                selected_page_id=page.page_id,
            )
            write_project_file(proj, payload)
            loaded = read_project_file(proj)
            self.assertEqual(loaded["schema_version"], 1)
            self.assertEqual(loaded["pages"][0]["page_id"], page.page_id)
            self.assertEqual(loaded["pages"][0]["rotation"], 90)
            self.assertEqual(len(loaded["pages"][0]["redactions"]), 1)

    def test_read_rejects_wrong_format(self):
        with tempfile.TemporaryDirectory() as td:
            p = Path(td) / "bad.udsproj"
            p.write_text('{"project_format": "nope", "schema_version": 1, "pages": [{"x":1}]}', encoding="utf-8")
            with self.assertRaises(ProjectError):
                read_project_file(p)

    def test_read_rejects_unsupported_schema(self):
        with tempfile.TemporaryDirectory() as td:
            p = Path(td) / "bad.udsproj"
            p.write_text('{"project_format": "universal-document-studio-project", "schema_version": 99, "pages": [{"x":1}]}', encoding="utf-8")
            with self.assertRaises(ProjectError):
                read_project_file(p)

    def test_resolve_project_source_path_relative(self):
        proj = Path("/tmp/some/project.udsproj")
        resolved = resolve_project_source_path("assets/foo.pdf", proj)
        self.assertEqual(resolved, (proj.parent / "assets/foo.pdf").resolve())

    def test_record_to_page_clamps_points(self):
        rec = {
            "kind": "image",
            "page_index": 0,
            "label": "x",
            "page_id": "abc",
            "rotation": 0,
            "crop_quad": [[-1, 0], [2, 0], [1, 1], [0, 1]],
            "redactions": [],
            "enhancements": {},
            "curve_x": 0,
            "curve_y": 0,
        }
        page = record_to_page(rec, source_path=Path("/tmp/x.png"))
        self.assertIsNotNone(page.crop_quad)
        for x, y in page.crop_quad:
            self.assertGreaterEqual(x, 0.0)
            self.assertLessEqual(x, 1.0)

    def test_managed_asset_copied_and_reused(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            session = root / "session"
            session.mkdir()
            src = session / "conv.pdf"
            src.write_bytes(b"pdf-bytes")
            proj = root / "p.udsproj"
            assets = root / "p_assets"
            ref1 = resolve_source_reference(src, project_path=proj, assets_dir=assets,
                                            session_temp_dir=session, current_project_path=None)
            ref2 = resolve_source_reference(src, project_path=proj, assets_dir=assets,
                                            session_temp_dir=session, current_project_path=None)
            self.assertEqual(ref1, ref2)
            self.assertTrue((root / ref1).exists())


if __name__ == "__main__":
    unittest.main()
