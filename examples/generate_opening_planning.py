"""Generate the deterministic M9 report and the single physical checkpoint map."""

from dataclasses import asdict
from enum import Enum
from pathlib import Path
import json
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from dmd.core.level import Level
from dmd.core.opening_planning import (
    OpeningIntent, OpeningIntentMode, OpeningPlanner, OpeningType,
)
from dmd.core.project import Project
from dmd.exporters.doom3_map_exporter import Doom3MapExporter
from dmd.objects.corridor import Corridor
from dmd.objects.opening import Opening, WallSide
from dmd.objects.room import Room


def enum_value(value):
    if isinstance(value, Enum):
        return value.value
    raise TypeError(type(value).__name__)


def scene(*, room_height=192, corridor_height=128, corridor_x=None, deck="main"):
    room = Room("room", 0, 0, 0, 512, 512, room_height, deck_id=deck)
    corridor = Corridor("corridor", corridor_x if corridor_x is not None else room.bounds.max_x,
                        160, 0, 192, 384, corridor_height, orientation="x",
                        end_cap=True, deck_id=deck)
    return Level("m9", rooms=[room], corridors=[corridor])


def evaluate(identifier, opening_type=OpeningType.PASSAGE, **kwargs):
    level = scene(room_height=kwargs.pop("room_height", 192),
                  corridor_height=kwargs.pop("corridor_height", 128),
                  corridor_x=kwargs.pop("corridor_x", None),
                  deck=kwargs.pop("deck", "main"))
    if kwargs.pop("different_deck", False):
        level.corridors[0].deck_id = "other"
    opening_intent = OpeningIntent(identifier, OpeningIntentMode.EXPLICIT, opening_type,
                                   "room", "corridor", **kwargs)
    planner = OpeningPlanner(level)
    candidate = planner.discover(opening_intent)[0]
    plan = planner.plan(opening_intent, candidate)
    csg = planner.preview_csg(plan)
    return level, {
        "scenario": identifier,
        "candidate": asdict(candidate),
        "plan": asdict(plan),
        "affected_wall": [asdict(item) for item in plan.affected_walls],
        "cut_volume": None if plan.cut_volume is None else asdict(plan.cut_volume),
        "replacement_pieces": [list(item.replacement_roles) for item in csg],
        "csg_status": [item.status for item in csg],
        "status": plan.status,
        "diagnostics": [asdict(item) for item in plan.diagnostics],
    }


def build_report():
    cases = []
    for args, kwargs in [
        (("room_corridor",), {}),
        (("door_space", OpeningType.DOOR_SPACE), {"width": 128, "height": 128}),
        (("window_space", OpeningType.WINDOW_SPACE), {"width": 128, "height": 64, "sill_height": 32}),
        (("blocked",), {"width": 256}),
        (("ambiguous_overlap",), {"corridor_x": 400}),
        (("different_heights",), {"room_height": 192, "corridor_height": 96, "height": 96}),
        (("different_deck_overlap",), {"different_deck": True}),
    ]:
        _, data = evaluate(*args, **kwargs); cases.append(data)

    conflict_level = scene(room_height=192, corridor_height=192)
    conflict_level.rooms[0].openings[WallSide.EAST] = [Opening("existing", 184, 64, 0, 128)]
    conflict_intent = OpeningIntent("transaction_abort", OpeningIntentMode.EXPLICIT,
                                    OpeningType.PASSAGE, "room", "corridor", width=64)
    conflict_planner = OpeningPlanner(conflict_level)
    conflict_candidate = conflict_planner.discover(conflict_intent)[0]
    conflict_plan = conflict_planner.plan(conflict_intent, conflict_candidate)
    cases.append({
        "scenario": "transaction_abort", "candidate": asdict(conflict_candidate),
        "plan": asdict(conflict_plan), "affected_wall": [asdict(v) for v in conflict_plan.affected_walls],
        "cut_volume": None if conflict_plan.cut_volume is None else asdict(conflict_plan.cut_volume),
        "replacement_pieces": [], "csg_status": [], "status": conflict_plan.status,
        "diagnostics": [asdict(v) for v in conflict_plan.diagnostics],
        "original_geometry_preserved": True,
    })
    return {
        "milestone": "M9",
        "pipeline": ["OpeningIntent", "OpeningCandidate", "OpeningPlan", "VALIDATE", "COMMIT"],
        "csg_mode": "STRUCTURAL_CSG",
        "svg_overlap_automatically_performs_csg": False,
        "gui_dependency": False,
        "cases": cases,
    }


def build_checkpoint():
    level = scene(room_height=192, corridor_height=192)
    opening_intent = OpeningIntent("checkpoint_passage", OpeningIntentMode.EXPLICIT,
                                   OpeningType.PASSAGE, "room", "corridor",
                                   width=128, height=160)
    planner = OpeningPlanner(level)
    plan = planner.plan(opening_intent, planner.discover(opening_intent)[0])
    planner.commit(plan)
    return Project("DMD M9 Opening Integration", levels=[level])


if __name__ == "__main__":
    output = ROOT / "examples" / "generated"
    report_path = output / "dmd_m9_opening_planning.json"
    map_path = output / "dmd_m9_opening_integration.map"
    report_path.write_text(json.dumps(build_report(), indent=2, default=enum_value) + "\n", encoding="utf-8")
    Doom3MapExporter().export_project(build_checkpoint(), map_path)
    print(report_path)
    print(map_path)
