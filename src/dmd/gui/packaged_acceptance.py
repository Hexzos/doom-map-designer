"""Bounded acceptance probe executed identically from source and the frozen app.

This is an explicit CLI diagnostic, not an authoring workflow or test suite.
Native file choosers and human visual acceptance remain separate checks.
"""
from pathlib import Path
import json
import platform
import sys
import traceback

from PySide6 import __version__ as qt_binding_version
from PySide6.QtCore import QPoint, Qt, QSettings
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from dmd.gui.runtime import is_frozen


def run_m16_smoke(window, args):
    from dmd.gui.commands import AcceptObjImportCommand, DeleteVisportalTechnicalCommand
    from dmd.gui.snapping import SnapMode
    from dmd.project import ObjImportService, PlaneSolidService
    from dmd.project.physical_authoring import TECHNICAL_KEY
    from dmd.persistence import serialize_project
    from dmd.exporters.doom3_map_exporter import Doom3MapExporter

    output=Path(args.smoke_output or 'm16-smoke.json').resolve()
    output.parent.mkdir(parents=True,exist_ok=True)
    artifacts=output.parent/output.stem
    artifacts.mkdir(exist_ok=True)
    result={'frozen':is_frozen(),'python':platform.python_version(),'pyside6':qt_binding_version,
            'executable':sys.executable,'checks':{},'manual':['Native file chooser interaction','Human visual/layout acceptance']}
    checks=result['checks']
    def record(name, condition, **details):
        checks[name]={'status':'PASS' if condition else 'FAIL',**details}
        if not condition:raise AssertionError(name)
    def render():
        QApplication.processEvents();view.update();QTest.qWait(100);view.paintGL()

    try:
        if not args.project:raise ValueError('--m16-smoke requires a .dmd fixture')
        project=window.open_project(args.project)
        record('project_open',bool(project),project_id=project.identity.id)
        window.resize(1280,900);window.show();window.workspace.set_workspace('3D')
        view=window.workspace.views['3D'];view.set_view('Perspective');view.frame_project();render()
        record('workspace_perspective',window.workspace.current=='3D' and view.view_mode.value=='Perspective')
        record('rendered_geometry',bool(view._geometry_hits),faces=len(view._geometry_hits),opengl_valid=view.isValid())
        window.grab().save(str(artifacts/'workspace.png'))

        block=window.create_physical_block((32,32,16,64,64,48));window.selection.select(block.id);view.frame_selection();render()
        record('selection',window.selection.primary_id==block.id and block.id in view.highlighted)
        for operation in ('MOVE','ROTATE','SCALE'):
            before=window.document.undo_stack.count();assert view.begin_transform(operation);render()
            polygon=next(p for name,p in view._gizmo_handles if name=='X')
            rect=polygon.boundingRect().toAlignedRect().intersected(view.rect())
            # Choose a real interior hit; a rounded stroke boundary vertex can
            # fall outside at a different display scale or Qt platform backend.
            point=next(QPoint(x,y) for y in range(rect.top()+2,rect.bottom()-1,2)
                       for x in range(rect.left()+2,rect.right()-1,2)
                       if next((name for name,p in reversed(view._gizmo_handles)
                                if p.containsPoint(QPoint(x,y),Qt.FillRule.OddEvenFill)),None)=='X')
            QTest.mousePress(view,Qt.MouseButton.LeftButton,Qt.KeyboardModifier.NoModifier,point)
            assert view._modal_transform['axis']=='X'
            QTest.mouseMove(view,point+QPoint(45,-15));QTest.keyClick(view,Qt.Key.Key_Return)
            QTest.mouseRelease(view,Qt.MouseButton.LeftButton,Qt.KeyboardModifier.NoModifier,point+QPoint(45,-15))
            record('gizmo_'+operation.lower(),view._modal_transform is None and window.document.undo_stack.count()==before+1)
            window.document.undo_stack.undo();window.document.undo_stack.redo()
            view.begin_transform(operation);QTest.keyClick(view,Qt.Key.Key_Escape)
            assert view._modal_transform is None

        window.grid.set_value(16);window.snap.set_enabled(SnapMode.GRID,True)
        count=window.document.undo_stack.count();window._transform_3d_selection('MOVE',(block.id,),(1,0,0),'smoke:no-op')
        assert window.document.undo_stack.count()==count
        block_bounds=lambda:PlaneSolidService().analyze(next(o for o in project.physical_world.objects if o.id==block.id).brushes[0]).metrics.bounds
        before=block_bounds()[0]
        window._transform_3d_selection('MOVE',(block.id,),(8,0,0),'smoke:half-grid')
        after=block_bounds()[0]
        record('grid',abs(after-before-16)<1e-6)

        obj_path=artifacts/'reference.obj'
        obj_path.write_text('v 0 0 0\nv 64 0 0\nv 0 64 0\nvt 0 0\nvt 1 0\nvt 0 1\nf 1/1 2/2 3/3\n',encoding='utf-8')
        service=ObjImportService();source,session,mesh=service.candidate(service.parse(obj_path))
        window.document.push(AcceptObjImportCommand(project,source,session,mesh,window.document.notify_content_changed))
        window.selection.select(mesh.id);window._transform_3d_selection('MOVE',(mesh.id,),(32,16,0),'smoke:obj')
        current=next(m for m in project.imported_meshes if m.id==mesh.id)
        record('obj_import_transform',current.transform.position==(32,16,0),vertices=len(current.mesh.vertices))
        window.assign_material_to_selection('textures/common/caulk')
        record('materials',current.material_override=='textures/common/caulk')

        # Use isolated authored surfaces, outside the fixture's structural shell.
        floor=window.create_physical_block((384,0,0,512,128,32));window.selection.select(floor.id)
        window._place_technical_in_selection('PLAYER_SPAWN')
        entities=project.physical_world.extensions[TECHNICAL_KEY]
        player=entities[-1];record('player_spawn',player['kind']=='PLAYER_SPAWN' and player['origin'][2]>32)
        ceiling=window.create_physical_block((384,0,192,512,128,208))
        next(o for o in project.physical_world.objects if o.id==ceiling.id).properties['brush_roles']=['CEILING']
        for kind in ('POINT_LIGHT','PROJECTED_LIGHT'):
            window.selection.select(ceiling.id);window._place_technical_in_selection(kind);light=entities[-1]
            record(kind.lower(),light['kind']=='LIGHT' and light['origin'][2]<192 and light['light_type']==kind.split('_')[0])

        portal=next(e for e in entities if e['kind']=='VISPORTAL');bounds=portal['bounds'][:]
        window.document.push(DeleteVisportalTechnicalCommand(project,portal['id'],window.document.notify_content_changed))
        panel=window.tools_panel;panel.visportal_advanced.setChecked(True);panel.visportal_plane.setCurrentIndex(0)
        for key,value in dict(position=bounds[0],u_min=bounds[1],u_max=bounds[4],v_min=bounds[2],v_max=bounds[5]).items():panel.visportal_bounds_controls[key].setValue(value)
        panel.visportal_manual_button.click();assert window._visportal_proposal.can_commit
        window._run_brush_tool('accept_visportal')
        portal=next(e for e in entities if e['kind']=='VISPORTAL');window.grid.set_value(1)
        window._transform_3d_selection('MOVE',(portal['id'],),(1,0,0),'smoke:portal')
        record('visportal',portal['bounds'][0]==bounds[0]+1)

        saved=artifacts/'roundtrip.dmd';window.save_as(str(saved));before=serialize_project(project)
        reopened=window.open_project(str(saved));after=serialize_project(reopened)
        record('save_reload',before==after)
        exported=artifacts/'roundtrip.map'
        Doom3MapExporter().export_project(reopened.as_map_project(),exported,include_player_start=False,include_light=False)
        text=exported.read_text(encoding='utf-8')
        record('export_map','textures/editor/visportal' in text and '"classname" "info_player_start"' in text and '"light_target"' in text,path=str(exported))
        view.frame_project();render();window.grab().save(str(artifacts/'final.png'))
    except Exception:
        result['exception']=traceback.format_exc()
    result['status']='FAIL' if 'exception' in result or any(value['status']=='FAIL' for value in checks.values()) else 'PASS'
    output.write_text(json.dumps(result,indent=2)+'\n',encoding='utf-8')
    # No close prompt or settings writes are needed for this isolated probe.
    window.hide()
    return 0 if result['status']=='PASS' else 1
