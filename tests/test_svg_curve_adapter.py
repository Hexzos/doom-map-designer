from math import pi
from pathlib import Path
import sys

import pytest

PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT / "src"))

from dmd.core.boundary import ArcSegment, BezierKind, BezierSegment, LinearSegment
from dmd.core.topology_repair import GapIntent, TopologyDraft, TopologyGapAnalyzer
from dmd.importers.svg_curve_adapter import SVGCurveAdapter, SVGParametricStatus
from dmd.importers.svg_importer import SVGDocumentParser
from dmd.importers.svg_suitability import SVGStructuralSuitabilityAnalyzer


def element(source, index=0):
    parsed = SVGDocumentParser().parse_string(source)
    assert parsed.ok, parsed.errors
    elements = list(parsed.document.elements)
    pending = list(parsed.document.groups)
    while pending:
        group = pending.pop(0)
        elements.extend(group.elements)
        pending.extend(group.groups)
    return elements[index]


def convert(source):
    return SVGCurveAdapter().convert_element(element(source))


def test_linear_absolute_relative_and_close_commands_preserve_regression():
    item = convert('<svg><path id="p" d="M0 0 L100 0 h50 v100 l-150 0 z"/></svg>')
    path = item.paths[0]
    assert path.closed
    assert all(isinstance(segment, LinearSegment) for segment in path.segments)
    assert path.evaluate().area == 15000
    assert item.status is SVGParametricStatus.PARAMETRIC_READY


def test_multiple_subpaths_and_open_path_remain_separate():
    item = convert('<svg><path id="p" d="M0 0 L10 0 Z M20 0 q10 10 20 0"/></svg>')
    assert len(item.paths) == 2
    assert item.paths[0].closed and not item.paths[1].closed


def test_simple_arc_preserves_center_radius_and_endpoints():
    arc = convert('<svg><path id="p" d="M0 0 A100 100 0 0 1 100 100"/></svg>').paths[0].segments[0]
    assert isinstance(arc, ArcSegment)
    assert (arc.start.x, arc.start.y) == pytest.approx((0, 0))
    assert (arc.end.x, arc.end.y) == pytest.approx((100, 100))
    assert (arc.center.x, arc.center.y) == pytest.approx((0, 100))
    assert arc.radius_x == pytest.approx(100)
    assert abs(arc.sweep_angle) == pytest.approx(pi / 2)


def test_arc_large_and_sweep_flags_select_distinct_geometry():
    small = convert('<svg><path d="M0 0 A100 100 0 0 1 100 100"/></svg>').paths[0].segments[0]
    large = convert('<svg><path d="M0 0 A100 100 0 1 1 100 100"/></svg>').paths[0].segments[0]
    reverse = convert('<svg><path d="M0 0 A100 100 0 0 0 100 100"/></svg>').paths[0].segments[0]
    assert abs(small.sweep_angle) < pi < abs(large.sweep_angle)
    assert small.sweep_angle * reverse.sweep_angle < 0
    assert small.large_arc is False and large.large_arc is True
    assert reverse.sweep_flag is False


def test_elliptical_rotated_arc_and_radii_correction():
    item = convert('<svg><path id="p" d="M0 0 A10 5 30 0 1 100 0"/></svg>')
    arc = item.paths[0].segments[0]
    assert isinstance(arc, ArcSegment)
    assert arc.radius_x > 10 and arc.radius_y > 5
    assert arc.x_axis_rotation != 0
    assert "SVG_ARC_NORMALIZED" in {diagnostic.code for diagnostic in item.diagnostics}
    assert arc.bounds.width > 0 and arc.bounds.depth > 0


def test_relative_arc_endpoint_is_normalized():
    arc = convert('<svg><path d="M100 100 a50 25 0 0 1 50 25"/></svg>').paths[0].segments[0]
    assert (arc.end.x, arc.end.y) == pytest.approx((150, 125))


def test_zero_radius_arc_uses_svg_line_semantics_and_coincident_arc_is_omitted():
    zero = convert('<svg><path d="M0 0 A0 20 0 0 1 50 0"/></svg>')
    same = convert('<svg><path d="M0 0 A20 20 0 0 1 0 0 L10 0"/></svg>')
    assert isinstance(zero.paths[0].segments[0], LinearSegment)
    assert len(same.paths[0].segments) == 1
    assert "SVG_ARC_DEGENERATE" in {item.code for item in zero.diagnostics + same.diagnostics}


def test_invalid_arc_flags_produce_stable_rejection_diagnostic():
    parsed = SVGDocumentParser().parse_string('<svg><path id="bad" d="M0 0 A20 20 0 2 1 40 0"/></svg>')
    report = SVGStructuralSuitabilityAnalyzer().analyze(parsed)
    result = SVGCurveAdapter().convert(report)
    assert not result.paths
    assert "SVG_ARC_INVALID" in {item.code for item in result.diagnostics}


def test_quadratic_and_smooth_quadratic_reflect_control():
    segments = convert('<svg><path d="M0 0 Q50 100 100 0 T200 0"/></svg>').paths[0].segments
    assert all(isinstance(segment, BezierSegment) and segment.kind is BezierKind.QUADRATIC for segment in segments)
    assert (segments[1].control_points[0].x, segments[1].control_points[0].y) == pytest.approx((150, -100))


def test_cubic_and_smooth_cubic_reflect_control():
    segments = convert('<svg><path d="M0 0 C25 100 75 100 100 0 S175 -100 200 0"/></svg>').paths[0].segments
    assert all(segment.kind is BezierKind.CUBIC for segment in segments)
    assert (segments[1].control_points[0].x, segments[1].control_points[0].y) == pytest.approx((125, -100))


def test_mixed_path_preserves_order_and_provenance():
    path = convert('<svg><path id="mixed" d="M0 0 L50 0 A20 20 0 0 1 70 20 C80 30 90 30 100 20 Q110 10 120 20 L0 0 Z"/></svg>').paths[0]
    assert [type(segment) for segment in path.segments[:5]] == [
        LinearSegment, ArcSegment, BezierSegment, BezierSegment, LinearSegment,
    ]
    assert path.segments[1].provenance.source_id == "mixed"
    assert path.segments[1].provenance.source_command == "A"
    assert path.segments[1].provenance.source_parameters["command_index"] == 2


def test_point_tangent_bounds_and_length_apis_are_deterministic():
    quadratic = convert('<svg><path d="M0 0 Q50 100 100 0"/></svg>').paths[0].segments[0]
    assert (quadratic.point_at(0).x, quadratic.point_at(0).y) == pytest.approx((0, 0))
    assert (quadratic.point_at(.5).x, quadratic.point_at(.5).y) == pytest.approx((50, 50))
    assert (quadratic.point_at(1).x, quadratic.point_at(1).y) == pytest.approx((100, 0))
    assert quadratic.bounds.max_y == pytest.approx(50)
    assert quadratic.tangent_at(0) == pytest.approx((.4472136, .8944272))
    assert quadratic.approximate_length(64) == pytest.approx(quadratic.approximate_length(64))


def test_nested_nonuniform_transform_and_mirror_preserve_equivalent_curve():
    source = '<svg><g transform="translate(20 30) rotate(30) scale(2 1)"><path d="M0 0 A40 20 15 0 1 60 20"/></g></svg>'
    arc = convert(source).paths[0].segments[0]
    expected_start = element(source).world_transform.apply(0, 0)
    expected_end = element(source).world_transform.apply(60, 20)
    assert (arc.start.x, arc.start.y) == pytest.approx(expected_start)
    assert (arc.end.x, arc.end.y) == pytest.approx(expected_end)
    mirrored = convert('<svg><path transform="scale(-1 1)" d="M0 0 A40 20 0 0 1 60 20"/></svg>').paths[0].segments[0]
    assert mirrored.end.x == pytest.approx(-60)
    assert mirrored.clockwise != convert('<svg><path d="M0 0 A40 20 0 0 1 60 20"/></svg>').paths[0].segments[0].clockwise


def test_rounded_rect_circle_and_ellipse_are_parametric():
    rounded = SVGCurveAdapter().convert_element(element('<svg><rect id="r" width="100" height="50" rx="10" ry="5"/></svg>'))
    circle = SVGCurveAdapter().convert_element(element('<svg><circle id="c" cx="20" cy="20" r="10"/></svg>'))
    ellipse = SVGCurveAdapter().convert_element(element('<svg><ellipse id="e" cx="20" cy="20" rx="15" ry="8"/></svg>'))
    assert sum(isinstance(segment, ArcSegment) for segment in rounded.paths[0].segments) == 4
    assert len(circle.paths[0].segments) == 4
    assert len(ellipse.paths[0].segments) == 4
    assert all(isinstance(segment, ArcSegment) for segment in circle.paths[0].segments + ellipse.paths[0].segments)


def test_curve_complexity_gate_is_not_bypassed():
    commands = " ".join(f"C {i} 10 {i + 1} 10 {i + 2} 0" for i in range(0, 400, 2))
    parsed = SVGDocumentParser().parse_string(f'<svg><path id="many" d="M0 0 {commands}"/></svg>')
    report = SVGStructuralSuitabilityAnalyzer().analyze(parsed)
    result = SVGCurveAdapter().convert(report)
    assert not result.paths


def test_curve_endpoint_gap_routes_to_m71b_without_tangent_repair():
    path = convert('<svg><path id="gap" d="M0 0 Q50 100 100 0 L0.2 0.2"/></svg>').paths[0]
    draft = TopologyDraft(path.id, list(path.segments), closed_expected=True)
    report = TopologyGapAnalyzer().analyze(draft, auto_repair=True)
    gap = report.gaps[0]
    assert gap.classification is GapIntent.AMBIGUOUS
    assert "SVG_CURVE_GAP_DETECTED" in {item.code for item in gap.diagnostics}
    assert not report.repair_records
