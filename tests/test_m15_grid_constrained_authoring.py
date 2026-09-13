from dmd.gui.snapping import GridService, SnapService
from dmd.gui.viewports.first_person_noclip import FirstPersonNoclipController
from dmd.project import BrushAuthoringService, PlaneSolidService


def test_world_grid_is_stable_across_zoom_and_zero():
    grid=GridService(16)
    assert grid.visible_levels(.02)==grid.visible_levels(100)==(128,16)
    assert [grid.quantize(value) for value in (-21.7,-8,0,8,21.7)]==[-16,0,0,16,16]


def test_grid_translation_is_rigid_and_preserves_off_grid_offset():
    snap=SnapService(GridService(16));points=((3.25,7.5),(19.25,7.5),(11.25,21.5))
    translation=snap.snap_point(30.2,-17.9)
    moved=tuple((x+translation[0],y+translation[1]) for x,y in points)
    assert translation==(32,-16)
    assert all((b[0]-a[0],b[1]-a[1])==translation for a,b in zip(points,moved))


def test_brush_creation_snap_on_and_off_share_preview_coordinates():
    service=BrushAuthoringService()
    snapped=service.create((37.2,51.8),(109.3,98.1),0,128,16,snap=True)
    free=service.create((37.2,51.8),(109.3,98.1),0,128,16,snap=False)
    assert PlaneSolidService().analyze(snapped.brushes[0]).metrics.bounds[:2]==(32,48)
    assert PlaneSolidService().analyze(snapped.brushes[0]).metrics.bounds[3:5]==(112,96)
    assert PlaneSolidService().analyze(free.brushes[0]).metrics.bounds[:2]==(37.2,51.8)
    assert PlaneSolidService().analyze(free.brushes[0]).metrics.bounds[3:5]==(109.3,98.1)


def test_free_camera_movement_never_changes_configured_fov():
    camera=FirstPersonNoclipController();camera.state.fov_y=73.0
    camera.press("forward");camera.update(.12);camera.release("forward")
    assert camera.state.fov_y==73.0
