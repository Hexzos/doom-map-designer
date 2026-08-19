"""Generate a reference map containing only safely repaired closed examples."""

from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from dmd.core.boundary import BoundaryPoint, LinearSegment
from dmd.core.level import Level
from dmd.core.project import Project
from dmd.core.topology_repair import TopologyDraft, TopologyGapAnalyzer, require_extrusion_safe
from dmd.exporters.doom3_map_exporter import Doom3MapExporter
from dmd.objects.room import Room


def segment(name, a, b):
    return LinearSegment(name, BoundaryPoint(f"{name}:a", *a), BoundaryPoint(f"{name}:b", *b))


def repaired_rectangle():
    draft = TopologyDraft("rectangle-repair", [
        segment("r0", (0, 0), (511.8, 0)),
        segment("r1", (512, .2), (512, 512)),
        segment("r2", (512, 512), (0, 512)),
        segment("r3", (0, 512), (0, 0)),
    ])
    return require_extrusion_safe(TopologyGapAnalyzer().analyze(draft, auto_repair=True))


def repaired_rhombus():
    draft = TopologyDraft("rhombus-repair", [
        segment("d0", (896, 1024), (1151.8, 768.2)),
        segment("d1", (1152.2, 768.2), (1408, 1024)),
        segment("d2", (1408, 1024), (1152, 1280)),
        segment("d3", (1152, 1280), (896, 1024)),
    ])
    return require_extrusion_safe(TopologyGapAnalyzer().analyze(draft, auto_repair=True))


def main():
    level = Level("M7.1B", rooms=[
        Room.from_footprint("orthogonal repaired Room", repaired_rectangle(), 16, 256),
        Room.from_footprint("angular repaired Room", repaired_rhombus(), 16, 256),
    ])
    output = ROOT / "examples" / "generated" / "dmd_m7_1b_gap_repair.map"
    Doom3MapExporter().export_project(Project("DMD M7.1B", levels=[level]), output)
    print(output)


if __name__ == "__main__":
    main()
