from pathlib import Path
import sys

import pytest

PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT / "src"))

from dmd.core.boundary import ArcSegment, BezierSegment, BoundaryPath, BoundaryPoint, LinearSegment
from dmd.core.curve_resolution import (
    AdaptiveCurveResolver, ComplexityAction, CurveQuality,
    CurveResolutionError, CurveResolutionPolicy,
)
from dmd.importers.svg_curve_adapter import SVGCurveAdapter
from dmd.importers.svg_importer import SVGDocumentParser
from dmd.objects.room import Room
from dmd.objects.solid import Solid


def converted(source, index=0):
    parsed = SVGDocumentParser().parse_string(source)
    assert parsed.ok, parsed.errors
    elements = list(parsed.document.elements)
    for group in parsed.document.groups:
        elements.extend(group.elements)
    return SVGCurveAdapter().convert_element(elements[index]).paths[0]


def resolver(quality=CurveQuality.MEDIUM, **kwargs):
    return AdaptiveCurveResolver(CurveResolutionPolicy(quality=quality, **kwargs))


def test_quarter_circle_quality_modes_increase_bounded_density():
    arc = converted('<svg><path d="M128 0 A128 128 0 0 1 0 128"/></svg>').segments[0]
    counts = [len(resolver(mode).resolve_segment(arc).segments)
              for mode in (CurveQuality.LOW, CurveQuality.MEDIUM, CurveQuality.HIGH)]
    assert counts[0] < counts[1] < counts[2]
    assert counts[2] <= 64


def test_radius_and_sweep_affect_arc_resolution():
    small = converted('<svg><path d="M32 0 A32 32 0 0 1 0 32"/></svg>').segments[0]
    large = converted('<svg><path d="M256 0 A256 256 0 0 1 0 256"/></svg>').segments[0]
    half = converted('<svg><path d="M256 0 A256 256 0 0 1 -256 0"/></svg>').segments[0]
    adaptive = resolver(CurveQuality.CUSTOM, max_chord_error=2, min_segment_length=1)
    assert len(adaptive.resolve_segment(large).segments) >= len(adaptive.resolve_segment(small).segments)
    assert len(adaptive.resolve_segment(half).segments) > len(adaptive.resolve_segment(large).segments)


def test_ellipse_and_rotated_ellipse_resolve_with_adaptive_intervals():
    ellipse = converted('<svg><path d="M200 0 A200 60 0 1 1 -200 0"/></svg>').segments[0]
    rotated = converted('<svg><path transform="rotate(35)" d="M200 0 A200 60 0 1 1 -200 0"/></svg>').segments[0]
    first = resolver(min_segment_length=2).resolve_segment(ellipse)
    second = resolver(min_segment_length=2).resolve_segment(rotated)
    assert len(first.segments) > 4 and len(second.segments) > 4
    assert len(first.segments) == len(second.segments)


def test_near_linear_beziers_use_fewer_segments_than_curved_beziers():
    near_q = converted('<svg><path d="M0 0 Q100 .1 200 0"/></svg>').segments[0]
    curve_q = converted('<svg><path d="M0 0 Q100 200 200 0"/></svg>').segments[0]
    near_c = converted('<svg><path d="M0 0 C60 .1 140 -.1 200 0"/></svg>').segments[0]
    s_curve = converted('<svg><path d="M0 0 C60 200 140 -200 200 0"/></svg>').segments[0]
    adaptive = resolver(min_segment_length=1)
    assert len(adaptive.resolve_segment(near_q).segments) < len(adaptive.resolve_segment(curve_q).segments)
    assert len(adaptive.resolve_segment(near_c).segments) < len(adaptive.resolve_segment(s_curve).segments)


def test_resolution_is_deterministic_and_preserves_source_intervals():
    curve = converted('<svg><path id="q" d="M0 0 Q100 200 200 0"/></svg>').segments[0]
    adaptive = resolver(min_segment_length=1)
    first, second = adaptive.resolve_segment(curve), adaptive.resolve_segment(curve)
    assert [(s.start.x, s.start.y, s.end.x, s.end.y) for s in first.segments] == [
        (s.start.x, s.start.y, s.end.x, s.end.y) for s in second.segments]
    assert all(s.provenance.source_id == curve.id for s in first.segments)
    assert first.segments[0].provenance.source_parameters["source_t0"] == 0
    assert first.segments[-1].provenance.source_parameters["source_t1"] == 1


def test_max_depth_and_segment_limit_are_bounded_and_diagnostic():
    curve = converted('<svg><path d="M0 0 C1 1000 199 -1000 200 0"/></svg>').segments[0]
    limited = resolver(CurveQuality.CUSTOM, max_chord_error=.001, min_segment_length=.01,
                       max_subdivision_depth=2, max_segments_per_curve=4)
    group = limited.resolve_segment(curve)
    assert len(group.segments) <= 4
    assert "CURVE_MAX_DEPTH_REACHED" in {item.code for item in group.diagnostics}
    strict = resolver(CurveQuality.CUSTOM, max_chord_error=.001, min_segment_length=.01,
                      max_segments_per_curve=2, complexity_action=ComplexityAction.REJECT)
    with pytest.raises(CurveResolutionError) as caught:
        strict.resolve_segment(curve)
    assert caught.value.diagnostic.code == "CURVE_TOO_COMPLEX"


def test_min_edge_limit_rejects_tiny_high_curvature_curve():
    curve = converted('<svg><path d="M0 0 Q2 4 4 0"/></svg>').segments[0]
    with pytest.raises(CurveResolutionError) as caught:
        resolver(CurveQuality.HIGH).resolve_segment(curve)
    assert caught.value.diagnostic.code == "CURVE_MIN_EDGE_LIMIT"


def test_mixed_closed_path_evaluates_to_existing_footprint():
    path = converted('<svg><path d="M0 0 L256 0 A64 64 0 0 1 320 64 L320 256 Q160 320 0 256 Z"/></svg>')
    source_types = [type(segment) for segment in path.segments]
    footprint = path.evaluate(resolver(min_segment_length=2))
    footprint.validate()
    assert source_types == [LinearSegment, ArcSegment, LinearSegment, BezierSegment, LinearSegment]
    assert any(isinstance(segment, ArcSegment) for segment in path.segments)
    assert len(footprint.vertices) > len(path.segments)
    resolution = resolver(min_segment_length=2).resolve_path(path)
    curve_edge = next(segment for segment in resolution.segments
                      if segment.provenance and segment.provenance.source_type == "evaluated_curve")
    assert curve_edge.provenance.source_parameters["source_boundary_path"] == path.id


def test_circle_ellipse_and_rounded_rect_create_closed_production_footprints():
    sources = [
        '<svg><circle cx="128" cy="128" r="128"/></svg>',
        '<svg><ellipse cx="200" cy="100" rx="200" ry="100"/></svg>',
        '<svg><rect width="512" height="256" rx="64" ry="48"/></svg>',
    ]
    footprints = [converted(source).evaluate(resolver(min_segment_length=2)) for source in sources]
    assert all(footprint.closed and footprint.area > 0 for footprint in footprints)
    assert all(len({vertex.id for vertex in footprint.vertices}) == len(footprint.vertices)
               for footprint in footprints)


def test_circle_and_mixed_curve_footprints_use_existing_hollow_and_solid():
    circle = converted('<svg><circle cx="128" cy="128" r="128"/></svg>').evaluate(
        resolver(CurveQuality.LOW, min_segment_length=8))
    mixed = converted('<svg><path d="M512 0 L768 0 A64 64 0 0 1 832 64 L832 256 Q672 320 512 256 Z"/></svg>').evaluate(
        resolver(CurveQuality.LOW, min_segment_length=4))
    room = Room.from_footprint("circle", circle, 16, 256)
    assert room.generate_shell().wall_brushes
    assert Room.from_footprint("mixed", mixed, 16, 256).generate_shell().ceiling_brushes
    assert Solid("solid", circle, 16, 128).generate_brushes()


def test_open_mixed_path_remains_open_after_resolution():
    path = converted('<svg><path d="M0 0 L100 0 Q150 100 200 0"/></svg>')
    footprint = path.evaluate(resolver(min_segment_length=1))
    assert not footprint.closed
    assert len(footprint.edges) == len(footprint.vertices) - 1
