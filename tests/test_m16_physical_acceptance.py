import os
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest
from PySide6.QtCore import QSettings, QPointF, QPoint, Qt
from PySide6.QtTest import QTest
from dmd.core.geometry import Plane, create_box_brush
from dmd.gui.application import create_application
from dmd.gui.main_window import MainWindow
from dmd.project import DMDProject, PhysicalObject, PlaneSolidService, PortalSealValidator


@pytest.fixture(scope="module")
def app():
    return create_application([])


@pytest.fixture
def window(app, tmp_path):
    window = MainWindow(QSettings(str(tmp_path / "physical.ini"), QSettings.Format.IniFormat))
    yield window
    window.close()
    app.processEvents()


def add_group(project, name, boxes):
    obj = PhysicalObject(name, name, "BRUSH_GROUP", tuple(create_box_brush(*box, "textures/common/caulk") for box in boxes),
                         properties={"provenance": "MANUAL_PHYSICAL", "brush_ids": [f"brush:{name}:{i}" for i in range(len(boxes))]})
    project.physical_world.objects.append(obj)
    return obj


def test_slanted_structural_bounds_do_not_prove_a_sealed_perimeter():
    project = DMDProject.new("Slanted frame")
    obj = add_group(project, "left", [(60, 24, 18, 68, 32, 82)])
    obj.brushes[0].planes[4] = Plane(-1, 0, .25, 55.5)
    obj.brushes[0].planes[5] = Plane(1, 0, -.25, -63.5)
    assert PlaneSolidService().analyze(obj.brushes[0]).metrics is not None
    add_group(project, "rest", [(60, 68, 18, 68, 76, 82), (60, 24, 14, 68, 76, 22), (60, 24, 78, 68, 76, 86)])
    seal = PortalSealValidator().validate(project, (63.5, 28, 18, 64.5, 72, 82), 0, 16)
    assert seal.left == "UNSEALED" and seal.overall == "UNSEALED"


@pytest.mark.parametrize("operation,values", [("MOVE", (16, -32, 48)), ("ROTATE", (45, 0, 0)), ("ROTATE", (0, 45, 0)), ("ROTATE", (0, 0, 45)), ("SCALE", (1.5, 2, .5))])
@pytest.mark.parametrize("individual", [False, True])
def test_physical_preview_planes_equal_commit_and_undo(window, app, operation, values, individual):
    project = DMDProject.new("Decomposed L")
    obj = add_group(project, "L", [(0, 0, 0, 64, 32, 32), (0, 32, 0, 32, 96, 32)])
    window.document.replace_project(project)
    window.workspace.set_workspace("3D")
    selected = "brush:L:0" if individual else obj.id
    window.selection.select(selected)
    view = window.workspace.views["3D"]
    before = tuple(tuple(brush.planes) for brush in obj.brushes)
    assert view.begin_transform(operation)
    view._modal_transform["values"] = values
    preview = view._physical_preview_brushes()
    assert set(preview) == ({"brush:L:0"} if individual else {"brush:L:0", "brush:L:1"})
    assert tuple(tuple(brush.planes) for brush in obj.brushes) == before
    count = window.document.undo_stack.count()
    window._transform_3d_selection(operation, (selected,), values, view._modal_transform["gesture_id"])
    for index, brush_id in enumerate(obj.properties["brush_ids"]):
        assert tuple(obj.brushes[index].planes) == (tuple(preview[brush_id].planes) if brush_id in preview else before[index])
    assert window.document.undo_stack.count() == count + 1
    window.document.undo_stack.undo()
    assert tuple(tuple(brush.planes) for brush in obj.brushes) == before
    window.document.undo_stack.redo()
    assert tuple(obj.brushes[0].planes) == tuple(preview["brush:L:0"].planes)
    view._modal_transform = None


def test_hollow_group_plane_handles_and_transformed_faces_remain_visible(window, app):
    project = DMDProject.new("Hollow")
    boxes = [(0, 0, 0, 128, 128, 16), (0, 0, 112, 128, 128, 128),
             (0, 0, 16, 16, 128, 112), (112, 0, 16, 128, 128, 112),
             (16, 0, 16, 112, 16, 112), (16, 112, 16, 112, 128, 112)]
    obj = add_group(project, "hollow", boxes)
    window.document.replace_project(project)
    window.workspace.set_workspace("3D")
    window.show()
    window.selection.select(obj.id)
    view = window.workspace.views["3D"]
    view.set_view("Perspective")
    view.frame_selection()
    app.processEvents()
    view.begin_transform("MOVE")
    view._modal_transform.update(axis="XY", values=(16, 16, 0))
    view.paintGL()
    assert {name for name, _ in view._gizmo_handles} == {"X", "Y", "Z", "XY", "XZ", "YZ"}
    assert len(view._geometry_hits) == 36
    preview = view._physical_preview_brushes()
    assert len(preview) == 6
    for _depth, _polygon, _owner, component, face in view._geometry_hits:
        plane = preview[component.brush_id].planes[component.topology_index]
        assert all(abs(plane.a*x+plane.b*y+plane.c*z+plane.d) < 1e-5 for x, y, z in face)
    view._modal_transform = None


def test_dense_physical_scene_picks_nearest_face_in_perspective(window, app):
    project = DMDProject.new("Dense picking")
    for index in range(80):
        add_group(project, f"box{index}", [(index % 10 * 96, index // 10 * 96, 0, index % 10 * 96 + 32, index // 10 * 96 + 32, 32)])
    window.document.replace_project(project)
    window.workspace.set_workspace("3D")
    window.show()
    view = window.workspace.views["3D"]
    view.set_view("Perspective")
    view.camera.position = (-200, 16, 16)
    view.camera.yaw = 90
    view.camera.pitch = 0
    app.processEvents()
    view.paintGL()
    hit = view._exact_hit(QPointF(view.width()/2, view.height()/2))
    assert hit is not None and hit[2] == "box0"


@pytest.mark.parametrize("plane", ["XY", "XZ", "YZ"])
def test_physical_plane_handle_real_mouse_drag_commits_exact_preview(window, app, plane):
    project = DMDProject.new("Plane handle")
    obj = add_group(project, "cube", [(0, 0, 0, 128, 128, 128)])
    window.document.replace_project(project)
    window.workspace.set_workspace("3D")
    window.show()
    window.selection.select(obj.id)
    view = window.workspace.views["3D"]
    view.set_view("Perspective")
    view.frame_selection()
    app.processEvents()
    view.paintGL()
    polygon = dict(view._gizmo_handles)[plane]
    rect = polygon.boundingRect()
    candidates = [QPointF(rect.left()+rect.width()*x/10, rect.top()+rect.height()*y/10) for x in range(1,10) for y in range(1,10)]
    point = next(point.toPoint() for point in candidates if next((name for name, shape in reversed(view._gizmo_handles) if shape.containsPoint(QPointF(point.toPoint()), Qt.FillRule.OddEvenFill)), None) == plane)
    before = tuple(obj.brushes[0].planes)
    count = window.document.undo_stack.count()
    QTest.mousePress(view, Qt.MouseButton.LeftButton, pos=point)
    assert view._modal_transform["axis"] == plane
    QTest.mouseMove(view, point+QPoint(60, -40), 20)
    values = view._modal_transform["values"]
    assert any(values) and all(values[index] == 0 for index, axis in enumerate("XYZ") if axis not in plane)
    preview = tuple(view._physical_preview_brushes()["brush:cube:0"].planes)
    assert preview != before and tuple(obj.brushes[0].planes) == before
    QTest.mouseRelease(view, Qt.MouseButton.LeftButton, pos=point+QPoint(60, -40))
    assert tuple(obj.brushes[0].planes) == preview and window.document.undo_stack.count() == count+1
    window.document.undo_stack.undo()
    assert tuple(obj.brushes[0].planes) == before


def test_visportal_pair_resolves_physical_ownership_and_rejects_ambiguity(window):
    project=DMDProject.new("Pair selection")
    a=add_group(project,"physical:room",[(0,0,0,16,64,64)])
    b=add_group(project,"physical:corridor",[(64,0,0,80,64,64)])
    a.semantic_object_id="room";b.semantic_object_id="corridor"
    opening={"id":"opening:pair","source_semantic_id":"room","target_semantic_id":"corridor","bounds":[16,16,16,24,48,48]}
    project.physical_world.openings.append(opening)
    window.document.replace_project(project)
    window.selection.set_selection((a.id,b.id))
    assert window._selected_visportal_opening() is opening
    project.physical_world.openings.append({**opening,"id":"opening:other"})
    assert window._selected_visportal_opening() is None


def test_palette_visportal_cannot_bypass_structural_validation(window):
    before=len(window.document.project.physical_world.objects)
    count=window.document.undo_stack.count()
    window._place_technical("VISPORTAL",(0,0,0))
    assert len(window.document.project.physical_world.objects)==before
    assert window.document.undo_stack.count()==count and window._visportal_proposal is None
