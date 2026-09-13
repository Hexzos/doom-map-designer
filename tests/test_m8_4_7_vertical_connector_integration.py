from pathlib import Path
import copy
import json
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "tests" / "support"))

from dmd.core.composite_staircase import CompositeStaircase
from dmd.core.connector_validation import validate_connectors
from dmd.core.lift import LiftConnector
from dmd.core.moving_platform import MovingPlatformConnector
from dmd.core.straight_staircase import StraightStaircase
from dmd.exporters.doom3_map_exporter import Doom3MapExporter
from generate_vertical_connector_integration import SAFE_MATERIAL, build_integration


def test_complete_connector_families_and_three_decks_coexist():
    _, level, relationships, connectors, _, validation, report = build_integration()
    assert [deck.id for deck in level.decks] == ["lower", "middle", "upper"]
    assert [deck.reference_z for deck in level.decks] == [0, 192, 384]
    assert relationships.stacks[0].deck_ids == ("lower", "middle", "upper")
    assert sum(isinstance(item, StraightStaircase) for item in connectors) == 1
    assert sum(isinstance(item, CompositeStaircase) for item in connectors) == 1
    assert sum(isinstance(item, LiftConnector) for item in connectors) == 1
    assert sum(isinstance(item, MovingPlatformConnector) for item in connectors) == 1
    assert validation.summary.connectors_checked == 4
    assert report["reserved_spaces_exported_as_solids"] is False


def test_project_validation_has_no_errors_or_reserved_conflicts():
    _, _, _, _, _, validation, _ = build_integration()
    assert validation.summary.errors == 0
    assert validation.summary.warnings == 0
    assert validation.cross_connector_diagnostics == ()
    assert all(result.valid for result in validation.results)


def test_reserved_spaces_are_distinct_and_not_geometry_generators():
    project, _, _, connectors, _, _, _ = build_integration()
    generated_count = len(project.generate_brushes())
    expected = sum(len(item.generate_brushes()) for item in connectors)
    architecture_count = generated_count - expected
    assert architecture_count > 0
    assert all(not hasattr(result, "generate_brushes") for result in
               validate_connectors(connectors).results)


def test_deck_relationships_and_connector_deck_context_are_preserved():
    _, _, _, connectors, _, _, report = build_integration()
    assert {(item.connector.source_anchor.deck_id, item.connector.target_anchor.deck_id)
            for item in connectors} == {("lower", "middle"), ("middle", "upper"), ("lower", "upper")}
    assert len(report["deck_relationships"]) == 3
    assert all(relation["z_relation"] != "OVERLAPPING" for relation in report["deck_relationships"])


def test_validation_is_non_mutating_and_does_not_change_export(tmp_path):
    project, level, relationships, connectors, hosts, _, _ = build_integration()
    before_state = copy.deepcopy((level.decks, relationships.stacks, connectors))
    before = tmp_path / "before.map"; after = tmp_path / "after.map"
    Doom3MapExporter().export_project(project, before)
    validate_connectors(connectors, hosts=hosts)
    Doom3MapExporter().export_project(project, after)
    assert before.read_bytes() == after.read_bytes()
    assert (level.decks, relationships.stacks, connectors) == before_state


def test_integration_map_syntax_worldspawn_brushes_and_materials(tmp_path):
    project, _, _, connectors, _, _, _ = build_integration()
    path = tmp_path / "integration.map"
    Doom3MapExporter().export_project(project, path)
    source = path.read_text(encoding="utf-8")
    assert source.startswith("Version 2\n")
    assert source.count('"classname" "worldspawn"') == 1
    assert source.count("brushDef3") == len(project.generate_brushes())
    assert source.count("// entity ") == 3
    assert '"classname" "info_player_start"' in source
    assert '"classname" "light"' in source
    assert SAFE_MATERIAL in source
    assert "func_mover" not in source and "trigger" not in source
    assert sum(len(item.generate_brushes()) for item in connectors) > 0
    assert source.count("{") == source.count("}")


def test_debug_semantics_remain_typed_not_anonymous_brushes():
    _, _, _, _, _, _, report = build_integration()
    assert [item["type"] for item in report["connectors"]] == ["STAIRCASE", "STAIRCASE", "LIFT", "MOVING_PLATFORM"]
    assert "straight_stair" in report["connectors"][0]
    assert "composite_stair" in report["connectors"][1]
    assert len(report["connectors"][2]["lift"]["stops"]) == 3
    assert "swept_volume" in report["connectors"][3]["moving_platform"]


def test_debug_report_is_json_serializable_and_deterministic():
    first = build_integration()[-1]; second = build_integration()[-1]
    assert json.dumps(first, sort_keys=True) == json.dumps(second, sort_keys=True)
