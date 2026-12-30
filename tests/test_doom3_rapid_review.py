import json
from pathlib import Path
import sys

PROJECT_ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(PROJECT_ROOT/"src"))

from dmd.tools.doom3_rapid_review import TARGETS, critical_gate, result_statistics, run_d31, select_review
from dmd.tools.doom3_validation import write_jsonl


def record(kind,index):
    item={"candidate_id":f"{kind}:{index}","candidate_type":kind.upper(),"map_name":f"maps/game/m{index%4}.map",
          "d2_classification":kind.upper(),"d2_confidence":("HIGH","MEDIUM","LOW","REVIEW_REQUIRED")[index%4],
          "dimensions_and_z":{"min_x":0,"min_y":0,"max_x":128+index,"max_y":96,"floor_z":index*8,"ceiling_z":160+index*8,"clear_height":160,"clear_width":128},
          "bounding_box":{"min_x":0,"min_y":0,"max_x":128+index,"max_y":96,"min_z":index*8,"max_z":160+index*8},
          "dimensional_mode":128 if index%2 else 160,"orientation":"X" if index%2 else "Y","d2_reason":"synthetic evidence",
          "entity_id":"","source_measurement_ids":f"maps/game/m.map|e0|p{index}"}
    if kind=="door" and index%3==0: item["dimensions_and_z"]["opening_width"]=96
    if kind=="stacked_architecture": item["stack_signature"]={"stack_depth":2+index%5,"layers":[{"label":"A","z_range":[0,160],"xy_area":10000},{"label":"B","z_range":[192,352],"xy_area":8000}],"overlap_metrics":[{"overlap_smaller":.8,"overlap_larger":.4}],"vertical_separations":[32],"vertical_connection":"PROBABLE"}
    return item


def fixture(tmp_path):
    d3=tmp_path/"d3"; d3.mkdir()
    for kind,target in TARGETS.items(): write_jsonl(d3/f"{kind}_review.jsonl",[record(kind,i) for i in range(target+8)])
    return d3


def test_selection_is_deterministic_stratified_and_target_sized():
    records=[record("door",i) for i in range(50)]
    a=select_review(records,"door",20); b=select_review(list(reversed(records)),"door",20)
    assert [x["candidate_id"] for x in a]==[x["candidate_id"] for x in b]
    assert len(a)==20 and {x["d2_confidence"] for x in a}=={"HIGH","MEDIUM","LOW","REVIEW_REQUIRED"}
    assert {x["resolved_opening"] for x in a}=={"RESOLVED","UNRESOLVED"}


def test_stack_selection_anchors_deep_irregular_and_spanning_cases():
    selected=select_review([record("stacked_architecture",i) for i in range(40)],"stacked_architecture",15)
    assert {item["stack_depth"] for item in selected}>={2,3,4,5}
    assert any(item["irregular"]=="YES" and item["spanning"]=="YES" for item in selected)


def test_review_statistics_and_critical_gate():
    results=[{"candidate_type":"STEP","review_state":"CONFIRMED"},{"candidate_type":"STEP","review_state":"REJECTED"}]
    assert result_statistics(results)["overall"]["reviewed"]==2
    assert critical_gate([],None)["reason"]=="NO_HUMAN_REVIEWS"
    failures=[{"candidate_type":"STEP","review_state":"REJECTED"} for _ in range(3)]+[{"candidate_type":"STEP","review_state":"CONFIRMED"} for _ in range(2)]
    assert critical_gate(failures,{"STEP"})["ready_for_d4"] is False
    passed=[{"candidate_type":"STEP","review_state":"CONFIRMED"} for _ in range(5)]
    assert critical_gate(passed,{"STEP"})["ready_for_d4"] is True


def test_review_pack_generation_html_svg_serialization_and_immutability(tmp_path):
    d3=fixture(tmp_path); before={p.name:p.read_bytes() for p in d3.iterdir()}; output=tmp_path/"pack"
    summary=run_d31(d3,output)
    assert summary["records_prepared"]==120 and summary["ready_for_d4"] is False
    assert summary["d2_modified"] is False and summary["d3_modified"] is False
    assert before=={p.name:p.read_bytes() for p in d3.iterdir()}
    html=(output/"index.html").read_text(); assert "Export d3_1_reviews.jsonl" in html and "localStorage" in html
    records=json.loads((output/"data"/"review_records.json").read_text())
    assert len(records)==120 and len(list((output/"svg").glob("*.svg")))==120
    assert all(item["manual_locator"]["map"] for item in records)
    assert (output/"results"/"d3_1_reviews.jsonl").read_text()==""
