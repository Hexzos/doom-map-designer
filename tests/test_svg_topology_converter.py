from pathlib import Path
import sys

import pytest


PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT / "src"))

from dmd.core.footprint import Edge, Vertex
from dmd.importers.svg_importer import SVGDocumentParser
from dmd.importers.svg_suitability import SVGStructuralSuitabilityAnalyzer
from dmd.importers.svg_topology_converter import (
    SVGTopologyConversionOptions, SVGTopologyConverter,
)


FIXTURES = Path(__file__).parent / "fixtures" / "svg"


def convert_fixture(name, **options):
    parsed = SVGDocumentParser().parse_file(FIXTURES / name)
    assert parsed.ok, parsed.errors
    report = SVGStructuralSuitabilityAnalyzer().analyze(parsed)
    return SVGTopologyConverter(SVGTopologyConversionOptions(**options)).convert(report)


def convert_source(source, **options):
    parsed = SVGDocumentParser().parse_string(source)
    assert parsed.ok, parsed.errors
    report = SVGStructuralSuitabilityAnalyzer().analyze(parsed)
    return SVGTopologyConverter(SVGTopologyConversionOptions(**options)).convert(report)


def coordinates(topology):
    return [(vertex.x, vertex.y) for vertex in topology.vertices]


def test_rectangle_reuses_production_vertex_and_edge_with_provenance():
    result = convert_fixture("svg_m62_rect.svg")
    topology = result.converted_objects[0]
    assert len(topology.vertices) == len(topology.edges) == 4
    assert topology.closed
    assert all(isinstance(vertex, Vertex) for vertex in topology.vertices)
    assert all(isinstance(edge, Edge) for edge in topology.edges)
    assert topology.source_element_id == "room_rect"
    assert topology.source_element_type == "rect"
    assert topology.metadata == {"data-dmd-type": "room"}


@pytest.mark.parametrize(
    ("fixture", "vertices"),
    [("svg_m62_polygon.svg", 5), ("svg_m62_concave_polygon.svg", 6)],
)
def test_convex_and_concave_polygons_convert_without_footprint(fixture, vertices):
    topology = convert_fixture(fixture).converted_objects[0]
    assert len(topology.vertices) == len(topology.edges) == vertices
    area = sum(
        topology.vertices[i].x * topology.vertices[(i + 1) % vertices].y
        - topology.vertices[(i + 1) % vertices].x * topology.vertices[i].y
        for i in range(vertices)
    ) / 2
    assert area > 0


def test_polyline_and_line_remain_open():
    polyline = convert_fixture("svg_m62_polyline.svg").converted_objects[0]
    line = convert_fixture("svg_m62_line.svg").converted_objects[0]
    assert not polyline.closed and len(polyline.vertices) == 4 and len(polyline.edges) == 3
    assert not line.closed and len(line.vertices) == 2 and len(line.edges) == 1


@pytest.mark.parametrize("fixture", ["svg_m62_circle.svg", "svg_m62_ellipse.svg"])
def test_circle_and_ellipse_use_bounded_shared_approximation(fixture):
    topology = convert_fixture(fixture, circle_segments=12).converted_objects[0]
    assert topology.closed
    assert len(topology.vertices) == len(topology.edges) == 12
    assert all(edge.length > 0 for edge in topology.edges)


def test_straight_path_commands_create_closed_topology():
    topology = convert_fixture("svg_m62_straight_path.svg").converted_objects[0]
    assert topology.closed
    assert coordinates(topology) == [(0, 0), (100, 0), (100, 60), (0, 60)]
    assert len(topology.edges) == 4


def test_multiple_path_subpaths_create_independent_topologies():
    result = convert_fixture("svg_m62_multiple_subpaths.svg")
    assert len(result.converted_objects) == 3
    assert [topology.closed for topology in result.converted_objects] == [True, True, False]
    assert len({topology.topology_id for topology in result.converted_objects}) == 3
    assert len(result.source_element_map["compound"]) == 3


def test_nested_transforms_and_group_path_are_preserved():
    topology = convert_fixture("svg_m62_transformed_shapes.svg").converted_objects[0]
    assert coordinates(topology) == pytest.approx([(20, 26), (40, 26), (40, 46)])
    assert topology.source_group_path == ("deck_0", "rooms")


def test_transform_order_remains_distinct_in_production_coordinates():
    first = convert_source(
        '<svg><polygon id="a" points="0,0 10,0 0,10" transform="translate(100 50) rotate(90)"/></svg>')
    second = convert_source(
        '<svg><polygon id="a" points="0,0 10,0 0,10" transform="rotate(90) translate(100 50)"/></svg>')
    assert coordinates(first.converted_objects[0]) != coordinates(second.converted_objects[0])


def test_import_scale_is_applied_exactly_once():
    topology = convert_fixture("svg_m62_line.svg", units_per_svg_unit=2).converted_objects[0]
    assert coordinates(topology) == [(10, 20), (70, 100)]


def test_grid_snap_is_optional_and_consistent():
    source = '<svg><line id="snap" x1="7" y1="9" x2="25" y2="31"/></svg>'
    unsnapped = convert_source(source).converted_objects[0]
    snapped = convert_source(source, snap_to_grid=True).converted_objects[0]
    assert coordinates(unsnapped) == [(7, 9), (25, 31)]
    assert coordinates(snapped) == [(0, 16), (32, 32)]


def test_snap_collapse_rejects_affected_topology():
    result = convert_source(
        '<svg><line id="collapse" x1="1" y1="1" x2="7" y2="7"/></svg>',
        snap_to_grid=True,
    )
    assert not result.converted_objects
    assert "SVG_SNAP_COLLAPSE" in {diagnostic.code for diagnostic in result.errors}


def test_duplicate_cleanup_prevents_zero_length_edge():
    result = convert_fixture(
        "svg_m62_duplicate_points.svg", allow_review_elements=True,
        simplify_collinear=False,
    )
    topology = result.converted_objects[0]
    assert len(topology.vertices) == 3
    assert all(edge.length > 0 for edge in topology.edges)
    assert "SVG_DUPLICATE_POINT_REMOVED" in {item.code for item in result.warnings}


def test_collinear_simplification_is_optional():
    simplified = convert_fixture("svg_m62_collinear.svg").converted_objects[0]
    preserved = convert_fixture(
        "svg_m62_collinear.svg", simplify_collinear=False,
    ).converted_objects[0]
    assert len(simplified.vertices) == 3
    assert len(preserved.vertices) == 4
    assert "SVG_COLLINEAR_VERTEX_REMOVED" in {item.code for item in simplified.diagnostics}


def test_closed_winding_is_normalized_counter_clockwise():
    result = convert_source('<svg><polygon id="clockwise" points="0,0 0,10 10,10 10,0"/></svg>')
    assert coordinates(result.converted_objects[0]) == [(10, 0), (10, 10), (0, 10), (0, 0)]


def test_ids_and_order_are_deterministic():
    first = convert_fixture("svg_m62_polygon.svg").converted_objects[0]
    second = convert_fixture("svg_m62_polygon.svg").converted_objects[0]
    assert [(vertex.id, vertex.x, vertex.y) for vertex in first.vertices] == [
        (vertex.id, vertex.x, vertex.y) for vertex in second.vertices]
    assert [(edge.id, edge.start_vertex_id, edge.end_vertex_id) for edge in first.edges] == [
        (edge.id, edge.start_vertex_id, edge.end_vertex_id) for edge in second.edges]


def test_m61b_gate_converts_approved_and_skips_rejected_element():
    result = convert_fixture("svg_self_intersection.svg")
    assert [topology.source_element_id for topology in result.converted_objects] == ["valid"]
    assert result.statistics.elements_rejected == 1


def test_review_elements_require_explicit_option():
    default = convert_fixture("svg_partial_overlap.svg")
    explicit = convert_fixture("svg_partial_overlap.svg", allow_review_elements=True)
    assert not default.converted_objects
    assert len(explicit.converted_objects) == 2
    assert default.statistics.elements_deferred == 2


def test_rounded_rect_and_curved_path_are_explicitly_deferred():
    rounded = convert_source('<svg><rect id="rounded" width="20" height="10" rx="2"/></svg>')
    curved = convert_fixture("svg_m62_bezier.svg")
    assert "SVG_ROUNDED_RECT_DEFERRED" in {item.code for item in rounded.warnings}
    assert "SVG_PATH_CURVE_DEFERRED" in {item.code for item in curved.warnings}
    assert not rounded.converted_objects and not curved.converted_objects


def test_conversion_statistics_cover_created_topology():
    stats = convert_fixture("svg_m62_multiple_subpaths.svg").statistics
    assert stats.source_elements_processed == 1
    assert stats.topology_objects_created == 3
    assert stats.vertices_created == 8
    assert stats.edges_created == 7
    assert stats.closed_topologies == 2
    assert stats.open_topologies == 1
