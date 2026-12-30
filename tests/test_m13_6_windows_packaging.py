import configparser
import importlib.util
import json
import os
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from dmd.gui import application
from dmd.gui import runtime


ROOT = Path(__file__).resolve().parents[1]


def _build_module():
    spec = importlib.util.spec_from_file_location("dmd_build_windows", ROOT / "scripts" / "build_windows.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_official_deploy_config_is_portable_standalone():
    config = configparser.ConfigParser(interpolation=None)
    config.read(ROOT / "packaging" / "pysidedeploy.spec", encoding="utf-8")
    assert config["app"]["input_file"] == "packaging/windows_entry.py"
    assert not Path(config["app"]["input_file"]).is_absolute()
    assert config["nuitka"]["mode"] == "standalone"
    assert config["qt"]["modules"] == "OpenGLWidgets"
    assert "--include-package=dmd" in config["nuitka"]["extra_args"]
    assert "--assume-yes-for-downloads" in config["nuitka"]["extra_args"]
    assert "--windows-console-mode=disable" in config["nuitka"]["extra_args"]
    assert not config["app"]["icon"]


def test_windows_build_metadata_is_derived_from_project():
    module = _build_module()
    assert module.project_version() == "0.3.0"
    assert module.windows_version(module.project_version()) == "0.3.0.0"
    assert module.windows_version("0.2.0") == "0.2.0.0"
    assert module.NUITKA_VERSION == "4.1.1"


def test_windows_build_rejects_non_numeric_file_version():
    module = _build_module()
    try:
        module.windows_version("0.1.dev1")
    except ValueError as exc:
        assert "numeric project version" in str(exc)
    else:
        raise AssertionError("non-numeric Windows version was accepted")


def test_executable_name_normalization_is_scoped_to_bundle(tmp_path, monkeypatch):
    module = _build_module()
    monkeypatch.setattr(module, "DIST_ROOT", tmp_path)
    bundle = tmp_path / "DMD.dist"
    bundle.mkdir()
    generated = bundle / "windows_entry.exe"
    generated.write_bytes(b"exe")
    expected = module.normalize_executable_name("DMD")
    assert expected.name == "DMD.exe"
    assert expected.read_bytes() == b"exe"
    assert not generated.exists()


def test_runtime_source_root_and_resource_resolution():
    assert runtime.is_frozen() is False
    assert runtime.application_root() == ROOT
    assert runtime.resource_path("README.md") == ROOT / "README.md"


def test_development_gui_smoke_covers_project_workflow(tmp_path):
    source = ROOT / "tests"/"fixtures"/"legacy"/"projects" / "dmd_m12_reference.dmd"
    saved = tmp_path / "Saved project with spaces.dmd"
    report = tmp_path / "smoke.json"
    result = application.main([
        "--smoke-test", str(source), "--save-as", str(saved), "--smoke-output", str(report)
    ])
    payload = json.loads(report.read_text(encoding="utf-8"))
    assert result == 0
    assert payload["status"] == "PASS"
    assert payload["application_version"] == "0.3.0"
    assert payload["frozen"] is False
    assert saved.exists()
