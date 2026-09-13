import json
from pathlib import Path
import sys

import pytest

PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT / "src"))
sys.path.insert(0, str(PROJECT_ROOT / "tests"))

from dmd.tools.doom3_semantics import run_d2
from dmd.tools.doom3_validation import (
    deterministic_sample, read_jsonl, review_metrics, review_record, run_d3,
    stacked_candidates, transition_validation, validate_record, write_jsonl,
)
from test_doom3_semantics import fixture


def candidate(identity, confidence="LOW", map_name="m"):
    return {"candidate_id":identity,"map":map_name,"semantic_type":"ROOM_VOLUME",
            "confidence":confidence,"evidence":"synthetic","diagnostics":"test"}


def test_sampling_is_deterministic_and_covers_confidence_and_maps():
    records=[candidate(f"c{i}",("HIGH","MEDIUM","LOW")[i%3],f"m{i%4}") for i in range(30)]
    first=deterministic_sample(records,10,("map","confidence"))
    second=deterministic_sample(list(reversed(records)),10,("map","confidence"))
    assert [item["candidate_id"] for item in first]==[item["candidate_id"] for item in second]
    assert {item["confidence"] for item in first}=={"HIGH","MEDIUM","LOW"}
    assert {item["map"] for item in first}=={"m0","m1","m2","m3"}
    assert deterministic_sample([],10,("map",))==[]


def test_validation_schema_transitions_and_reclassification():
    record=review_record("room",candidate("c1"),"room_candidates.csv")
    validate_record(record)
    confirmed=transition_validation(record,"CONFIRMED",reason="visible playable enclosure")
    assert confirmed["validation_state"]=="CONFIRMED" and record["validation_state"]=="UNREVIEWED"
    changed=transition_validation(record,"RECLASSIFIED",new_class="TECHNICAL_SPACE",notes="reviewed")
    assert changed["original_class"]=="ROOM_VOLUME" and changed["new_class"]=="TECHNICAL_SPACE"
    with pytest.raises(ValueError): transition_validation(record,"INVALID")
    with pytest.raises(ValueError): transition_validation(record,"RECLASSIFIED")


def test_review_statistics_zero_division_and_grouping_inputs():
    records=[review_record("room",candidate("a"),"room_candidates.csv"),review_record("room",candidate("b"),"room_candidates.csv")]
    empty=review_metrics([]); untouched=review_metrics(records)
    assert empty["sample_size"]==0 and empty["confirmation_rate"] is None
    assert untouched["unreviewed"]==2 and untouched["confirmation_rate"] is None
    reviewed=[transition_validation(records[0],"CONFIRMED"),transition_validation(records[1],"REJECTED")]
    assert review_metrics(reviewed)["confirmation_rate"]==.5


def test_jsonl_serialization_round_trip(tmp_path):
    path=tmp_path/"records.jsonl"; records=[review_record("door",candidate("d"),"door_candidates.csv")]
    write_jsonl(path,records)
    assert read_jsonl(path)==records


def test_door_review_preserves_resolved_opening_dimensions():
    item={**candidate("door"),"opening_width":"96","opening_height":"128","classname":"func_door"}
    record=review_record("door",item,"door_candidates.csv")
    assert record["dimensions_and_z"]["opening_width"]==96


def test_stacked_architecture_requires_meaningful_overlap_and_separation():
    def volume(identity,z0,z1,x0=0,x1=100):
        return {"candidate_id":identity,"map":"m","min_x":x0,"min_y":0,"max_x":x1,"max_y":100,
                "floor_z":z0,"ceiling_z":z1,"clear_height":z1-z0,"estimated_area":100*(x1-x0),
                "confidence":"HIGH","source_measurement_ids":identity}
    stacks=stacked_candidates([volume("a",0,160),volume("b",192,352,10,110),volume("c",384,544,20,120),
                               volume("unrelated",192,352,99,199)],[],[])
    assert any(item["stack_depth"]==3 for item in stacks)
    assert all(item["stack_depth"]>=2 and item["evidence"] for item in stacks)
    assert not any("Deck" in item["candidate_id"] for item in stacks)


def test_run_d3_preserves_d2_and_emits_traceable_separate_outputs(tmp_path):
    root,d2=fixture(tmp_path); run_d2(root,d2)
    before=(d2/"d2_summary.json").read_bytes(); output=tmp_path/"d3"
    summary=run_d3(d2,output)
    assert (d2/"d2_summary.json").read_bytes()==before
    assert summary["d2_records_modified"] is False and summary["dmd_presets_generated"]==0
    assert summary["deck_interpretations_generated"]==0 and summary["ready_for_d4_consolidated_statistics"] is False
    expected={"validation_manifest.json","validation_summary.json","room_review.jsonl","door_review.jsonl",
              "stair_review.jsonl","stacked_architecture_candidates.csv","stacked_architecture_summary.json",
              "stacked_architecture_review.jsonl","classifier_feedback.json","REVIEW_GUIDE.md"}
    assert expected <= {path.name for path in output.iterdir()}
    records=[item for path in output.glob("*_review.jsonl") for item in read_jsonl(path)]
    assert records and all(item["source_reference"]["file"] for item in records)
    manifest=json.loads((output/"validation_manifest.json").read_text())
    assert manifest["sampling_seed"] and manifest["original_assets_copied"] is False
