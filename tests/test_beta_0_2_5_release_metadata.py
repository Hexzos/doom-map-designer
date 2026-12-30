"""Release identity and license integration, without claiming binary compliance."""
from pathlib import Path
import importlib.util
import tomllib

from dmd.project.model import APPLICATION_VERSION

ROOT = Path(__file__).resolve().parents[1]


def test_release_metadata_and_license_agree():
    metadata = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))
    assert metadata["project"]["version"] == APPLICATION_VERSION == "0.3.0"
    assert metadata["project"]["license"] == "MIT"
    assert metadata["project"]["license-files"] == ["LICENSE", "THIRD_PARTY_NOTICES.md"]
    assert "setuptools>=77" in metadata["build-system"]["requires"]
    license_text = (ROOT / "LICENSE").read_text(encoding="utf-8")
    assert license_text.startswith("MIT License")
    assert "Copyright (c) 2026 Hexzos" in license_text
    assert 'THE SOFTWARE IS PROVIDED "AS IS"' in license_text


def test_distribution_stages_authorized_license_and_notices(tmp_path):
    spec = importlib.util.spec_from_file_location("beta_build", ROOT / "scripts/build_windows.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    module.stage_distribution_documents(tmp_path / "DMD.exe")
    for name in ("LICENSE", "THIRD_PARTY_NOTICES.md", "README.md"):
        assert (tmp_path / name).read_bytes() == (ROOT / name).read_bytes()
