from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from universal_document_studio.core.page_model import DocumentPage
from universal_document_studio.services.settings_service import add_recent_project, _sanitize_recent, DEFAULT_SETTINGS


class PageModelTests(unittest.TestCase):
    def test_display_label_default(self):
        p = DocumentPage(source_path=Path("/tmp/foo.pdf"), kind="pdf", page_index=2)
        self.assertIn("foo.pdf", p.display_label())
        self.assertIn("3", p.display_label())

    def test_has_pixel_edits(self):
        p = DocumentPage(source_path=Path("/tmp/foo.pdf"), kind="pdf")
        self.assertFalse(p.has_pixel_edits())
        p.redactions = [(0.1, 0.1, 0.2, 0.2)]
        self.assertTrue(p.has_pixel_edits())

    def test_password_not_in_repr(self):
        p = DocumentPage(source_path=Path("/tmp/foo.pdf"), kind="pdf", source_password="SECRET123")
        r = repr(p)
        self.assertNotIn("SECRET123", r)


class SettingsTests(unittest.TestCase):
    def test_sanitize_recent_dedupes(self):
        out = _sanitize_recent(["a", "b", "a", "", "  c  ", 123])
        self.assertEqual(out, ["a", "b", "c"])

    def test_add_recent_project_moves_to_front(self):
        settings = {"recent_projects": ["a", "b", "c"]}
        add_recent_project(settings, "b")
        self.assertEqual(settings["recent_projects"][0], "b")
        self.assertEqual(settings["recent_projects"][1], "a")

    def test_defaults_have_expected_keys(self):
        for key in ["recent_projects", "default_dpi", "default_quality", "default_ocr_language"]:
            self.assertIn(key, DEFAULT_SETTINGS)


if __name__ == "__main__":
    unittest.main()
