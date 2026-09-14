from copy import deepcopy
from types import SimpleNamespace

import pytest

from dmd.project.map_curve_approximation import MapCurveApproximationService
from dmd.core.analysis import GeometryComplexityAnalyzer
from dmd.core.footprint import Footprint2D,Point2D
from dmd.project.corner_radius import SVGCornerRadiusService


def rounded_object(points=None):
    return SimpleNamespace(
        kind="CORRIDOR",
        footprint=points or ((0,0),(128,0),(128,96),(124,104),(116,112),(104,124),(96,128),(0,128)),
        properties={"curve_representation":"PARAMETRIC_RADIUS","corner_radius_segments":6,"corner_radius_grid_size":16.0},
    )


def test_radius_source_survives_while_physical_derivation_becomes_bevel_chain():
    obj=rounded_object();before=deepcopy(obj.footprint)
    result=MapCurveApproximationService().derive(obj)
    assert obj.footprint==before
    assert set(result.footprint)=={(0.0,0.0),(128.0,0.0),(128.0,96.0),(96.0,128.0),(0.0,128.0)}
    assert all(value%16==0 for point in result.footprint for value in point)
    assert result.derived_vertex_count<result.source_vertex_count


def test_unsafe_grid_collapse_is_explicit_and_never_rewrites_svg():
    obj=rounded_object(((1,1),(6,1),(6,6),(1,6)));before=deepcopy(obj.footprint)
    with pytest.raises(ValueError,match="CURVE_APPROXIMATION_COLLAPSED"):
        MapCurveApproximationService().derive(obj)
    assert obj.footprint==before


def test_short_convex_bevel_is_not_misclassified_as_a_narrow_hollow_channel():
    derived=MapCurveApproximationService().derive(rounded_object())
    footprint=Footprint2D(points=[Point2D(*point) for point in derived.footprint])
    analysis=GeometryComplexityAnalyzer().analyze(footprint,16)
    assert analysis.hollow_supported and not analysis.wall_overlap_detected
    assert analysis.maximum_recommended_wall_thickness>=64


def test_convex_radius_grid_quantization_cannot_create_inward_staircase():
    obj=rounded_object(((0,0),(256,0),(256,224),(252,240),(240,252),(224,256),(0,256)))
    derived=MapCurveApproximationService().derive(obj)
    assert (240.0,240.0) not in derived.footprint
    footprint=Footprint2D(points=[Point2D(*point) for point in derived.footprint])
    assert footprint.is_convex


def test_concave_polyline_radius_derives_one_safe_bevel_not_a_grid_staircase():
    source=((0,0),(256,0),(256,64),(128,64),(128,192),(0,192));obj=rounded_object(source);candidate=SVGCornerRadiusService().propose(obj,(3,),32,13,16);obj.footprint=candidate.footprint
    result=MapCurveApproximationService().derive(obj)
    assert result.footprint==((0.0,0.0),(256.0,0.0),(256.0,64.0),(160.0,64.0),(128.0,96.0),(128.0,192.0),(0.0,192.0))
    assert all(value%16==0 for point in result.footprint for value in point)
    assert min(((b[0]-a[0])**2+(b[1]-a[1])**2)**.5 for a,b in zip(result.footprint,result.footprint[1:]+result.footprint[:1]))>16
