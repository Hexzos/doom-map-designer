import csv
import json
from pathlib import Path
import sys

PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT / "src"))

from dmd.tools.doom3_semantics import classify_brush, normalized, orientation, run_d2
from dmd.tools.doom3_study import RawBrushMeasurement, RawPatchMeasurement


def brush(relative, entity, primitive, bounds):
    x0,y0,z0,x1,y1,z1=bounds
    return RawBrushMeasurement(relative,relative,entity,primitive,"brushDef3",x0,y0,z0,x1,y1,z1,
        x1-x0,y1-y0,z1-z0,(x0+x1)/2,(y0+y1)/2,(z0+z1)/2,6)


def write_dataclasses(path, records, fields):
    from dataclasses import asdict
    with path.open("w",newline="",encoding="utf-8") as handle:
        writer=csv.DictWriter(handle,fields); writer.writeheader()
        for record in records: writer.writerow(asdict(record))


def fixture(tmp_path: Path):
    root, analysis = tmp_path/"doom3", tmp_path/"analysis"
    (root/"maps/game").mkdir(parents=True); analysis.mkdir()
    relative="maps/game/semantic.map"
    (root/relative).write_text('''Version 2
{"classname" "worldspawn"}
{"classname" "func_door" "origin" "4 128 64"}
{"classname" "info_player_start" "origin" "128 128 8"}
{"classname" "light" "origin" "800 64 16"}
''',encoding="utf-8")
    records=[]; p=0
    # Enclosed room: floor, ceiling, four structural walls.
    for bounds in [(0,0,0,512,256,8),(0,0,192,512,256,200),
                   (0,0,8,8,256,192),(504,0,8,512,256,192),
                   (0,0,8,512,8,192),(0,248,8,512,256,192)]:
        records.append(brush(relative,0,p,bounds)); p+=1
    # Elongated occupied corridor candidate.
    for bounds in [(600,0,0,1400,128,8),(600,0,160,1400,128,168),
                   (600,0,8,608,128,160),(1392,0,8,1400,128,160),
                   (600,0,8,1400,8,160),(600,120,8,1400,128,160)]:
        records.append(brush(relative,0,p,bounds)); p+=1
    records.append(brush(relative,1,0,(0,96,8,8,160,136)))
    # Three local compact elevations form a conservative stair candidate.
    for bounds in [(1600,0,0,1728,128,8),(1728,0,0,1856,128,16),(1856,0,0,1984,128,24)]:
        records.append(brush(relative,0,p,bounds)); p+=1
    records.append(brush(relative,0,p,(-5000,-5000,-64,5000,5000,0))); p+=1
    records.append(brush(relative,0,p,(100,100,8,104,140,24)))
    write_dataclasses(analysis/"raw_brush_measurements.csv",records,list(RawBrushMeasurement.__dataclass_fields__))
    patch=RawPatchMeasurement(relative,relative,0,99,"patchDef2",3,5,15,0,0,0,128,32,192,128,32,192,"material")
    write_dataclasses(analysis/"raw_patch_measurements.csv",[patch],list(RawPatchMeasurement.__dataclass_fields__))
    (analysis/"dataset_manifest.json").write_text(json.dumps([{"relative_path":relative,"map_classification":"CAMPAIGN"}]),encoding="utf-8")
    return root,analysis


def test_axis_orientation_floating_normalization_and_multi_signal_classification():
    item={"size_x":512.0,"size_y":256.0,"size_z":8.0,"plane_count":6,"entity_id":0,
          "center_x":256.0,"center_y":128.0,"center_z":4.0}
    assert orientation(item)=="HORIZONTAL"
    kind,confidence,*_=classify_brush(item,{"x":0,"y":0,"z":0,"span_x":1000,"span_y":1000,"span_z":1000})
    assert kind=="STRUCTURAL_BRUSH" and confidence=="MEDIUM"
    assert normalized(31.9999998)==32
    assert normalized(31.875)==31.875


def test_d2_reconstructs_surfaces_doors_volumes_planes_and_patch_conventions(tmp_path):
    root,analysis=fixture(tmp_path)
    summary=run_d2(root,analysis)
    assert summary["campaign_maps_analyzed"]==1
    assert summary["floors"]>=2 and summary["ceilings"]>=2 and summary["walls"]>=8
    assert summary["func_door_analyzed"]==1 and summary["door_openings_resolved"]==1
    assert summary["rooms"]>=1 and summary["corridors"]>=1
    assert summary["vertical_plane_candidates"]>0 and summary["no_deck_interpretation"] is True
    assert summary["step_candidates"]>=3 and summary["stair_candidates"]>=1
    expected={"semantic_brush_classification.csv","floor_candidates.csv","ceiling_candidates.csv","wall_candidates.csv",
              "vertical_plane_candidates.csv","door_candidates.csv","room_candidates.csv","corridor_candidates.csv",
              "spatial_connectivity.json","patch_conventions.json","semantic_statistics.json","semantic_review_queue.csv","d2_summary.json"}
    assert expected <= {path.name for path in analysis.iterdir()}
    conventions=json.loads((analysis/"patch_conventions.json").read_text())
    assert conventions["control_grids"][0]=={"width":3,"height":5,"count":1}
    statistics=json.loads((analysis/"semantic_statistics.json").read_text())
    assert statistics["room_clear_height"]["statistics"]["count"]>=1
    connectivity=json.loads((analysis/"spatial_connectivity.json").read_text())
    assert connectivity["elevation_candidates"]["stairs"][0]["semantic_type"]=="STAIR_CANDIDATE"
    classifications=list(csv.DictReader((analysis/"semantic_brush_classification.csv").open()))
    assert {item["semantic_type"] for item in classifications}>={"STRUCTURAL_BRUSH","DETAIL_BRUSH","SEALING_BRUSH","TRIM_BRUSH"}
