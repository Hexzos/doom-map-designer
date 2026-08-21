"""Generate the M7.6 patch foundation reference map."""

from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from dmd.core.curve_patch import ParametricCurvePatchAdapter
from dmd.core.patch import PatchControlPoint, PatchStructuralRole, PatchSurface
from dmd.core.project import Project
from dmd.exporters.doom3_map_exporter import Doom3MapExporter
from dmd.importers.svg_curve_adapter import SVGCurveAdapter
from dmd.importers.svg_importer import SVGDocumentParser
from dmd.objects.room import Room


def curve(data, identifier):
    parsed = SVGDocumentParser().parse_string(f'<svg><path id="{identifier}" d="{data}"/></svg>')
    return SVGCurveAdapter().convert_element(parsed.document.elements[0]).paths[0].segments[0]


def surface(identifier, origin_x, bowed=False):
    rows = [[PatchControlPoint(origin_x + column * 96,
                               180 + (48 if bowed and column == 1 else 0),
                               32 + row * 96, column / 2, row / 2)
             for column in range(3)] for row in range(3)]
    return PatchSurface(identifier, identifier, "_emptyname", rows,
                        structural_role=PatchStructuralRole.DECORATIVE)


def main():
    hull = Room("patch_test_hull", 0, 0, 0, 1500, 560, 384, wall_thickness=16)
    adapter = ParametricCurvePatchAdapter()
    patches = [surface("planar_patch", 100), surface("bowed_patch", 430, True)]
    patches.append(adapter.vertical_wall(
        curve("M900 120 A150 150 0 0 1 750 270", "arc"), 32, 320,
        patch_id="arc_wall_patch", source_object_id="m7_6_arc"))
    patches.append(adapter.vertical_wall(
        curve("M1080 130 C1160 300 1280 20 1380 230", "bezier"), 32, 320,
        patch_id="bezier_wall_patch", source_object_id="m7_6_bezier"))
    output = ROOT / "examples/generated/dmd_m7_6_patch_foundation.map"
    Doom3MapExporter().export_project(Project("DMD M7.6", rooms=[hull], patches=patches), output)
    print(output)


if __name__ == "__main__":
    main()
