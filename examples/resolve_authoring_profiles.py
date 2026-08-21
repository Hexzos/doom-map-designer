"""Generate the M8.1.4 safe-override diagnostic demonstration."""

from dataclasses import asdict
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from dmd.core.authoring_profile import apply_authoring_override, load_authoring_profile


def serialize(result):
    profile = result.effective
    effective = {
        "schema_version": profile.schema_version,
        "profile_version": profile.profile_version,
        "id": profile.id,
        "height_guidance": profile.height_guidance,
        "custom_height_allowed": profile.custom_height_allowed,
        "grid": asdict(profile.grid),
        "thickness_guidance": profile.thickness_guidance,
        "evidence_semantics": dict(profile.evidence_semantics),
    }
    return {
        "effective": effective,
        "diagnostics": [asdict(item) for item in result.diagnostics],
    }


def build_report():
    scenarios = {
        "DEFAULT": apply_authoring_override(None),
        "VALID_OVERRIDE": apply_authoring_override({
            "vertical": {"height_guidance": [128, 176, 256]},
            "grid": {"primary_structural": 32, "complex_structural": 8},
        }),
        "PARTIAL_OVERRIDE": apply_authoring_override({
            "vertical": {"height_guidance": [128, 160, 192, 256]},
        }),
        "INVALID_PROPERTY_FALLBACK": apply_authoring_override({
            "vertical": {"height_guidance": [128, 176, 256]},
            "grid": {"primary_structural": -16, "complex_structural": 8},
        }),
        "FINE_GRID_WARNING": apply_authoring_override({
            "grid": {"complex_structural": 4},
        }),
    }
    with TemporaryDirectory() as directory:
        malformed = Path(directory) / "invalid.json"
        malformed.write_text('{"grid":', encoding="utf-8")
        scenarios["MALFORMED_FILE_FALLBACK"] = load_authoring_profile(malformed)
    return {name: serialize(result) for name, result in scenarios.items()}


if __name__ == "__main__":
    output = ROOT / "examples" / "generated" / "dmd_m8_1_4_profile_resolution.json"
    output.write_text(json.dumps(build_report(), indent=2, sort_keys=True)+"\n", encoding="utf-8")
    print(output)
