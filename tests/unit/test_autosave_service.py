from __future__ import annotations

import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch


class AutosaveServiceTests(unittest.TestCase):
    def test_write_and_clear_recovery(self):
        with tempfile.TemporaryDirectory() as td:
            fake = Path(td)
            with patch("universal_document_studio.services.autosave_service.user_data_dir", return_value=fake), \
                 patch("universal_document_studio.services.autosave_service.ensure_user_dirs"):
                from universal_document_studio.services.autosave_service import (
                    clear_recovery, has_recovery, read_recovery_meta, recovery_project_path, write_recovery,
                )
                self.assertFalse(has_recovery())
                payload = {"project_format": "universal-document-studio-project", "schema_version": 1, "pages": []}
                p = write_recovery(payload, original_project_path="C:/docs/orig.udsproj")
                self.assertTrue(p.exists())
                self.assertTrue(has_recovery())
                meta = read_recovery_meta()
                self.assertEqual(meta["original_project_path"], "C:/docs/orig.udsproj")
                loaded = json.loads(p.read_text(encoding="utf-8"))
                self.assertEqual(loaded["schema_version"], 1)
                clear_recovery()
                self.assertFalse(has_recovery())


if __name__ == "__main__":
    unittest.main()
