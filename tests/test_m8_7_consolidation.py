"""M8.7 release-gate coverage for cross-system architectural contracts."""

from pathlib import Path
import json
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from dmd.core.connector_placement import (
    CardinalOrientation,
    ConnectorIntent,
    ConnectorIntentMode,
    ConnectorPlacementPlanner,
    LayoutBounds2D,
    PlacementStatus,
    PlannedConnectorType,
)
from dmd.core.deck_import import (
    DeckAssignmentMode,
    DeckImportPlanner,
    IncomingLayout,
    VerticalPlacementMode,
)
from dmd.core.deck_region import DeckRegion
from dmd.core.footprint import Footprint2D, Point2D
from dmd.core.level import Level
from dmd.core.straight_staircase import StraightStaircase


def rectangle(x1, y1, x2, y2):
    return Footprint2D(points=[Point2D(x1, y1), Point2D(x2, y1),
                              Point2D(x2, y2), Point2D(x1, y2)])


def commit_layout(planner, identifier, deck, z, bounds, *, height=128, thickness=16):
    layout = IncomingLayout(identifier, (rectangle(*bounds),), base_z=z,
                            clear_height=height, structural_thickness=thickness)
    plan = planner.analyze(layout, DeckAssignmentMode.EXPLICIT, deck)
    return planner.commit(layout, plan)


def integrated_scene():
    level = Level("m8_7", decks=[DeckRegion("deck_1", "Deck 1"),
                                 DeckRegion("deck_3", "Deck 3")])
    imports = DeckImportPlanner(level)
    commit_layout(imports, "region_a", "deck_1", 0, (0, 0, 256, 256), height=128)
    commit_layout(imports, "region_b", "deck_1", 32, (768, 0, 1024, 256), height=192,
                  thickness=8)

    upper = IncomingLayout("upper_local", (rectangle(0, 0, 256, 256),),
                           clear_height=144, structural_thickness=16)
    upper_plan = imports.analyze(upper, DeckAssignmentMode.AUTO,
                                 placement_mode=VerticalPlacementMode.AUTO_ABOVE)
    imports.commit(upper, upper_plan)

    custom = IncomingLayout("custom_region", (rectangle(1536, 0, 1792, 256),),
                            base_z=400, clear_height=160, structural_thickness=32)
    custom_plan = imports.analyze(custom, DeckAssignmentMode.EXPLICIT, "deck_3",
                                  placement_mode=VerticalPlacementMode.CUSTOM_Z)
    imports.commit(custom, custom_plan)
    return level, upper_plan, custom_plan


def staircase_intent(identifier="stairs"):
    return ConnectorIntent(
        identifier,
        ConnectorIntentMode.EXPLICIT,
        PlannedConnectorType.STAIRCASE,
        source_region="region_a:0",
        target_region="upper_local:0",
        preferred_xy=(0, 32),
        orientation=CardinalOrientation.POS_X,
        available_footprint=LayoutBounds2D(0, 240, 0, 64),
    )


def semantic_snapshot(level):
    return (
        tuple((deck.id, deck.name, deck.reference_z) for deck in level.decks),
        tuple((item.layout.id, item.deck_id, item.base_z, item.clear_height,
               item.structural_thickness, item.structural_bounds)
              for item in level.incoming_layouts),
        tuple(level.connector_records),
        tuple(level.connector_reservations),
        tuple(level.generate_brushes()),
    )


def test_cross_system_scene_preserves_deck_identity_locality_and_vertical_policy():
    level, upper_plan, custom_plan = integrated_scene()
    committed = {item.layout.id: item for item in level.incoming_layouts}
    assert [deck.id for deck in level.decks] == ["deck_1", "deck_3", "deck_2"]
    assert committed["region_a"].deck_id == committed["region_b"].deck_id == "deck_1"
    assert committed["region_a"].base_z == 0 and committed["region_b"].base_z == 32
    assert committed["upper_local"].deck_id == "deck_2"
    assert upper_plan.vertical_placement_mode is VerticalPlacementMode.AUTO_ABOVE
    assert upper_plan.relevant_conflicting_regions == ("region_a",)
    assert custom_plan.proposed_base_z == 400


def test_analysis_and_connector_planning_are_non_mutating():
    level, _, _ = integrated_scene()
    before = semantic_snapshot(level)
    imports = DeckImportPlanner(level)
    probe = IncomingLayout("probe", (rectangle(0, 0, 64, 64),))
    imports.analyze(probe, DeckAssignmentMode.AUTO)
    connectors = ConnectorPlacementPlanner(level)
    intent = staircase_intent()
    connectors.plan(intent, connectors.discover(intent)[0])
    assert semantic_snapshot(level) == before


def test_local_candidate_excludes_disconnected_same_deck_region():
    level, _, _ = integrated_scene()
    planner = ConnectorPlacementPlanner(level)
    candidates = planner.discover(ConnectorIntent("auto", ConnectorIntentMode.AUTO))
    pairs = {(item.source_region, item.target_region) for item in candidates}
    assert ("region_a:0", "upper_local:0") in pairs
    assert ("region_b:0", "upper_local:0") not in pairs
    assert ("upper_local:0", "region_b:0") not in pairs


def test_valid_floating_stair_commit_only_adds_semantic_reservation():
    level, _, _ = integrated_scene()
    planner = ConnectorPlacementPlanner(level)
    intent = staircase_intent()
    plan = planner.plan(intent, planner.discover(intent)[0])
    brushes_before = level.generate_brushes()
    record = planner.commit(plan)
    assert plan.status is PlacementStatus.VALID
    assert isinstance(record.semantic_connector, StraightStaircase)
    assert level.generate_brushes() == brushes_before == []
    assert record.reservation.status == "COMMITTED"
    assert len(level.connector_reservations) == 1


def test_conflicting_reservation_is_blocked_without_project_mutation():
    level, _, _ = integrated_scene()
    planner = ConnectorPlacementPlanner(level)
    stair = staircase_intent()
    candidate = planner.discover(stair)[0]
    planner.commit(planner.plan(stair, candidate))
    before = semantic_snapshot(level)
    conflict = ConnectorIntent(
        "conflict", ConnectorIntentMode.EXPLICIT,
        PlannedConnectorType.MOVING_PLATFORM_SPACE,
        source_region="region_a:0", target_region="upper_local:0",
        preferred_xy=(32, 32), available_footprint=LayoutBounds2D(0, 64, 0, 64),
    )
    blocked = planner.plan(conflict, candidate)
    assert blocked.status is PlacementStatus.BLOCKED
    assert blocked.reservation_conflicts == ("reservation:stairs",)
    assert semantic_snapshot(level) == before


def test_release_readiness_artifact_is_ordered_and_records_no_engine_gate():
    report_path = ROOT / "tests"/"fixtures"/"legacy"/"generated" / "dmd_m8_7_release_readiness.json"
    report = json.loads(report_path.read_text(encoding="utf-8"))
    assert list(report) == [
        "milestone", "release", "system_inventory", "profile_summary",
        "deck_summary", "import_planning_summary", "connector_planning_summary",
        "invariants_checked", "regression_status", "geometry_change_status",
        "map_writer_change_status", "engine_validation_decision",
        "known_limitations", "release_readiness",
    ]
    assert report["release"] == "Alpha 0.0.3"
    assert report["engine_validation_decision"]["required"] is False
    assert report["release_readiness"]["status"] == "PASS"
    assert not (ROOT / "tests"/"fixtures"/"legacy"/"generated" / "dmd_m8_7_release_validation.map").exists()
