from hashlib import sha256
from pathlib import Path
import importlib.util

ROOT=Path(__file__).resolve().parents[1];SCRIPT=ROOT/"tests"/"support"/"generate_m14_12_historical_crash_svg_validation.py";SVG=ROOT/"tests"/"fixtures"/"legacy"/"svg"/"dmd_manual_test.svg"
def load_generator():
    spec=importlib.util.spec_from_file_location("historical_svg_generator",SCRIPT);module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module);return module


def test_original_historical_svg_completes_authoritative_headless_pipeline(tmp_path):
    report=load_generator().build(tmp_path/"first")
    assert report["source_sha256"]=="22a80e2d073f2f8d862fec0dbba572be754f0aac34ab8b488462ec8006d19b2a"
    assert report["vectors"]=={"source_closed_shapes":13,"imported":13,"accepted":13,"unresolved":0,"coordinate_fidelity":"PASS","transformed_connector_preserved":True}
    assert report["headless"]=={"status":"PASS","import":"PASS","geometry_validation":"PASS","brush_proposal":"PASS","physical_generation":"PASS","map_serialization":"PASS","exceptions":0}
    assert report["connections"]["exact_room_corridor"]==9 and report["connections"]["opening_records"]==9 and not report["connections"]["xy_modified"]
    # M15.2 blocker fix materializes only resolved union exteriors and full
    # Room/Corridor passages, removing the former internal/redundant walls.
    assert report["physical"]["objects"]==13 and report["physical"]["brushes"]==148 and report["physical"]["all_plane_solids_safe"]
    assert report["map"]["finite"] and report["map"]["worldspawn"] and report["map"]["brush_def_count"]==148 and report["crash"]=="NO"


def test_original_historical_svg_map_is_deterministic_and_source_unchanged(tmp_path):
    before=SVG.read_bytes();module=load_generator();first=module.build(tmp_path/"a");second=module.build(tmp_path/"b");assert first["determinism"]["map_sha256"]==second["determinism"]["map_sha256"]
    assert SVG.read_bytes()==before and sha256(before).hexdigest()==first["source_sha256"]
    assert {item["operation"] for item in first["automatic_repairs"]}=={"REMOVE_STRICTLY_COLLINEAR_VERTEX","ADAPTIVE_CURVE_LINEARIZATION"}
