"""Generate the final M8.1 vertical-authoring integration map."""

from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from dmd.core.authoring_profile import apply_authoring_override, selection_from_guidance
from dmd.core.curve_resolution import CurveResolutionPolicy
from dmd.core.height_profile import BuiltInHeight
from dmd.core.hybrid import HybridCurveGenerator
from dmd.core.level import Level
from dmd.core.project import Project
from dmd.exporters.doom3_map_exporter import Doom3MapExporter
from dmd.importers.svg_curve_adapter import SVGCurveAdapter
from dmd.importers.svg_importer import SVGDocumentParser
from dmd.objects.corridor import Corridor
from dmd.objects.room import Room


OVERRIDE = {
    "vertical": {"height_guidance": [128, 160, 176, 192, 256]},
    "grid": {
        "primary_structural": 16,
        "complex_structural": 8,
        # Independent invalid property: validation falls back only this field.
        "fine_precision_threshold": -4,
    },
}


def curved_path():
    data = "M40 800 L240 800 A80 80 0 0 1 320 880 L320 1000 A80 80 0 0 1 240 1080 L40 1080 Z"
    parsed = SVGDocumentParser().parse_string(f'<svg><path id="profile_curve" d="{data}"/></svg>')
    return SVGCurveAdapter().convert_element(parsed.document.elements[0]).paths[0]


def build_project() -> tuple[Project, object]:
    resolution = apply_authoring_override(OVERRIDE)
    effective = resolution.effective
    choose = lambda value: selection_from_guidance(effective, value)
    rooms = [
        Room("guidance_128", 0, 0, 0, 256, 256, choose(128)),
        # 144 remains a built-in M8.1.3 profile although this controlled
        # override intentionally omits it from effective global guidance.
        Room("guidance_144", 384, 0, 0, 256, 256, BuiltInHeight("doom3_144")),
        Room("guidance_160_low", 768, 0, 0, 256, 256, choose(160)),
        Room("guidance_192", 0, 384, 0, 256, 256, choose(192)),
        Room("guidance_256", 384, 384, 0, 256, 256, choose(256)),
        Room("override_custom_176", 768, 384, 0, 256, 256, choose(176)),
        Room("guidance_160_elevated", 1152, 384, 256, 256, 256, choose(160)),
    ]
    curved = Room.from_boundary_path(
        "profile_curve_192", curved_path(), 0, choose(192),
        CurveResolutionPolicy(min_segment_length=4, max_segments_per_curve=24),
        wall_thickness=8,
    )
    rooms.append(curved)
    corridor = Corridor(
        "local_corridor_160", 1024, 96, 0, 64, 256, choose(160),
        start_cap=True, end_cap=True, orientation="x",
    )
    hybrid = HybridCurveGenerator().for_room(curved)
    project = Project(
        "DMD M8.1.5 Vertical Authoring",
        levels=[Level("m8_1_5", rooms=rooms, corridors=[corridor])],
        patches=hybrid.patches,
    )
    return project, resolution


if __name__ == "__main__":
    output = ROOT / "examples" / "generated" / "dmd_m8_1_5_vertical_authoring.map"
    project, _ = build_project()
    Doom3MapExporter().export_project(project, output)
    print(output)
