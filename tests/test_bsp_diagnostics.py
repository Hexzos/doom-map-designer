from pathlib import Path
import sys


PROJECT_ROOT = Path(__file__).resolve().parents[1]
SRC_DIR = PROJECT_ROOT / "src"
sys.path.insert(0, str(SRC_DIR))


from dmd.diagnostics.bsp_isolation import (
    create_full_project,
    generate_bsp_isolation_maps,
)


EXPECTED_FILENAMES = {
    "dmd_m5_1_bsp_test_a_rectangle.map",
    "dmd_m5_1_bsp_test_b_concave.map",
    "dmd_m5_1_bsp_test_c_full.map",
}


def test_bsp_isolation_maps_generate_with_expected_entities(tmp_path):
    reports = generate_bsp_isolation_maps(tmp_path)

    assert {report.output_path.name for report in reports} == EXPECTED_FILENAMES
    for report in reports:
        content = report.output_path.read_text(encoding="utf-8")
        assert content.startswith("Version 2")
        assert content.count('"classname" "worldspawn"') == 1
        assert content.count('"classname" "info_player_start"') == 1
        assert content.count('"classname" "light"') == 1
        assert content.count("brushDef3") == report.world_brushes
        assert report.entities == 3


def test_concave_map_preserves_one_logical_floor_and_ceiling(tmp_path):
    reports = {report.name: report for report in generate_bsp_isolation_maps(tmp_path)}
    concave = reports["B"]

    assert concave.floor_brush_parts == 2
    assert concave.ceiling_brush_parts == 2
    assert concave.semantic_walls == 6
    assert concave.world_brushes == 10


def test_rectangle_map_matches_legacy_closed_shell(tmp_path):
    reports = {report.name: report for report in generate_bsp_isolation_maps(tmp_path)}
    rectangle = reports["A"]

    assert rectangle.floor_brush_parts == 1
    assert rectangle.ceiling_brush_parts == 1
    assert rectangle.semantic_walls == 4
    assert rectangle.world_brushes == 6


def test_diagnostic_geometry_has_no_invalid_or_non_finite_brushes(tmp_path):
    reports = generate_bsp_isolation_maps(tmp_path)

    for report in reports:
        assert report.degenerate_brushes == 0
        assert report.non_finite_planes == 0
        assert report.invalid_decomposition_pieces == 0


def test_full_map_preserves_m5_1_shape_categories():
    _, rooms, solids = create_full_project()

    assert {room.name for room in rooms} == {
        "triangle_hollow",
        "l_hollow",
        "u_hollow",
        "star_hollow",
        "circle_hollow",
    }
    assert {solid.name for solid in solids} == {
        "convex_solid",
        "concave_solid",
    }
