from math import pi
from pathlib import Path
import sys

import pytest

PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT / "src"))

from dmd.core.curve_resolution import CurveResolutionPolicy
from dmd.core.curve_patch import ParametricCurvePatchAdapter
from dmd.core.hybrid import CurveSurfaceMode, HybridCurveGenerator
from dmd.core.level import Level
from dmd.core.patch import (
    PatchControlPoint, PatchProvenance, PatchStructuralRole, PatchSurface,
    PatchValidationError,
)
from dmd.core.project import Project
from dmd.exporters.doom3_map_exporter import Doom3MapExporter
from dmd.exporters.patch_syntax_validator import inspect_map_patches, validate_patch_primitive
from dmd.importers.svg_curve_adapter import SVGCurveAdapter
from dmd.importers.svg_importer import SVGDocumentParser
from dmd.objects.corridor import Corridor
from dmd.objects.room import Room


def curve_path(data: str, identifier="curve"):
    parsed = SVGDocumentParser().parse_string(
        f'<svg><path id="{identifier}" data-dmd-type="room" d="{data}"/></svg>')
    assert parsed.ok, parsed.errors
    return SVGCurveAdapter().convert_element(parsed.document.elements[0]).paths[0]


def grid(bow=0):
    return [[PatchControlPoint(column * 32, bow if column == 1 else 0, row * 32,
                               column / 2, row / 2)
             for column in range(3)] for row in range(3)]


def test_planar_and_curved_patch_model_bounds_material_and_provenance():
    planar = PatchSurface("planar", "Planar", "textures/common/caulk", grid(),
        provenance=PatchProvenance("source", generated_purpose="test"))
    curved = PatchSurface("curved", "Curved", "textures/common/caulk", grid(24),
        structural_role=PatchStructuralRole.DECORATIVE)
    assert planar.rows == planar.columns == 3
    assert planar.control_point_count == 9
    assert planar.bounds.max_x == 64 and planar.bounds.max_z == 64
    assert curved.bounds.max_y == 24
    assert planar.provenance.source_object_id == "source"


def test_patch_grid_and_complexity_validation():
    with pytest.raises(PatchValidationError) as invalid:
        PatchSurface("bad", "Bad", "material", [grid()[0], grid()[1]])
    assert invalid.value.diagnostic.code == "PATCH_INVALID_GRID"
    with pytest.raises(PatchValidationError) as excessive:
        PatchSurface("large", "Large", "material",
            [[PatchControlPoint(x, y, 0) for x in range(5)] for y in range(5)],
            max_control_points=9)
    assert excessive.value.diagnostic.code == "PATCH_COMPLEXITY_LIMIT"


def test_patch_transform_translate_rotate_scale_and_mirror():
    patch = PatchSurface("p", "P", "material", grid())
    transformed = patch.transformed(translate=(10, 20, 30), rotate_z=pi / 2,
                                    scale=(-2, 1, 3))
    assert transformed.control_points[0][0].x == pytest.approx(10)
    assert transformed.control_points[0][0].y == pytest.approx(20)
    assert transformed.bounds.max_z == pytest.approx(222)
    assert transformed.rows == patch.rows and transformed.columns == patch.columns


def test_patchdef2_export_preserves_grid_orientation(tmp_path):
    room = Room("hull", 0, 0, 0, 128, 128, 128)
    patch = PatchSurface("p", "P", "textures/common/caulk", grid(16))
    target = tmp_path / "patch.map"
    Doom3MapExporter().export_project(Project("patch", rooms=[room], patches=[patch]), target,
                                      include_player_start=False, include_light=False)
    text = target.read_text(encoding="utf-8")
    assert "patchDef2" in text
    assert '"textures/common/caulk"' in text
    assert "( 3 3 0 0 0 )" in text
    first, last = text.index("( 0 0 0 0 0 )"), text.index("( 0 0 64 0 1 )")
    assert first < last


def _parse_patchdef2_grammar(primitive: str):
    """Independent minimal grammar check matching idMapPatch width-major IO."""
    import re
    primitive = re.sub(r"//[^\n]*", "", primitive)
    tokens = re.findall(r'"[^"]*"|patchDef2|[{}()]|[-+]?(?:\d+(?:\.\d*)?|\.\d+)', primitive)
    position = 0
    def take(expected=None):
        nonlocal position
        token = tokens[position]; position += 1
        if expected is not None:
            assert token == expected
        return token
    take("{"); take("patchDef2"); take("{")
    assert take().startswith('"')
    take("("); width, height = int(take()), int(take())
    assert [take(), take(), take()] == ["0", "0", "0"]
    take(")"); take("(")
    grid = []
    for _ in range(width):
        take("("); column = []
        for _ in range(height):
            take("("); point = tuple(float(take()) for _ in range(5)); take(")")
            column.append(point)
        take(")"); grid.append(column)
    take(")"); take("}"); take("}")
    assert position == len(tokens)
    return width, height, grid


def test_golden_non_square_patch_matches_idmap_width_major_grammar(tmp_path):
    controls = [[PatchControlPoint(column * 10, row * 20, row * 30,
                                   column / 4, row / 2)
                 for column in range(5)] for row in range(3)]
    patch = PatchSurface("golden", "Golden", "material", controls)
    primitive = Doom3MapExporter()._write_patch(patch, 0)
    width, height, emitted = _parse_patchdef2_grammar(primitive)
    assert (width, height) == (5, 3)
    assert len(emitted) == 5 and all(len(column) == 3 for column in emitted)
    assert emitted[4][2] == (40.0, 40.0, 60.0, 1.0, 1.0)


def test_multiple_patches_are_independent_complete_primitives():
    exporter = Doom3MapExporter()
    primitives = [exporter._write_patch(
        PatchSurface(f"p{index}", f"P{index}", "material", grid(index * 4)), index)
        for index in range(3)]
    assert all(_parse_patchdef2_grammar(primitive)[:2] == (3, 3)
               for primitive in primitives)
    combined = "\n".join(primitives)
    assert combined.count("patchDef2") == 3
    assert combined.count("{") == combined.count("}") == 6


def test_literal_golden_patch_matches_writer_token_for_token():
    import re
    fixture = (PROJECT_ROOT / "tests/fixtures/valid_patch_3x3.map").read_text(encoding="utf-8")
    expected_block = fixture[fixture.index("// primitive 0"):fixture.rindex("}")]
    controls = [
        [PatchControlPoint(0, 0, 0, 0, 0), PatchControlPoint(64, 24, 0, .5, 0), PatchControlPoint(128, 0, 0, 1, 0)],
        [PatchControlPoint(0, 0, 64, 0, .5), PatchControlPoint(64, 24, 64, .5, .5), PatchControlPoint(128, 0, 64, 1, .5)],
        [PatchControlPoint(0, 0, 128, 0, 1), PatchControlPoint(64, 24, 128, .5, 1), PatchControlPoint(128, 0, 128, 1, 1)],
    ]
    actual = Doom3MapExporter()._write_patch(
        PatchSurface("golden", "Golden", "textures/common/caulk", controls), 0)
    tokenize = lambda value: re.findall(r'"[^"]*"|patchDef2|[{}()]|[-+]?(?:\d+(?:\.\d*)?|\.\d+)',
                                        re.sub(r"//[^\n]*", "", value))
    assert tokenize(actual) == tokenize(expected_block)
    assert validate_patch_primitive("\n".join(actual.splitlines()[1:])).control_points == 9


def test_mixed_brush_patch_sequence_has_clean_primitive_transitions():
    exporter = Doom3MapExporter()
    brush = Room("box", 0, 0, 0, 64, 64, 64).generate_brushes()[0]
    patch_a = PatchSurface("a", "A", "material", grid())
    patch_b = PatchSurface("b", "B", "material", grid(8))
    fragments = [exporter._write_brush(brush, 0), exporter._write_patch(patch_a, 1),
                 exporter._write_brush(brush, 2), exporter._write_patch(patch_b, 3)]
    source = 'Version 2\n// entity 0\n{\n"classname" "worldspawn"\n' + "\n".join(fragments) + "\n}\n"
    inspected = inspect_map_patches(source)
    assert [(item.primitive_index, item.patch_id) for item in inspected] == [(1, "a"), (3, "b")]
    assert all(item.syntax.control_points == 9 for item in inspected)


@pytest.mark.parametrize("data", [
    "M128 0 A128 128 0 0 1 0 128",
    "M0 0 Q100 160 200 0",
    "M0 0 C60 140 140 -140 220 0",
])
def test_arc_quadratic_and_cubic_vertical_wall_patch(data):
    path = curve_path(data)
    patch = ParametricCurvePatchAdapter().vertical_wall(
        path.segments[0], 0, 192, source_object_id="object",
        source_boundary_path_id=path.id)
    assert patch.rows == 3 and patch.columns % 2 == 1
    assert patch.bounds.min_z == 0 and patch.bounds.max_z == 192
    assert patch.provenance.source_segment_id == path.segments[0].id


def rounded_room(identifier="rounded", radius=96):
    path = curve_path(
        f"M0 0 L160 0 A{radius} {radius} 0 0 1 256 96 "
        f"L256 192 A{radius} {radius} 0 0 1 160 288 L0 288 Z", identifier)
    return Room.from_boundary_path(identifier, path, 0, 192,
        CurveResolutionPolicy(min_segment_length=2), wall_thickness=4)


def test_hybrid_rounded_and_circular_room_keep_brush_shell():
    rounded = rounded_room()
    circle_path = curve_path(
        "M128 0 A128 128 0 1 1 -128 0 A128 128 0 1 1 128 0 Z", "circle")
    circle = Room.from_boundary_path("circle", circle_path, 0, 192,
        CurveResolutionPolicy(min_segment_length=2), wall_thickness=4)
    for room in (rounded, circle):
        hybrid = HybridCurveGenerator().for_room(room)
        assert hybrid.mode is CurveSurfaceMode.HYBRID
        assert hybrid.structural_shell.generate_brushes()
        assert hybrid.patches
        assert len(hybrid.relationships) == len(hybrid.patches)


def test_hybrid_arc_and_bezier_corridor_generate_both_sides():
    for data in ("M128 0 A128 128 0 0 1 0 128", "M0 0 C80 120 160 -120 240 0"):
        centerline = curve_path(data, "corridor")
        corridor = Corridor.from_centerline("corridor", centerline, 48, 0, 128,
            CurveResolutionPolicy(min_segment_length=1), wall_thickness=4)
        hybrid = HybridCurveGenerator().for_corridor(corridor)
        assert hybrid.structural_shell.generate_brushes()
        assert {item.corridor_side for item in hybrid.relationships} == {"LEFT", "RIGHT"}
        assert all(patch.provenance.source_object_id == corridor.name for patch in hybrid.patches)


def test_brush_only_patch_failure_fallback_and_patch_only_rejection():
    room = rounded_room()
    brush_only = HybridCurveGenerator().for_room(room, CurveSurfaceMode.BRUSH_ONLY)
    assert brush_only.patches == [] and brush_only.structural_shell.generate_brushes()
    fallback = HybridCurveGenerator().for_room(room, patch_material="bad\nmaterial")
    assert fallback.structural_shell.generate_brushes() and fallback.patches == []
    assert {item.code for item in fallback.diagnostics} == {"PATCH_GENERATION_FAILED"}
    with pytest.raises(ValueError, match="cannot replace structural"):
        HybridCurveGenerator().for_room(room, CurveSurfaceMode.PATCH_ONLY_VISUAL)


def test_hybrid_regeneration_tracks_updated_authoritative_source():
    original = rounded_room("same", 96)
    first = HybridCurveGenerator().for_room(original)
    replacement = rounded_room("same", 128)
    original.boundary_source = replacement.boundary_source
    original.reevaluate_boundary()
    second = HybridCurveGenerator().for_room(original)
    assert first.patches[0].bounds != second.patches[0].bounds
    assert first.relationships[0].source_object_id == second.relationships[0].source_object_id
