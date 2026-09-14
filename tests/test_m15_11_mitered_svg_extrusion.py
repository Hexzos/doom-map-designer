from types import SimpleNamespace

from dmd.core.extrusion import mitered_boundary_wall_quad
from dmd.core.geometry import create_convex_prism_brush
from dmd.project.physical_editing import PhysicalSafetyStatus,PlaneSolidService
from dmd.project.resolved_construction import ResolvedBoundarySegment,ResolvedRoomConstruction,build_resolved_room_shell


RECT=((0,0),(128,0),(128,96),(0,96))


def test_authored_corner_endpoints_receive_diagonal_miter_join():
    quad=mitered_boundary_wall_quad(RECT,0,(0,0),(128,0),16)
    assert quad==((0,0),(128,0),(112.0,16.0),(16.0,16.0))
    brush=create_convex_prism_brush(list(quad),0,128)
    assert PlaneSolidService().analyze(brush).status is PhysicalSafetyStatus.SAFE


def test_opening_cut_inside_edge_keeps_square_endpoints():
    quad=mitered_boundary_wall_quad(RECT,0,(32,0),(96,0),16)
    assert quad==((32,0),(96,0),(96.0,16.0),(32.0,16.0))


def test_resolved_svg_room_uses_same_miter_policy_for_all_authored_corners():
    segments=tuple(ResolvedBoundarySegment("room",index,a,b,"GENERATE_WALL") for index,(a,b) in enumerate(zip(RECT,RECT[1:]+RECT[:1])))
    obj=SimpleNamespace(footprint=RECT,base_z=0,height=128,thickness=16)
    shell=build_resolved_room_shell(obj,ResolvedRoomConstruction("room",segments))
    assert len(shell.wall_brushes)==4
    assert all(PlaneSolidService().analyze(brush).status is PhysicalSafetyStatus.SAFE for brush in shell.wall_brushes)
    first=PlaneSolidService().analyze(shell.wall_brushes[0]).metrics
    xy={(round(x,6),round(y,6)) for x,y,_z in first.vertices}
    assert xy=={(0,0),(128,0),(112,16),(16,16)}
