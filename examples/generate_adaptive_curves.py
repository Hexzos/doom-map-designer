"""Generate the M7.3 moderate-resolution brush reference map."""

from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from dmd.core.curve_resolution import AdaptiveCurveResolver, CurveQuality, CurveResolutionPolicy
from dmd.core.level import Level
from dmd.core.project import Project
from dmd.exporters.doom3_map_exporter import Doom3MapExporter
from dmd.importers.svg_curve_adapter import SVGCurveAdapter
from dmd.importers.svg_importer import SVGDocumentParser
from dmd.objects.room import Room
from dmd.objects.solid import Solid


def main():
    source = ROOT / "examples" / "svg" / "dmd_m7_3_adaptive_curves.svg"
    parsed = SVGDocumentParser().parse_file(source)
    if not parsed.ok:
        raise ValueError(parsed.errors)
    resolver = AdaptiveCurveResolver(CurveResolutionPolicy(
        quality=CurveQuality.LOW, min_segment_length=8,
        max_segments_per_curve=32, max_segments_per_path=96,
    ))
    adapter = SVGCurveAdapter.for_document(parsed.document)
    footprints = {
        element.id: adapter.convert_element(element).paths[0].evaluate(resolver)
        for element in parsed.document.elements
    }
    level = Level("M7.3", rooms=[
        Room.from_footprint("Room A - rounded rectangle", footprints["rounded_room"], 16, 256),
        Room.from_footprint("Room B - circle", footprints["circle_room"], 16, 256),
        Room.from_footprint("Room C - mixed arc", footprints["mixed_room"], 16, 256),
        Room.from_footprint("Room D - Bezier", footprints["bezier_room"], 16, 256),
    ], solids=[Solid("Solid A - ellipse", footprints["ellipse_solid"], 16, 192)])
    output = ROOT / "examples" / "generated" / "dmd_m7_3_adaptive_curves.map"
    Doom3MapExporter().export_project(Project("DMD M7.3", levels=[level]), output)
    print(output)


if __name__ == "__main__":
    main()
