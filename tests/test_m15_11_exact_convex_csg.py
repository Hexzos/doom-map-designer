from dmd.core.geometry import create_box_brush, create_convex_prism_brush
from dmd.project.physical_authoring import AuthoringStatus, PhysicalCSGService
from dmd.project.physical_editing import PhysicalSafetyStatus, PlaneSolidService


def triangle():
    return create_convex_prism_brush([(0,0),(256,0),(0,256)],0,32,"textures/target")


def test_aabb_overlap_without_solid_overlap_does_not_cut_triangular_prism():
    target=triangle();cutter=create_box_brush(200,200,-1,216,216,33,"textures/cutter")
    result=PhysicalCSGService().subtract(target,cutter)
    assert result.can_commit and result.brushes==(target,)
    assert result.metadata=={"exact_intersection":False,"aabb_overlap":True}


def test_aabb_overlap_without_solid_overlap_has_empty_exact_intersection():
    result=PhysicalCSGService().intersect(triangle(),create_box_brush(200,200,-1,216,216,33))
    assert result.status is AuthoringStatus.EMPTY and not result.brushes
    assert result.metadata["aabb_overlap"] is True and result.metadata["exact_intersection"] is False


def test_non_axis_convex_intersection_preserves_diagonal_plane_and_is_safe():
    result=PhysicalCSGService().intersect(triangle(),create_box_brush(96,32,-1,192,96,33))
    assert result.can_commit and len(result.brushes)==1
    brush=result.brushes[0]
    assert any(abs(plane.a)>1e-6 and abs(plane.b)>1e-6 for plane in brush.planes)
    assert PlaneSolidService().analyze(brush).status is PhysicalSafetyStatus.SAFE


def test_non_axis_subtract_emits_only_safe_convex_fragments():
    result=PhysicalCSGService().subtract(triangle(),create_box_brush(32,32,-1,96,96,33,"textures/cutter"))
    assert result.can_commit and result.metadata["exact_halfspace_csg"] is True
    assert all(PlaneSolidService().analyze(brush).status is PhysicalSafetyStatus.SAFE for brush in result.brushes)
    assert any(surface.material=="textures/cutter" for brush in result.brushes for surface in brush.surfaces)
