"""Generate the M7.5 curved Corridor reference map."""

from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from dmd.core.curve_resolution import CurveQuality, CurveResolutionPolicy
from dmd.core.level import Level
from dmd.core.project import Project
from dmd.exporters.doom3_map_exporter import Doom3MapExporter
from dmd.importers.svg_object_materializer import SVGMaterializationDefaults
from dmd.importers.svg_parametric_corridors import import_svg_parametric_corridors


def main():
    source = ROOT / "examples" / "svg" / "dmd_m7_5_curved_corridors.svg"
    imported = import_svg_parametric_corridors(
        source,
        CurveResolutionPolicy(quality=CurveQuality.MEDIUM, min_segment_length=8,
                              max_segments_per_curve=32, max_segments_per_path=96),
        SVGMaterializationDefaults(wall_thickness=8),
    )
    if imported.diagnostics:
        raise ValueError([f"{item.source_element_id}: {item.code}: {item.message}" for item in imported.diagnostics])
    if len(imported.corridors) != 5:
        raise ValueError(f"Expected 5 curved Corridors, received {len(imported.corridors)}")
    level = Level("M7.5", corridors=imported.corridors)
    output = ROOT / "examples" / "generated" / "dmd_m7_5_curved_corridors.map"
    Doom3MapExporter().export_project(Project("DMD M7.5", levels=[level]), output)
    print(output)


if __name__ == "__main__":
    main()
