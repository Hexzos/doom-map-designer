from dataclasses import replace
from pathlib import Path
import math
import sys

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from dmd.core.composite_staircase import (
    CompositeStairShape, CompositeStaircase, StairFlight, StairLanding, StairTurn,
)
from dmd.core.straight_staircase import StaircaseError, StraightStaircase
from dmd.core.vertical_connector import ConnectorAnchor, ConnectorStop, VerticalConnector, VerticalConnectorType
from dmd.diagnostics.bsp_isolation import _brush_vertices, _is_degenerate


def composite(shape=CompositeStairShape.L_SHAPED, turn=StairTurn.LEFT,
              total=12, first=6, width=64, rise=16, run=24,
              landing_depth=64, gap=16, downward=False, cross=False):
    heading=(1,0); n2=total-first
    p1=(first*run,0); right=(0,1); side=-1 if turn is StairTurn.LEFT else 1
    if shape is CompositeStairShape.L_SHAPED:
        f2=(0,side); p2=(p1[0], p1[1]+side*landing_depth)
    else:
        f2=(-1,0); p2=(p1[0], side*(width+gap))
    endpoint=(p2[0]+f2[0]*n2*run,p2[1]+f2[1]*n2*run)
    low=ConnectorAnchor(0,0,0,"main"); high=ConnectorAnchor(*endpoint,total*rise,"upper" if cross else "main")
    source,target=(high,low) if downward else (low,high)
    vc=VerticalConnector("composite","Composite",VerticalConnectorType.STAIRCASE,(
        ConnectorStop("source",source),ConnectorStop("target",target)))
    return CompositeStaircase(vc,shape,width,rise,run,landing_depth,heading,turn,first,gap)


def test_l_left_has_two_reused_flights_landing_and_exact_endpoint():
    item=composite()
    assert len(item.flights)==2 and all(isinstance(f,StairFlight) for f in item.flights)
    assert all(isinstance(f.staircase,StraightStaircase) for f in item.flights)
    assert isinstance(item.landing,StairLanding)
    assert item.flights[0].direction==pytest.approx((1,0))
    assert item.flights[1].direction==pytest.approx((0,-1))
    assert item.resolved_endpoint==(144,-208)


def test_l_right_is_mirrored_without_parameter_changes():
    left,right=composite(turn=StairTurn.LEFT),composite(turn=StairTurn.RIGHT)
    assert right.flights[1].direction==pytest.approx((0,1))
    assert left.total_step_count==right.total_step_count==12
    assert (left.width,left.rise,left.run)==(right.width,right.rise,right.run)
    assert left.resolved_endpoint[1]==-right.resolved_endpoint[1]


@pytest.mark.parametrize("gap",[0,24])
def test_u_shape_returns_parallel_with_explicit_gap(gap):
    item=composite(CompositeStairShape.U_SHAPED,gap=gap)
    assert item.flights[0].direction==pytest.approx((1,0))
    assert item.flights[1].direction==pytest.approx((-1,0))
    assert item.flights[1].start_anchor.y==pytest.approx(-(item.width+gap))
    assert item.resolved_endpoint==(0,-(item.width+gap))


def test_balanced_even_and_odd_split_policy_is_floor_then_remainder():
    even=replace(composite(),first_flight_steps=None)
    odd=replace(composite(total=11,first=5),first_flight_steps=None)
    assert even.flight_step_counts==(6,6)
    assert odd.flight_step_counts==(5,6)


def test_explicit_split_and_landing_elevation():
    item=composite(first=5)
    assert item.flight_step_counts==(5,7)
    assert item.landing_elevation==80
    assert item.flights[0].end_anchor.z==item.flights[1].start_anchor.z==80


@pytest.mark.parametrize("first",[0,-1,12,13])
def test_invalid_split_rejected(first):
    with pytest.raises(StaircaseError) as error: composite(first=first)
    assert error.value.code=="STAIR_INVALID_FLIGHT_SPLIT"


@pytest.mark.parametrize("field,value,code",[
    ("landing_depth",0,"STAIR_INVALID_LANDING_DEPTH"),
    ("landing_depth",math.inf,"STAIR_INVALID_LANDING_DEPTH"),
    ("flight_gap",-1,"STAIR_INVALID_FLIGHT_GAP"),
    ("initial_heading",(0,0),"STAIR_INVALID_INITIAL_HEADING"),
])
def test_composite_parameter_diagnostics(field,value,code):
    item=composite(); values={field:value}
    with pytest.raises(StaircaseError) as error: replace(item,**values)
    assert error.value.code==code


def test_endpoint_mismatch_never_moves_target_or_parameters():
    item=composite(); original=item.connector.target_anchor
    bad=item.connector.with_replaced_anchor("target",replace(original,x=original.x+1))
    with pytest.raises(StaircaseError) as error: replace(item,connector=bad)
    assert error.value.code=="STAIR_COMPOSITE_ENDPOINT_MISMATCH"
    assert bad.target_anchor.x==original.x+1


def test_every_flight_and_landing_brush_is_convex_and_nondegenerate():
    for item in (composite(),composite(CompositeStairShape.U_SHAPED)):
        brushes=item.generate_brushes()
        assert len(brushes)==item.total_step_count+1
        assert not any(_is_degenerate(brush) for brush in brushes)
        assert all(len(_brush_vertices(brush))==8 for brush in brushes)


def test_downward_semantics_preserved_with_upward_physical_geometry():
    item=composite(downward=True)
    assert item.connector.signed_vertical_delta<0
    assert min(p[2] for b in item.generate_brushes() for p in _brush_vertices(b))==8
    assert max(p[2] for b in item.generate_brushes() for p in _brush_vertices(b))==192


def test_same_and_cross_deck_are_both_supported_without_stack():
    assert composite().connector.source_anchor.deck_id==composite().connector.target_anchor.deck_id
    assert composite(cross=True).connector.source_anchor.deck_id != composite(cross=True).connector.target_anchor.deck_id


def test_grid_analysis_and_fine_warning():
    aligned=composite(width=64,rise=16,run=16,landing_depth=64,gap=16)
    assert not aligned.aligned_to_16 and aligned.aligned_to_8
    fine=composite(total=4,first=2,width=32,rise=4,run=3,landing_depth=4,gap=1)
    assert not fine.aligned_to_8 and fine.warnings==("STAIR_FINE_PRECISION",)
