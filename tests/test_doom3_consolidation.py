import json
from pathlib import Path
import sys

PROJECT_ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(PROJECT_ROOT/"src"));sys.path.insert(0,str(PROJECT_ROOT/"tests"))

from dmd.tools.doom3_consolidation import distribution, grid_alignment, reliability, run_d4
from dmd.tools.doom3_semantics import run_d2
from test_doom3_semantics import fixture


def test_distribution_percentiles_modes_map_coverage_and_outliers():
    records=[{"map":"a","v":v} for v in (8,8,16,16,16,32,1024)]+[{"map":"b","v":16}]
    result=distribution(records,"v")
    assert result["statistics"]["median"]==16 and result["statistics"]["p25"]==14
    assert result["frequencies"][0]["value"]==16 and result["frequencies"][0]["map_count"]==2
    assert any(item["value"]==1024 for item in result["outliers"])
    assert distribution([],"v")["status"]=="INSUFFICIENT_EVIDENCE"


def test_grid_alignment_is_axis_specific_and_reliability_is_explicit():
    records=[{"bounds_min_x":"0","bounds_max_x":"16","bounds_min_y":"1","bounds_max_y":"17","bounds_min_z":"8","bounds_max_z":"24"}]
    grids=grid_alignment(records)
    assert grids["x"]["16"]["percentage"]==100 and grids["y"]["16"]["percentage"]==0
    assert reliability("door_opening",33)["reliability"]=="LOW RELIABILITY"
    assert reliability("room",868)["human_sample_size"]==120


def test_d4_integration_preserves_recommendation_and_deck_boundaries(tmp_path):
    root,d2=fixture(tmp_path);run_d2(root,d2)
    (d2/"grid_statistics.json").write_text(json.dumps({"raw":"fixture"}))
    d3=tmp_path/"d3";d3.mkdir();(d3/"stacked_architecture_summary.json").write_text(json.dumps({
        "campaign_maps_with_stacking":1,"stack_candidates":1,"depth_distribution":{"2_layer":1,"3_layer":0,"4_layer":0,"5_plus_layer":0},
        "maximum_observed_local_stack_depth":2,"common_vertical_separations":[{"value":32,"count":1}],"common_clear_heights":[{"value":160,"count":2}],
        "irregular_footprint_stacks":0,"large_horizontal_structures_spanning_smaller_regions":0,"vertical_connections_detected":0,"confidence":{"MEDIUM":1}}))
    d31=tmp_path/"d31"; (d31/"results").mkdir(parents=True);(d31/"results"/"human_review_attestation.json").write_text(json.dumps({"review_outcome":"OK","critical_systematic_failures_observed":False}))
    output=tmp_path/"d4";report=tmp_path/"report.md";summary=run_d4(d2,d3,d31,output,report)
    assert summary["recommended_records"]==0 and summary["dmd_deck_semantics"]==0
    assert summary["ready_for_d5"] is True and report.exists()
    expected={"room_statistics.json","corridor_statistics.json","door_statistics.json","stair_statistics.json","step_statistics.json","platform_statistics.json","structural_thickness.json","grid_conventions.json","vertical_statistics.json","stacked_architecture_statistics.json","patch_statistics.json","dimensional_relationships.json","consolidated_evidence.json","d4_summary.json"}
    assert expected=={path.name for path in output.iterdir()}
    evidence=json.loads((output/"consolidated_evidence.json").read_text())
    assert all(item["authority"]=="MEASURED" and "recommended" not in item for item in evidence)
