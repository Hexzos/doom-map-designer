from pathlib import Path
import sys

import pytest


PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT / "src"))

from dmd.core.analysis import GeometryComplexityAnalyzer
from dmd.core.footprint import Edge, Footprint2D, Vertex
from dmd.importers.svg_footprint_converter import (
    SVGFootprintConverter, import_svg_to_footprints,
)
from dmd.importers.svg_importer import SVGDocumentParser
from dmd.importers.svg_suitability import SVGStructuralSuitabilityAnalyzer
from dmd.importers.svg_topology_converter import (
    SVGGeometryConversionResult, SVGTopologyConversionOptions,
    SVGTopologyConverter, SVGTopologyObject,
)


FIXTURES = Path(__file__).parent / "fixtures" / "svg"


def pipeline_fixture(name, **options):
    parsed = SVGDocumentParser().parse_file(FIXTURES / name)
    assert parsed.ok, parsed.errors
    compatibility = SVGStructuralSuitabilityAnalyzer().analyze(parsed)
    topology = SVGTopologyConverter(SVGTopologyConversionOptions(**options)).convert(compatibility)
    return topology, SVGFootprintConverter().convert(topology, compatibility), compatibility


def pipeline_source(source, **options):
    parsed = SVGDocumentParser().parse_string(source)
    assert parsed.ok, parsed.errors
    compatibility = SVGStructuralSuitabilityAnalyzer().analyze(parsed)
    topology = SVGTopologyConverter(SVGTopologyConversionOptions(**options)).convert(compatibility)
    return topology, SVGFootprintConverter().convert(topology, compatibility), compatibility


def test_rectangle_becomes_production_footprint_with_original_topology():
    topology_result, result, _ = pipeline_fixture("svg_m62_rect.svg")
    imported = result.footprints[0]
    source = topology_result.converted_objects[0]
    assert isinstance(imported.footprint, Footprint2D)
    assert imported.footprint.vertices[0] is source.vertices[0]
    assert imported.footprint.edges[0] is source.edges[0]
    assert len(imported.footprint.vertices) == len(imported.footprint.edges) == 4
    assert imported.footprint.closed and imported.footprint.is_convex
    assert imported.footprint.area == 3200
    assert imported.footprint.winding == "counter-clockwise"


@pytest.mark.parametrize(
    ("points", "count"),
    [
        ("0,0 40,0 20,30", 3),
        ("0,20 30,0 60,20 30,40", 4),
        ("0,0 60,0 50,40 10,40", 4),
        ("0,20 10,0 40,0 50,20 40,40 10,40", 6),
        ("0,15 10,0 30,0 40,15 40,35 30,50 10,50 0,35", 8),
    ],
)
def test_generic_convex_polygons_preserve_diagonals_and_bounds(points, count):
    _, result, _ = pipeline_source(f'<svg><polygon id="shape" points="{points}"/></svg>')
    footprint = result.footprints[0].footprint
    assert len(footprint.vertices) == len(footprint.edges) == count
    assert footprint.is_convex
    assert footprint.bounds.width > 0 and footprint.bounds.depth > 0


@pytest.mark.parametrize(
    "points",
    [
        "0,0 100,0 100,25 40,25 40,100 0,100",
        "0,0 120,0 120,100 90,100 90,30 30,30 30,100 0,100",
        "50,0 62,35 100,35 69,57 81,95 50,72 19,95 31,57 0,35 38,35",
    ],
)
def test_concave_l_u_and_star_remain_logical_undecomposed_footprints(points):
    _, result, _ = pipeline_source(f'<svg><polygon id="concave" points="{points}"/></svg>')
    footprint = result.footprints[0].footprint
    assert not footprint.is_convex
    assert len(footprint.vertices) == len(points.split())
    analysis = GeometryComplexityAnalyzer().analyze(footprint)
    assert analysis.is_concave


@pytest.mark.parametrize("fixture", ["svg_m62_circle.svg", "svg_m62_ellipse.svg"])
def test_circle_and_ellipse_topology_convert_to_convex_footprints(fixture):
    _, result, _ = pipeline_fixture(fixture, circle_segments=12)
    footprint = result.footprints[0].footprint
    assert footprint.closed and footprint.is_convex
    assert len(footprint.vertices) == 12


def test_straight_closed_path_becomes_expected_footprint():
    _, result, _ = pipeline_fixture("svg_m62_straight_path.svg")
    footprint = result.footprints[0].footprint
    assert [(vertex.x, vertex.y) for vertex in footprint.ordered_vertices] == [
        (0, 0), (100, 0), (100, 60), (0, 60),
    ]


def test_compound_and_mixed_path_keep_independent_closed_and_open_objects():
    _, result, _ = pipeline_fixture("svg_m62_multiple_subpaths.svg")
    assert len(result.footprints) == 2
    assert len(result.open_topologies) == 1
    assert len({item.footprint_id for item in result.footprints}) == 2


def test_transform_scale_and_snap_are_not_applied_twice():
    _, transformed, _ = pipeline_fixture(
        "svg_m62_transformed_shapes.svg", units_per_svg_unit=2,
    )
    points = [(vertex.x, vertex.y) for vertex in transformed.footprints[0].footprint.ordered_vertices]
    assert points == pytest.approx([(40, 52), (80, 52), (80, 92)])

    _, snapped, _ = pipeline_source(
        '<svg><polygon id="snap" points="7,9 25,9 25,31 7,31"/></svg>',
        snap_to_grid=True,
    )
    assert [(v.x, v.y) for v in snapped.footprints[0].footprint.ordered_vertices] == [
        (0, 16), (32, 16), (32, 32), (0, 32),
    ]


def test_m63_respects_m62_collinear_simplification_without_repeating_it():
    _, simplified, _ = pipeline_source(
        '<svg><polygon id="shape" points="0,0 20,0 40,0 40,20 0,20"/></svg>')
    _, preserved, _ = pipeline_source(
        '<svg><polygon id="shape" points="0,0 20,0 40,0 40,20 0,20"/></svg>',
        simplify_collinear=False,
    )
    assert len(simplified.footprints[0].footprint.vertices) == 4
    assert len(preserved.footprints[0].footprint.vertices) == 5


def test_imported_footprint_is_editable_and_svg_source_is_unchanged():
    source = '<svg><rect id="editable" width="80" height="40"/></svg>'
    _, result, _ = pipeline_source(source)
    footprint = result.footprints[0].footprint
    vertex_id = footprint.vertices[1].id
    old_bounds = footprint.bounds
    footprint.move_vertex(vertex_id, 96, 8)
    assert footprint.bounds.max_x == 96
    assert footprint.bounds != old_bounds
    assert source == '<svg><rect id="editable" width="80" height="40"/></svg>'


def test_split_edge_preserves_closed_imported_footprint():
    _, result, _ = pipeline_fixture("svg_m62_polygon.svg")
    footprint = result.footprints[0].footprint
    footprint.split_edge(footprint.edges[0].id, "imported_split")
    assert len(footprint.vertices) == 6
    assert len(footprint.edges) == 6
    assert footprint.closed
    footprint.validate()


def test_source_provenance_metadata_and_group_path_are_preserved():
    _, result, _ = pipeline_source(
        '<svg><g id="deck_0"><g id="rooms"><rect id="lab_a" width="20" height="10" '
        'data-dmd-type="room" data-dmd-deck="1"/></g></g></svg>')
    imported = result.footprints[0]
    assert imported.source_svg_element_id == "lab_a"
    assert imported.source_svg_element_type == "rect"
    assert imported.source_group_path == ("deck_0", "rooms")
    assert imported.metadata == {"data-dmd-type": "room", "data-dmd-deck": "1"}
    assert imported.footprint_id == "svg_lab_a_fp000"


@pytest.mark.parametrize(
    ("fixture", "expected"),
    [("svg_partial_overlap.svg", "PARTIAL_OVERLAP"),
     ("svg_containment.svg", "CONTAINED"),
     ("svg_duplicate_geometry.svg", "IDENTICAL")],
)
def test_review_relationships_are_preserved_without_boolean_or_merge(fixture, expected):
    _, result, _ = pipeline_fixture(fixture, allow_review_elements=True)
    assert len(result.footprints) == 2
    assert result.relationships[0].relationship == expected
    assert result.warnings


def test_shared_edge_relationship_is_preserved_without_warning():
    _, result, _ = pipeline_fixture("svg_shared_edge.svg")
    assert result.relationships[0].relationship == "SHARED_EDGE"
    assert not result.warnings


def test_actual_connectivity_is_reconstructed_when_edge_list_is_scrambled():
    topology_result, _, _ = pipeline_fixture("svg_m62_rect.svg")
    topology = topology_result.converted_objects[0]
    topology.edges = [topology.edges[2], topology.edges[0], topology.edges[3], topology.edges[1]]
    result = SVGFootprintConverter().convert(topology_result)
    assert len(result.footprints) == 1
    result.footprints[0].footprint.validate()


def test_broken_or_disconnected_closed_topology_is_rejected_defensively():
    vertices = [Vertex(f"v{i}", *point) for i, point in enumerate([(0, 0), (10, 0), (10, 10), (0, 10)])]
    vertex_map = {vertex.id: vertex for vertex in vertices}
    edges = [
        Edge("e0", "v0", "v1", vertex_map), Edge("e1", "v1", "v0", vertex_map),
        Edge("e2", "v2", "v3", vertex_map), Edge("e3", "v3", "v2", vertex_map),
    ]
    topology = SVGTopologyObject("bad", "polygon", (), "svg_bad_t000", True, vertices, edges, {})
    result = SVGFootprintConverter().convert(
        SVGGeometryConversionResult(converted_objects=[topology]))
    assert not result.footprints
    assert result.rejected == [topology]
    assert result.errors[0].code == "SVG_FOOTPRINT_REJECTED"


def test_nonconsecutive_duplicate_positions_are_rejected():
    vertices = [Vertex(f"v{i}", *point) for i, point in enumerate([(0, 0), (10, 0), (0, 0), (0, 10)])]
    vertex_map = {vertex.id: vertex for vertex in vertices}
    edges = [Edge(f"e{i}", f"v{i}", f"v{(i + 1) % 4}", vertex_map) for i in range(4)]
    topology = SVGTopologyObject("duplicate", "polygon", (), "svg_duplicate_t000", True, vertices, edges, {})
    result = SVGFootprintConverter().convert(SVGGeometryConversionResult(converted_objects=[topology]))
    assert not result.footprints
    assert "duplicate Vertex positions" in result.errors[0].message


def test_clockwise_input_is_normalized_without_changing_stable_ids():
    vertices = [Vertex(f"v{i}", *point) for i, point in enumerate([(0, 0), (0, 10), (10, 10), (10, 0)])]
    vertex_map = {vertex.id: vertex for vertex in vertices}
    edges = [Edge(f"e{i}", f"v{i}", f"v{(i + 1) % 4}", vertex_map) for i in range(4)]
    original_vertex_ids = {vertex.id for vertex in vertices}
    original_edge_ids = {edge.id for edge in edges}
    topology = SVGTopologyObject("clockwise", "polygon", (), "svg_clockwise_t000", True, vertices, edges, {})
    result = SVGFootprintConverter().convert(SVGGeometryConversionResult(converted_objects=[topology]))
    footprint = result.footprints[0].footprint
    assert footprint.winding == "counter-clockwise"
    assert {vertex.id for vertex in footprint.vertices} == original_vertex_ids
    assert {edge.id for edge in footprint.edges} == original_edge_ids


def test_self_intersection_is_rejected_even_if_it_reaches_m63():
    points = [(0, 0), (10, 10), (0, 10), (10, 0), (5, -5)]
    vertices = [Vertex(f"v{i}", *point) for i, point in enumerate(points)]
    vertex_map = {vertex.id: vertex for vertex in vertices}
    edges = [
        Edge(f"e{i}", f"v{i}", f"v{(i + 1) % len(vertices)}", vertex_map)
        for i in range(len(vertices))
    ]
    topology = SVGTopologyObject("bow", "polygon", (), "svg_bow_t000", True, vertices, edges, {})
    result = SVGFootprintConverter().convert(SVGGeometryConversionResult(converted_objects=[topology]))
    assert not result.footprints
    assert "self-intersecting" in result.errors[0].message


def test_end_to_end_architectural_fixture_stops_at_footprints():
    result = import_svg_to_footprints(FIXTURES / "svg_m63_architectural_shapes.svg")
    assert result.parse_result.ok
    assert len(result.footprints) == 4
    assert len(result.open_topologies) == 1
    assert all(isinstance(item.footprint, Footprint2D) for item in result.footprints)


def test_unsuitable_element_is_filtered_before_footprint_conversion():
    _, result, _ = pipeline_fixture("svg_self_intersection.svg")
    assert [item.source_svg_element_id for item in result.footprints] == ["valid"]
