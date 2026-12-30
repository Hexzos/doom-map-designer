from pathlib import Path
import sys

import pytest

PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT / "src"))

from dmd.core.boundary import ArcSegment, BezierSegment
from dmd.core.curve_resolution import AdaptiveCurveResolver, CurveResolutionPolicy
from dmd.importers.svg_coordinates import SVGToDMDCoordinateTransform
from dmd.importers.svg_curve_adapter import SVGCurveAdapter
from dmd.importers.svg_importer import SVGDocumentParser
from dmd.importers.svg_suitability import SVGStructuralSuitabilityAnalyzer
from dmd.importers.svg_topology_converter import SVGTopologyConverter


def parsed(source):
    result = SVGDocumentParser().parse_string(source)
    assert result.ok, result.errors
    return result


def report_for(source):
    return SVGStructuralSuitabilityAnalyzer().analyze(parsed(source))


def parametric(source):
    report = report_for(source)
    return SVGCurveAdapter().convert(report)


def topology(source):
    return SVGTopologyConverter().convert(report_for(source))


def bounds(item):
    xs = [vertex.x for vertex in item.vertices]
    ys = [vertex.y for vertex in item.vertices]
    return min(xs), max(xs), min(ys), max(ys)


def test_two_object_vertical_layout_preserves_visual_top_and_bottom():
    result = topology('''<svg viewBox="0 0 400 400">
      <rect id="top" x="20" y="20" width="40" height="40"/>
      <rect id="bottom" x="20" y="320" width="40" height="40"/>
    </svg>''')
    objects = {item.source_element_id: item for item in result.converted_objects}
    assert bounds(objects["top"])[2] > bounds(objects["bottom"])[3]


def test_four_corner_markers_preserve_visual_relationships():
    result = topology('''<svg viewBox="0 0 800 600">
      <rect id="tl" x="10" y="10" width="20" height="20"/>
      <rect id="tr" x="770" y="10" width="20" height="20"/>
      <rect id="bl" x="10" y="570" width="20" height="20"/>
      <rect id="br" x="770" y="570" width="20" height="20"/>
    </svg>''')
    centers = {item.source_element_id: item for item in result.converted_objects}
    center = lambda item: ((bounds(item)[0] + bounds(item)[1]) / 2,
                           (bounds(item)[2] + bounds(item)[3]) / 2)
    assert center(centers["tl"])[0] < center(centers["tr"])[0]
    assert center(centers["bl"])[0] < center(centers["br"])[0]
    assert center(centers["tl"])[1] > center(centers["bl"])[1]
    assert center(centers["tr"])[1] > center(centers["br"])[1]


def test_nonzero_viewbox_origin_uses_same_vertical_interval():
    transform = SVGToDMDCoordinateTransform.from_document(
        parsed('<svg viewBox="100 200 800 600"/>').document)
    assert transform.apply_document_point(100, 200) == (100, 800)
    assert transform.apply_document_point(900, 800) == (900, 200)


def test_explicit_height_is_fallback_and_missing_reference_is_diagnostic():
    height = SVGToDMDCoordinateTransform.from_document(parsed('<svg width="100" height="300"/>').document)
    unknown = SVGToDMDCoordinateTransform.from_document(parsed('<svg/>').document)
    assert height.apply_document_point(10, 20) == (10, 280)
    assert unknown.apply_document_point(10, 20) == (10, 20)
    assert unknown.diagnostic.code == "SVG_DMD_ORIENTATION_UNRESOLVED"


def test_nested_transforms_are_resolved_before_single_document_flip():
    source = '''<svg viewBox="0 0 500 500"><g transform="translate(20 30) rotate(90)">
      <polygon id="p" points="0,0 40,0 0,20"/>
    </g></svg>'''
    element = parsed(source).document.groups[0].elements[0]
    expected_svg = [element.world_transform.apply(*point) for point in [(0, 0), (40, 0), (0, 20)]]
    expected = [(x, 500 - y) for x, y in expected_svg]
    actual = topology(source).converted_objects[0]
    assert sorted((vertex.x, vertex.y) for vertex in actual.vertices) == pytest.approx(sorted(expected))


def test_arc_reflection_preserves_visible_side_and_reverses_orientation():
    source = '<svg viewBox="0 0 200 200"><path id="a" d="M20 100 A80 50 20 0 1 180 100"/></svg>'
    document = parsed(source).document
    raw = SVGCurveAdapter().convert_element(document.elements[0]).paths[0].segments[0]
    normalized = parametric(source).paths[0].segments[0]
    assert isinstance(raw, ArcSegment) and isinstance(normalized, ArcSegment)
    for t in (0, .25, .5, .75, 1):
        assert normalized.point_at(t).x == pytest.approx(raw.point_at(t).x)
        assert normalized.point_at(t).y == pytest.approx(200 - raw.point_at(t).y)
    assert normalized.clockwise != raw.clockwise


def test_quadratic_and_cubic_controls_are_reflected_with_endpoints():
    source = '<svg viewBox="0 0 300 300"><path d="M0 100 Q50 20 100 100 C150 180 200 20 250 100"/></svg>'
    document = parsed(source).document
    raw = SVGCurveAdapter().convert_element(document.elements[0]).paths[0]
    normalized = parametric(source).paths[0]
    for raw_segment, normalized_segment in zip(raw.segments, normalized.segments):
        assert isinstance(raw_segment, BezierSegment)
        for raw_control, control in zip(raw_segment.control_points, normalized_segment.control_points):
            assert control.x == pytest.approx(raw_control.x)
            assert control.y == pytest.approx(300 - raw_control.y)


def test_closed_curve_footprint_is_normalized_to_dmd_winding():
    source = '<svg viewBox="0 0 300 300"><path d="M20 20 L280 20 L280 220 Q150 280 20 220 Z"/></svg>'
    path = parametric(source).paths[0]
    footprint = path.evaluate(AdaptiveCurveResolver(CurveResolutionPolicy(min_segment_length=2)))
    assert footprint.winding == "counter-clockwise"


def test_m73_reference_top_objects_remain_above_bottom_objects():
    source = PROJECT_ROOT / "tests"/"fixtures"/"legacy"/"svg" / "dmd_m7_3_adaptive_curves.svg"
    parsed_result = SVGDocumentParser().parse_file(source)
    adapter = SVGCurveAdapter.for_document(parsed_result.document)
    objects = {element.id: adapter.convert_element(element).paths[0]
               for element in parsed_result.document.elements}
    rounded_y = objects["rounded_room"].segments[0].start.y
    bezier_y = objects["bezier_room"].segments[0].start.y
    assert rounded_y > bezier_y
