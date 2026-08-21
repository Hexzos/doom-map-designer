import csv
import json
from pathlib import Path
import sys

import pytest

PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT / "src"))

from dmd.tools.doom3_study import (
    brush_bounds, classify_map, discover_files, parse_map, run_study,
)


SYNTHETIC_MAP = '''Version 2
// DMD-owned synthetic dimensional-study fixture
{
"classname" "worldspawn"
{
brushDef3
{
( -1 0 0 0 ) ( ( 1 0 0 ) ( 0 1 0 ) ) "material" 0 0 0
( 1 0 0 -128 ) ( ( 1 0 0 ) ( 0 1 0 ) ) "material" 0 0 0
( 0 -1 0 0 ) ( ( 1 0 0 ) ( 0 1 0 ) ) "material" 0 0 0
( 0 1 0 -64 ) ( ( 1 0 0 ) ( 0 1 0 ) ) "material" 0 0 0
( 0 0 -1 0 ) ( ( 1 0 0 ) ( 0 1 0 ) ) "material" 0 0 0
( 0 0 1 -192 ) ( ( 1 0 0 ) ( 0 1 0 ) ) "material" 0 0 0
}
}
{
patchDef2
{
"material"
( 3 3 0 0 0 )
(
( ( 0 0 0 0 0 ) ( 0 0 64 0 .5 ) ( 0 0 128 0 1 ) )
( ( 64 16 0 .5 0 ) ( 64 16 64 .5 .5 ) ( 64 16 128 .5 1 ) )
( ( 128 0 0 1 0 ) ( 128 0 64 1 .5 ) ( 128 0 128 1 1 ) )
)
}
}
}
{
"classname" "info_player_start"
"origin" "32 32 16"
}
{
"classname" "func_door"
"origin" "128 64 32"
}
'''


def dataset(tmp_path: Path):
    root = tmp_path / "doom3"
    (root / "maps/game/mp").mkdir(parents=True)
    (root / "def").mkdir()
    (root / "script").mkdir()
    (root / "maps/game/test_stairs.map").write_text(SYNTHETIC_MAP, encoding="utf-8")
    (root / "maps/game/mp/d3dm_test.map").write_text(SYNTHETIC_MAP, encoding="utf-8")
    (root / "maps/game/broken.map").write_text("Version 2\n{", encoding="utf-8")
    (root / "def/test.def").write_text(
        'entityDef player_test {\n "mins" "-16 -16 0"\n "maxs" "16 16 72"\n "speed" "220"\n}\n', encoding="utf-8")
    (root / "script/test.script").write_text("// synthetic", encoding="utf-8")
    (root / "maps/game/test.aas48").write_bytes(b"synthetic")
    return root


def test_brush_plane_intersection_measurement():
    planes = [(-1,0,0,0),(1,0,0,-128),(0,-1,0,0),(0,1,0,-64),(0,0,-1,0),(0,0,1,-192)]
    assert brush_bounds(planes) == pytest.approx((0, 0, 0, 128, 64, 192))


def test_map_parser_measures_brush_patch_entities_and_provenance(tmp_path):
    path = tmp_path / "fixture.map"; path.write_text(SYNTHETIC_MAP, encoding="utf-8")
    parsed = parse_map(path, "maps/game/fixture.map")
    assert parsed.version == 2 and len(parsed.entities) == 3
    assert len(parsed.brushes) == 1 and parsed.brushes[0].size_z == 192
    assert parsed.brushes[0].relative_source_path == "maps/game/fixture.map"
    assert len(parsed.patches) == 1 and parsed.patches[0].control_point_count == 9
    assert parsed.patches[0].grid_width == parsed.patches[0].grid_height == 3
    assert [item["classname"] for item in parsed.entities] == ["worldspawn", "info_player_start", "func_door"]


def test_recursive_discovery_and_conservative_map_classification(tmp_path):
    root = dataset(tmp_path); files, extensions, aas = discover_files(root)
    assert extensions[".map"] == 3 and extensions[".def"] == 1 and aas == 1
    assert classify_map("maps/game/mp/d3dm1.map") == "MULTIPLAYER"
    assert classify_map("maps/game/test_box.map") == "TEST_OR_DEVELOPMENT"
    assert classify_map("maps/game/admin.map") == "CAMPAIGN"
    assert classify_map("custom/mystery.map") == "UNKNOWN"


def test_complete_study_outputs_recover_from_malformed_map(tmp_path):
    root, output = dataset(tmp_path), tmp_path / "output"
    summary = run_study(root, output)
    expected = {"dataset_manifest.json", "raw_brush_measurements.csv", "raw_patch_measurements.csv",
                "entity_inventory.csv", "grid_statistics.json", "z_statistics.json",
                "dimension_frequencies.json", "canonical_asset_evidence.json", "study_summary.json"}
    assert expected == {path.name for path in output.iterdir()}
    assert summary["maps_analyzed"] == 2 and summary["maps_failed"] == 1
    assert summary["brushes_measured"] == 2 and summary["patches_measured"] == 2
    assert summary["recommended_records"] == 0
    manifest = json.loads((output / "dataset_manifest.json").read_text())
    assert {item["parse_status"] for item in manifest} >= {"PARSED", "FAILED"}
    grid = json.loads((output / "grid_statistics.json").read_text())
    assert grid["structural_brush_coordinates"]["x"]["16"]["percentage"] == 100
    dimensions = json.loads((output / "dimension_frequencies.json").read_text())
    assert dimensions["x"]["frequencies"][0] == {"value": 128, "count": 2}
    evidence = json.loads((output / "canonical_asset_evidence.json").read_text())
    assert evidence["evidence"] and evidence["recommended"] == []
    with (output / "entity_inventory.csv").open(newline="", encoding="utf-8") as handle:
        names = {row["classname"] for row in csv.DictReader(handle)}
    assert {"worldspawn", "info_player_start", "func_door"} <= names


def test_study_can_filter_without_mixing_map_classes(tmp_path):
    root, output = dataset(tmp_path), tmp_path / "campaign_only"
    summary = run_study(root, output, {"MULTIPLAYER"})
    assert summary["map_filter"] == ["MULTIPLAYER"]
    assert summary["map_classification_counts"] == {"MULTIPLAYER": 1}
    manifest = json.loads((output / "dataset_manifest.json").read_text())
    assert len(manifest) == 1 and manifest[0]["map_classification"] == "MULTIPLAYER"
