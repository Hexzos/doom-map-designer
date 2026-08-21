"""Generate the deterministic, non-geometric M8.7 release-readiness report."""

from __future__ import annotations

import json
from pathlib import Path


REPORT = {
    "milestone": "M8.7",
    "release": "Alpha 0.0.3",
    "system_inventory": [
        {"milestone": "M8.0", "capability": "vertical architecture foundation", "status": "PASS"},
        {"milestone": "M8.1", "capability": "height and authoring profiles", "status": "PASS"},
        {"milestone": "M8.2", "capability": "Deck regions", "status": "PASS"},
        {"milestone": "M8.3", "capability": "local, nested, and stacked Decks", "status": "PASS"},
        {"milestone": "M8.4", "capability": "vertical connector scaffolds and floating stairs", "status": "PASS"},
        {"milestone": "M8.5", "capability": "source-independent Deck import planning", "status": "PASS"},
        {"milestone": "M8.6", "capability": "local connector placement and reservations", "status": "PASS"},
        {"milestone": "M8.7", "capability": "consolidation and release gate", "status": "PASS"},
    ],
    "profile_summary": {
        "primary_structural_grid": 16,
        "complex_structural_grid": 8,
        "adaptive_policy": "16_TO_8",
        "fine_precision_warning_at_or_below": 4,
        "guided_clear_heights": [128, 144, 160, 192, 256],
        "guided_structural_thicknesses": [8, 16, 32],
        "custom_safe_values": True,
    },
    "deck_summary": {
        "identity_independent_from_base_z": True,
        "multiple_local_regions": True,
        "same_xy_at_different_z": True,
        "different_local_heights": True,
        "global_hierarchy_implied": False,
    },
    "import_planning_summary": {
        "source_independent": True,
        "sequence": ["ANALYZE", "PLAN", "REVIEW_OR_AUTO", "COMMIT"],
        "analysis_mutates_project": False,
        "blocked_plan_commits": False,
        "modes": ["AUTO_ABOVE", "AUTO_BELOW", "CUSTOM_Z", "KEEP_EXISTING"],
        "broad_phase": "AABB",
        "narrow_phase": "POLYGON_REGION_OVERLAP",
    },
    "connector_planning_summary": {
        "sequence": ["ConnectorCandidate", "ConnectorPlacementPlan", "ConnectorReservation", "Commit"],
        "candidate_scope": "LOCAL_REGION_PAIR",
        "planning_mutates_project": False,
        "reservation_exports_solid": False,
        "stair_strategy": "FLOATING_TREADS",
        "runtime_movers_generated": False,
    },
    "invariants_checked": [
        "DECK_NOT_GLOBAL_FLOOR_NUMBER",
        "DECK_IDENTITY_NOT_BASE_Z",
        "LOCAL_DISCONNECTED_REGIONS_SUPPORTED",
        "HEIGHT_THICKNESS_GRID_INDEPENDENT",
        "CONNECTOR_REQUIRES_EXPLICIT_INTENT",
        "PLANNING_IS_NON_MUTATING",
        "RESERVATION_IS_NOT_PHYSICAL_GEOMETRY",
        "FLOATING_STAIR_UNDERSIDE_OPEN",
        "LIFT_SHAFT_IS_ARCHITECTURAL_SCAFFOLD",
        "MOVING_PLATFORM_IS_ARCHITECTURAL_SCAFFOLD",
        "DMD_SEMANTICS_DIFFER_FROM_MAP_SEMANTICS",
    ],
    "regression_status": {
        "baseline_passed": 732,
        "tests_added": 6,
        "final_passed": 738,
        "M1_M6": "PASS",
        "M7_6": "PASS",
        "M7_7": "PASS",
        "M8_0": "PASS",
        "M8_1": "PASS",
        "M8_2": "PASS",
        "M8_3": "PASS",
        "M8_4": "PASS",
        "M8_5": "PASS",
        "M8_6": "PASS",
        "failures": 0,
    },
    "geometry_change_status": {
        "physical_generated_geometry_changed": False,
        "brush_topology_changed": False,
        "extrusion_or_hollow_changed": False,
    },
    "map_writer_change_status": {"changed": False, "compatible": True},
    "engine_validation_decision": {
        "required": False,
        "reason": "M8.7 changes only tests, documentation, release metadata, and a JSON report.",
        "validation_map_generated": False,
    },
    "known_limitations": [
        "No production generic SVG parser or Room/Corridor classifier",
        "No official SVG semantic contract or authoring templates",
        "No GUI, Brush Mode UI, or 3D Mode",
        "No .dmd project serialization",
        "No DoorOpening system or generalized automatic CSG openings",
        "Initial straight-stair placement is cardinal and reservations use conservative AABBs",
        "Lift/Shaft and MovingPlatform are non-functional architectural scaffolds",
        "No runtime scripts, AAS guarantees, Material Browser, texture import, or OBJ import",
    ],
    "release_readiness": {
        "status": "PASS",
        "version": "0.0.3",
        "tag_convention": "alpha-0.0.x",
        "recommended_tag": "alpha-0.0.3",
        "remote_push_performed": False,
    },
}


def render_report() -> str:
    return json.dumps(REPORT, indent=2, ensure_ascii=False) + "\n"


def main() -> Path:
    output = Path(__file__).resolve().parent / "generated" / "dmd_m8_7_release_readiness.json"
    output.write_text(render_report(), encoding="utf-8")
    print(output)
    return output


if __name__ == "__main__":
    main()
