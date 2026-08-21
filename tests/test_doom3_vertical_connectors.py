from pathlib import Path
import sys

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from dmd.tools.doom3_vertical_connectors import (
    classify_mover, detect_landings, refine_stair, travel_from_spawnargs,
    validate_evidence_record,
)


def step(identifier, x, z, width=64, run=16, **extra):
    return {"candidate_id": identifier, "min_x": x, "max_x": x+run,
            "min_y": 0, "max_y": width, "top_z": z, **extra}


def candidate(*ids):
    return {"candidate_id": "stair:test", "map": "test.map",
            "step_candidate_ids": list(ids)}


def test_stair_requires_sequential_adjacency_constant_rise_run_and_width():
    steps = {f"s{i}": step(f"s{i}", i*16, i*8) for i in range(5)}
    result = refine_stair(candidate(*steps), steps)
    assert result["classification"] == "STAIRCASE"
    assert result["step_rise"] == 8
    assert result["step_run"] == 16
    assert result["stair_width"] == 64
    assert result["rise_regularity"] and result["run_regularity"]


def test_stair_rejects_unrelated_elevations():
    steps = {"a": step("a", 0, 0), "b": step("b", 200, 8),
             "c": step("c", 16, 100)}
    assert refine_stair(candidate(*steps), steps)["classification"] == "REJECTED"


def test_stair_explicitly_excludes_ladder_signal():
    steps = {f"s{i}": step(f"s{i}", i*16, i*8, semantic="ladder_rung") for i in range(3)}
    assert refine_stair(candidate(*steps), steps)["classification"] == "EXCLUDED"


def test_landing_detection_separates_deep_surface():
    surfaces = [step("ordinary", 0, 0), step("landing", 16, 8, run=32)]
    assert [item["candidate_id"] for item in detect_landings(surfaces, 16)] == ["landing"]


def test_lift_requires_entity_geometry_and_vertical_travel_correlation():
    entity = {"classname": "func_elevator", "name": "cargo_lift"}
    assert classify_mover(entity, True, 256)["classification"] == "LIFT"
    assert classify_mover(entity, False, 256)["classification"] == "UNRESOLVED"
    assert classify_mover(entity, True, None)["classification"] == "UNRESOLVED"


def test_moving_platform_classification_and_travel_measurement():
    entity = {"classname": "func_mover", "name": "access_platform", "travel_z": "192"}
    travel, _ = travel_from_spawnargs(entity)
    assert travel == 192
    assert classify_mover(entity, True, travel)["classification"] == "MOVING_PLATFORM"


def test_mover_excludes_cinematic_and_ladder_context():
    entity = {"classname": "func_mover", "name": "cinematic_ladder_platform"}
    assert classify_mover(entity, True, 128)["classification"] == "EXCLUDED"


def test_unrelated_distance_spawnargs_do_not_fabricate_travel():
    assert travel_from_spawnargs({"s_maxdistance": "1024", "light_radius": "300"})[0] is None


def test_evidence_label_and_cross_validation_schema():
    validate_evidence_record({"evidence_label": "MEASURED_DOOM3",
                              "relationship": "PARTIALLY_SUPPORTS"})
    with pytest.raises(ValueError, match="evidence_label"):
        validate_evidence_record({"evidence_label": "CERTAIN"})
    with pytest.raises(ValueError, match="relationship"):
        validate_evidence_record({"evidence_label": "UNCONFIRMED",
                                  "relationship": "AGREES"})

