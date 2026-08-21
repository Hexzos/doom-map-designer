"""Generate the comparative M7.7 brush-only / hybrid reference map."""

from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from dmd.core.curve_resolution import CurveResolutionPolicy
from dmd.core.hybrid import HybridCurveGenerator
from dmd.core.level import Level
from dmd.core.project import Project
from dmd.exporters.doom3_map_exporter import Doom3MapExporter
from dmd.importers.svg_curve_adapter import SVGCurveAdapter
from dmd.importers.svg_importer import SVGDocumentParser
from dmd.objects.corridor import Corridor
from dmd.objects.room import Room


POLICY = CurveResolutionPolicy(min_segment_length=4, max_segments_per_curve=24)


def path(data, identifier):
    parsed = SVGDocumentParser().parse_string(f'<svg><path id="{identifier}" d="{data}"/></svg>')
    return SVGCurveAdapter().convert_element(parsed.document.elements[0]).paths[0]


def room(identifier, data):
    return Room.from_boundary_path(identifier, path(data, identifier), 0, 192,
                                   POLICY, wall_thickness=4)


def corridor(identifier, data):
    return Corridor.from_centerline(identifier, path(data, identifier), 64, 0, 160,
                                    POLICY, wall_thickness=4)


def main():
    rooms = [
        room("room_brush_rounded", "M40 40 L240 40 A80 80 0 0 1 320 120 L320 240 A80 80 0 0 1 240 320 L40 320 Z"),
        room("room_hybrid_rounded", "M440 40 L640 40 A80 80 0 0 1 720 120 L720 240 A80 80 0 0 1 640 320 L440 320 Z"),
        room("room_hybrid_circle", "M1040 40 A140 140 0 1 1 760 40 A140 140 0 1 1 1040 40 Z"),
    ]
    corridors = [
        corridor("corridor_brush_arc", "M160 500 A180 180 0 0 1 340 680"),
        corridor("corridor_hybrid_arc", "M560 500 A180 180 0 0 1 740 680"),
        corridor("corridor_hybrid_bezier", "M900 560 C1040 390 1190 750 1360 540"),
    ]
    generator = HybridCurveGenerator()
    patches = []
    patches.extend(generator.for_room(rooms[1]).patches)
    patches.extend(generator.for_room(rooms[2]).patches)
    patches.extend(generator.for_corridor(corridors[1]).patches)
    patches.extend(generator.for_corridor(corridors[2]).patches)
    level = Level("M7.7", rooms=rooms, corridors=corridors)
    output = ROOT / "examples/generated/dmd_m7_7_hybrid_curves.map"
    Doom3MapExporter().export_project(Project("DMD M7.7", levels=[level], patches=patches), output)
    print(output)


if __name__ == "__main__":
    main()
