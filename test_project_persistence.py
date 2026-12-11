"""Project persistence smoke tests.

Updated for the modular package structure (v3.1). Tests the same behaviors as
the original v3.0 smoke test.
"""

from __future__ import annotations

import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from universal_document_studio.core.page_model import DocumentPage  # noqa: E402
from universal_document_studio.services.project_service import (  # noqa: E402
    build_project_payload,
    read_project_file,
    resolve_source_reference,
    write_project_file,
)


def main() -> None:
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

        # Generated temp conversion is copied into sidecar assets.
        reference = resolve_source_reference(
            generated_pdf,
            project_path=project_file,
            assets_dir=asset_dir,
            session_temp_dir=session_dir,
            current_project_path=None,
        )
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
        carried_reference = resolve_source_reference(
            prior_conversion,
            project_path=project_file,
            assets_dir=asset_dir,
            session_temp_dir=session_dir,
            current_project_path=prior_project,
        )
        carried_asset = (project_dir / carried_reference).resolve()
        assert carried_asset.exists() and carried_asset.read_bytes() == prior_conversion.read_bytes(), (
            "Existing project assets were not carried into the new project"
        )

        # Original user files remain references; they are not duplicated by this design.
        external_image = root / "external.png"
        external_image.write_bytes(b"original user image")
        external_reference = resolve_source_reference(
            external_image,
            project_path=project_file,
            assets_dir=asset_dir,
            session_temp_dir=session_dir,
            current_project_path=prior_project,
        )
        assert Path(external_reference).is_absolute(), "Original source should remain an absolute reference"

        # Stable page IDs.
        first_page = DocumentPage(source_path=external_image, kind="image")
        second_page = DocumentPage(source_path=external_image, kind="image")
        assert first_page.page_id != second_page.page_id, "New pages must receive distinct stable IDs"

        # Round-trip a project payload (no passwords serialized).
        page = DocumentPage(
            source_path=external_image,
            kind="image",
            label="External image",
            rotation=90,
            crop_quad=((0.0, 0.0), (1.0, 0.0), (1.0, 1.0), (0.0, 1.0)),
            redactions=[(0.1, 0.1, 0.2, 0.2)],
            source_password="secret-should-not-serialize",
        )
        payload = build_project_payload(
            [page],
            project_path=project_file,
            session_temp_dir=session_dir,
            current_project_path=None,
            selected_page_id=page.page_id,
        )
        # Ensure password not present in serialized payload
        serialized = str(payload)
        assert "secret-should-not-serialize" not in serialized
        write_project_file(project_file, payload)
        loaded = read_project_file(project_file)
        assert loaded["project_format"] == "universal-document-studio-project"
        assert loaded["schema_version"] == 1
        assert loaded["pages"][0]["page_id"] == page.page_id
        assert loaded["pages"][0]["rotation"] == 90
        assert "source_password" not in loaded["pages"][0]

    print("PASS: stable page IDs, project-relative generated assets, absolute original-source references, and no-password project serialization.")


if __name__ == "__main__":
    main()
