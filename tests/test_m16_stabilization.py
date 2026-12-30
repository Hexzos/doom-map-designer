import pytest
from PySide6.QtCore import QPointF, Qt
from PySide6.QtGui import QKeyEvent
from tests.test_m16_physical_acceptance import app, window, add_group
from dmd.project import DMDProject, PlaneSolidService, TechnicalEntityService, VisportalValidator
from dmd.project.physical_authoring import PhysicalCSGService, TECHNICAL_KEY


def selected_box(window):
    project = DMDProject.new('Stabilization')
    obj = add_group(project, 'box', [(0, 0, 0, 128, 128, 64)])
    window.document.replace_project(project)
    window.selection.select(obj.id)
    return project, obj, window.workspace.views['3D']


@pytest.mark.parametrize('delta', [8, -8, 1])
def test_grid_half_steps_and_no_empty_history(window, delta):
    project, obj, view = selected_box(window)
    window.grid.set_value(16)
    count = window.document.undo_stack.count()
    window._transform_3d_selection('MOVE', (obj.id,), (delta, 0, 0), 'grid')
    expected = window.grid.quantize(delta)
    assert PlaneSolidService().analyze(obj.brushes[0]).metrics.bounds[0] == expected
    assert window.document.undo_stack.count() == count + bool(expected)


def test_enter_commits_modal(window):
    project, obj, view = selected_box(window)
    view.begin_transform('MOVE')
    view._modal_transform.update(values=(16, 0, 0), start=QPointF())
    view.keyPressEvent(QKeyEvent(QKeyEvent.Type.KeyPress, Qt.Key.Key_Return, Qt.KeyboardModifier.NoModifier))
    assert view._modal_transform is None
    assert PlaneSolidService().analyze(obj.brushes[0]).metrics.bounds[0] == 16


def test_point_light_rejects_rotation_without_exception(window):
    project, obj, view = selected_box(window)
    entity = TechnicalEntityService().point_light(project, (64, 64, 96))
    project.physical_world.extensions[TECHNICAL_KEY] = [entity]
    window.selection.select(entity['id'])
    assert not view.begin_transform('ROTATE')
    window._transform_3d_selection('ROTATE', (entity['id'],), (0, 0, 45), 'unsupported')
    assert window.document.undo_stack.count() == 0


def test_rotated_face_extrusion_follows_plane(window):
    project, obj, view = selected_box(window)
    solid = PlaneSolidService().rotated(obj.brushes[0], 35, 'Y')
    face = solid.planes[1]
    proposal = PhysicalCSGService().extrude_face(solid, 1, 16)
    assert proposal.can_commit
    vertices = PlaneSolidService().analyze(proposal.brushes[0]).metrics.vertices
    distances = [face.a*x + face.b*y + face.c*z + face.d for x,y,z in vertices]
    assert min(distances) == pytest.approx(0, abs=1e-6)
    assert max(distances) == pytest.approx(16)


def test_player_manual_brush_uses_top(window):
    project, obj, view = selected_box(window)
    window._place_technical_in_selection('PLAYER_SPAWN')
    entity = project.physical_world.extensions[TECHNICAL_KEY][0]
    assert entity['origin'][2] >= 65


@pytest.mark.parametrize('kind', ['POINT_LIGHT', 'PROJECTED_LIGHT'])
def test_light_below_ceiling_after_coarse_snap(window, kind):
    project, obj, view = selected_box(window)
    obj.brushes = (obj.brushes[0],)
    obj.properties['brush_roles'] = ['CEILING']
    window.grid.set_value(64)
    window._place_technical_in_selection(kind)
    entity = project.physical_world.extensions[TECHNICAL_KEY][0]
    assert entity['origin'][2] < 0


def test_partial_near_plane_brush_remains_pickable(window, app):
    project, obj, view = selected_box(window)
    window.workspace.set_workspace('3D')
    view.set_view('Perspective')
    view.camera.position = (-1, 64, 32)
    view.camera.yaw = 90
    view.camera.pitch = 0
    view.camera.near_clip = 8
    view.paintGL()
    assert view._geometry_hits
    assert view._exact_hit(QPointF(view.width()/2, view.height()/2)) is not None


def test_advanced_manual_unsealed_rejected():
    proposal = VisportalValidator().create((0,0,0,1,64,64), 16, project=DMDProject.new('Unsealed'), advanced=True)
    assert not proposal.can_commit


def manual_portal_preview(window):
    project=DMDProject.new('Sealed manual portal')
    from dmd.project import SemanticObject
    project.semantic_world.objects.append(SemanticObject('room','Room','ROOM',None,footprint=((0,0),(128,0),(128,128),(0,128)),height=128,thickness=16))
    add_group(project,'frame',[(0,24,14,128,32,86),(0,68,14,128,76,86),(0,24,14,128,76,22),(0,24,78,128,76,86)])
    window.document.replace_project(project)
    panel=window.tools_panel;panel.visportal_advanced.setChecked(True)
    for key,value in dict(position=63.5,u_min=28,u_max=72,v_min=18,v_max=82).items():panel.visportal_bounds_controls[key].setValue(value)
    panel.visportal_manual_button.click()
    assert window._visportal_proposal.can_commit
    assert not project.physical_world.extensions.get(TECHNICAL_KEY)
    return project


def test_visportal_move_seal_undo_persistence_export(window,tmp_path):
    from dmd.persistence import serialize_project,deserialize_project
    from dmd.exporters.doom3_map_exporter import Doom3MapExporter
    project=manual_portal_preview(window)
    window._run_brush_tool('accept_visportal')
    entity=project.physical_world.extensions[TECHNICAL_KEY][0];identifier=entity['id']
    before=serialize_project(project);count=window.document.undo_stack.count()
    view=window.workspace.views['3D'];view.begin_transform('MOVE');view._modal_transform['values']=(16,0,0)
    preview=view._physical_preview_brushes();assert preview
    window._transform_3d_selection('MOVE',(identifier,),(16,0,0),'portal:1')
    assert window.document.undo_stack.count()==count+1
    entity=project.physical_world.extensions[TECHNICAL_KEY][0]
    assert entity['bounds'][0]==79.5
    obj=next(obj for obj in project.physical_world.objects if obj.id in entity['owned_physical_ids'])
    assert obj.properties['portal_seal']['overall']=='VALID'
    assert tuple(obj.brushes[0].planes)==tuple(next(iter(preview.values())).planes)
    after=serialize_project(project)
    window.document.undo_stack.undo();assert serialize_project(project)==before
    window.document.undo_stack.redo();assert serialize_project(project)==after
    restored=deserialize_project(after)
    path=Doom3MapExporter().export_project(restored.as_map_project(),tmp_path/'moved.map',include_player_start=False,include_light=False)
    text=path.read_text(encoding='utf-8');assert 'textures/editor/visportal' in text and '79.5' in text
    window._transform_3d_selection('MOVE',(identifier,),(0,32,0),'portal:invalid')
    assert serialize_project(project)==after and window.document.undo_stack.count()==count+1


def test_manual_portal_cancel_stale_and_conflict(window):
    project=manual_portal_preview(window)
    window._run_brush_tool('cancel_visportal');assert window._visportal_proposal is None and window.document.undo_stack.count()==0
    window.tools_panel.visportal_manual_button.click();project.physical_world.objects.clear()
    window._run_brush_tool('accept_visportal');assert window.document.undo_stack.count()==0
    project=manual_portal_preview(window);window._run_brush_tool('accept_visportal')
    window.tools_panel.visportal_manual_button.click();assert window._visportal_proposal is None


@pytest.mark.parametrize('operation', ['MOVE','ROTATE','SCALE'])
def test_gizmo_handles_drag_commit_cancel(window,app,operation):
    from PySide6.QtTest import QTest
    from PySide6.QtCore import QPoint
    project,obj,view=selected_box(window);window.workspace.set_workspace('3D');window.show();view.set_view('Perspective');view.frame_selection();app.processEvents()
    assert view.begin_transform(operation)
    view.paintGL();assert {'X','Y','Z'} <= {name for name,_ in view._gizmo_handles}
    polygon=next(polygon for name,polygon in view._gizmo_handles if name=='X')
    # A stroke polygon vertex is within the actual handle hit tolerance.
    point=polygon[1].toPoint()
    QTest.mousePress(view,Qt.MouseButton.LeftButton,Qt.KeyboardModifier.NoModifier,point)
    assert view._modal_transform['axis']=='X'
    QTest.mouseMove(view,point+QPoint(45,-15));QTest.keyClick(view,Qt.Key.Key_Return)
    assert window.document.undo_stack.count()==1 and view._modal_transform is None
    QTest.mouseRelease(view,Qt.MouseButton.LeftButton,Qt.KeyboardModifier.NoModifier,point+QPoint(45,-15))
    assert window.document.undo_stack.count()==1
    assert view.begin_transform(operation);QTest.keyClick(view,Qt.Key.Key_Escape)
    assert window.document.undo_stack.count()==1 and view._modal_transform is None


@pytest.mark.parametrize('kind',['mesh','technical'])
@pytest.mark.parametrize('delta',[8,-8,1])
def test_other_objects_use_identical_grid(window,tmp_path,kind,delta):
    project,obj,view=selected_box(window);window.grid.set_value(16)
    if kind=='mesh':
        from tests.test_m16_3d_workspace_gui import add_mesh
        mesh=add_mesh(window,tmp_path);identifier=mesh.id
        position=lambda:next(m.transform.position for m in project.imported_meshes if m.id==identifier)
    else:
        entity=TechnicalEntityService().point_light(project,(0,0,0));project.physical_world.extensions[TECHNICAL_KEY]=[entity];identifier=entity['id'];position=lambda:entity['origin']
    count=window.document.undo_stack.count();expected=window.grid.quantize(delta)
    window._transform_3d_selection('MOVE',(identifier,),(delta,0,0),'grid')
    assert position()[0]==expected and window.document.undo_stack.count()==count+bool(expected)


@pytest.mark.parametrize('operation,values',[('MOVE',(16,0,0)),('ROTATE',(25,0,0)),('SCALE',(2,1,1))])
@pytest.mark.parametrize('orientation',['WORLD','LOCAL'])
def test_rotated_mesh_preview_equals_commit(window,tmp_path,operation,values,orientation):
    from tests.test_m16_3d_workspace_gui import add_mesh
    from dmd.project.model import Transform3D
    mesh=add_mesh(window,tmp_path);mesh=next(m for m in window.document.project.imported_meshes if m.id==mesh.id)
    mesh.transform=Transform3D((64,32,16),(20,30,45),(1,1,1));view=window.workspace.views['3D'];view.set_transform_orientation(orientation);window.selection.select(mesh.id);view.begin_transform(operation);view._modal_transform['values']=values
    source=view._mesh_world_vertices(mesh);preview=view._preview_vertices(mesh.id,source,view._center(source));count=window.document.undo_stack.count()
    window._transform_3d_selection(operation,(mesh.id,),values,'mesh')
    assert view._mesh_world_vertices(mesh)==preview
    assert window.document.undo_stack.count()==count+(0 if operation=='SCALE' and orientation=='WORLD' else 1)


def test_extrude_preview_commit_and_history(window):
    from dmd.gui.selection import ComponentRef
    project,obj,view=selected_box(window);obj.brushes=(PlaneSolidService().rotated(obj.brushes[0],35,'Y'),)
    component=ComponentRef(obj.id,'brush:box:0','FACE','brush:box:0:face:1',1);window.selection.select_component(component)
    view.begin_transform('EXTRUDE');view._modal_transform['values']=(16,0,0);view.paintGL()
    faces=[hit[4] for hit in view._geometry_hits if hit[2]!=obj.id];assert faces
    window._transform_3d_selection('EXTRUDE',tuple(window.selection.selected_ids),(16,0,0),'extrude')
    created=project.physical_world.objects[-1];vertices=PlaneSolidService().analyze(created.brushes[0]).metrics.vertices
    assert all(any(sum((p[i]-v[i])**2 for i in range(3))<1e-8 for v in vertices) for face in faces for p in face)
    window.document.undo_stack.undo();assert len(project.physical_world.objects)==1
    window.document.undo_stack.redo();assert len(project.physical_world.objects)==2


@pytest.mark.parametrize('axis',[0,1,2])
def test_manual_portal_orientation_and_degenerate_bounds(axis):
    from tests.support.generate_m16_stabilization_maps import build
    from dmd.core.geometry import create_box_brush
    from dmd.project import PhysicalObject
    project=DMDProject.new('Orientation')
    # Rotate the same four-edge frame by permuting its world coordinates.
    order=(axis,(axis+1)%3,(axis+2)%3)
    def permute(bounds):
        result=[0.]*6
        for source,target in enumerate(order):result[target]=bounds[source];result[target+3]=bounds[source+3]
        return tuple(result)
    boxes=[(0,24,14,128,32,86),(0,68,14,128,76,86),(0,24,14,128,76,22),(0,24,78,128,76,86)]
    project.physical_world.objects.append(PhysicalObject('frame','Frame','BRUSH_GROUP',tuple(create_box_brush(*permute(b),'textures/common/caulk') for b in boxes)))
    bounds=permute((63.5,28,18,64,72,82));proposal=VisportalValidator().create(bounds,16,project=project,advanced=True)
    assert proposal.can_commit and proposal.metadata['thin_axis']==axis
    bad=list(bounds);bad[axis+3]=bad[axis]
    assert not VisportalValidator().create(tuple(bad),16,project=project,advanced=True).can_commit


def test_two_engine_fixtures_have_expected_seal():
    from tests.support.generate_m16_stabilization_maps import build
    from dmd.project import PortalSealValidator
    for invalid in (False,True):
        project=build(invalid);portal=project.physical_world.extensions[TECHNICAL_KEY][0]
        assert PortalSealValidator().validate(project,portal['bounds'],0,16).valid is not invalid
        names=[entity['name'] for entity in project.physical_world.extensions[TECHNICAL_KEY]]
        assert len(names)==len(set(names)), 'Doom 3 rejects duplicate entity names at runtime'


def test_two_selected_regions_receive_one_light_each(window):
    project,obj,view=selected_box(window);obj.properties['brush_roles']=['CEILING']
    other=add_group(project,'other',[(256,0,0,384,128,64)]);other.properties['brush_roles']=['CEILING']
    window.selection.select(obj.id);window.selection.select(other.id,toggle=True)
    window._place_technical_in_selection('POINT_LIGHT')
    assert len(project.physical_world.extensions[TECHNICAL_KEY])==2

