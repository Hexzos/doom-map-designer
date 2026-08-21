import json
from pathlib import Path
import sys

import pytest

PROJECT_ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(PROJECT_ROOT/"src"))

from dmd.tools.doom3_profile_synthesis import recommendation, run_d5, validate_profile, validate_recommendation


def test_recommendation_schema_and_insufficient_value_boundary():
    item=recommendation("GRID","GRID",8,"structural","HIGH","STABLE_RESEARCH_RECOMMENDATION",{"source":"D4"})
    validate_recommendation(item);assert item["authority"]=="DMD_RECOMMENDATION"
    with pytest.raises(ValueError):recommendation("DOOR","DOOR",96,"opening","INSUFFICIENT","INSUFFICIENT_EVIDENCE",{"source":"D4"})


def inputs(tmp_path):
    d4=tmp_path/"d4";d41=tmp_path/"d41";d4.mkdir();d41.mkdir()
    frequency=lambda values:{"frequencies":[{"value":v,"frequency":10,"map_count":5} for v in values],"statistics":{"map_coverage_count":5}}
    (d4/"room_statistics.json").write_text(json.dumps({"clear_height":frequency([160,128,192,256,144])}))
    (d4/"corridor_statistics.json").write_text(json.dumps({"clear_width":frequency([128,64,96,32,144]),"clear_height":frequency([192,256,160,128,168])}))
    (d4/"structural_thickness.json").write_text(json.dumps({"wall":frequency([8,16,32]),"floor":frequency([8,16,32]),"ceiling":frequency([8,16,32])}))
    (d4/"patch_statistics.json").write_text(json.dumps({"control_grid_frequency":[{"width":3,"height":3,"frequency":100},{"width":9,"height":3,"frequency":10},{"width":5,"height":3,"frequency":5},{"width":3,"height":5,"frequency":4},{"width":5,"height":7,"frequency":3}]}))
    (d4/"stacked_architecture_statistics.json").write_text(json.dumps({"stack_candidates":20}))
    (d41/"d4_1_summary.json").write_text(json.dumps({"ready_for_d5":True,"possible_d4_issues":{"MEDIUM":2}}))
    (d41/"d5_readiness.json").write_text(json.dumps({"SAFE_TO_INFORM_D5":["GRID"],"USE_WITH_CAUTION":["STACKED_ARCHITECTURE"],"INSUFFICIENT_FOR_D5":["DOORS"],"REQUIRES_REVIEW":["STEPS_STAIRS"]}))
    return d4,d41


def test_d5_generates_research_profile_without_runtime_or_prohibited_presets(tmp_path):
    d4,d41=inputs(tmp_path);profile_path=tmp_path/"profiles"/"doom3_dimensions.json";output=tmp_path/"d5";report=tmp_path/"d5.md"
    summary=run_d5(d4,d41,profile_path,output,report);profile=json.loads(profile_path.read_text())
    validate_profile(profile)
    assert summary["stable_door_opening_presets"]==0 and summary["stable_step_stair_presets"]==0
    assert profile["metadata"]["runtime_integrated"] is False and profile["safety"]["production_geometry_modified"] is False
    by_id={item["id"]:item for item in profile["recommendations"]}
    assert by_id["STRUCTURAL_GRID"]["value"]["recommended"]==[8,16]
    assert by_id["DOOR_CLEAR_OPENING"]["value"] is None and by_id["STEP_STAIR_PROFILE"]["value"] is None
    assert by_id["CONTROLLED_HOLLOW_SHELL"]["value"]=="NON_OVERLAPPING_TOUCHING_CONVEX_PIECES"
    assert report.exists() and (output/"synthesis_evidence.json").exists()


def test_profile_rejects_runtime_integration():
    profile={"metadata":{"runtime_integrated":True},"safety":{"stable_door_opening_presets":0,"stable_step_stair_presets":0},"recommendations":[]}
    with pytest.raises(ValueError):validate_profile(profile)
