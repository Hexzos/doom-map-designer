from tests.test_fg import sample,build,options,prepare,window
from PySide6.QtTest import QTest
from dmd.project.boundary_connections import BoundaryConnectionService


def triangle():
    p=sample()
    r,c=p.semantic_world.objects
    r.footprint=((256,240),(576,240),(416,-80))
    c.footprint=((0,0),(376,0),(312,128),(0,128))
    BoundaryConnectionService().refresh_project(p)
    return p


def test_triangle():
    p=triangle()
    r,c=p.semantic_world.objects
    opt=options(r,c,16)[0]
    assert opt.solution=='Direct' and opt.points==c.footprint
    staged,_=prepare(p,r.id,c.id,opt,16)
    for project in (staged,p):
        build(project)
        opening,=project.physical_world.openings
        assert opening['contact_axis']=='local'
        assert opening['width']==64


def test_triangle_ui(window,tmp_path):
    w=window
    w.document.replace_project(triangle())
    w.desktop.extrude_design.click()
    panel=w.workspace.extrusion_panel
    panel.preview_button.click()
    assert panel.generate_button.isEnabled(),panel.action_state.text()
    panel.generate_button.click()
    opening,=w.document.project.physical_world.openings
    assert opening['contact_axis']=='local'
    w.workspace_actions['3D'].trigger()
    w.workspace.views['3D'].frame_project()
    QTest.qWait(200)
    w.grab().save(str(tmp_path/'triangle.png'))


def test_draw_diamond(window):
    from dmd.gui.primitives import PrimitiveShape
    from dmd.project.model import DMDProject
    w=window
    w.document.replace_project(DMDProject.new('Draw'))
    v=w.workspace.views['SVG']
    ids=[]
    for kind,shape,a,b in [('ROOM',PrimitiveShape.DIAMOND,(272,-128),(528,128)),
                             ('CORRIDOR',PrimitiveShape.RECTANGLE,(0,0),(256,112))]:
        obj=v.create_shape('REFERENCE',w._active_deck(),a,b,w.document,shape)
        w.assign_semantic_to_object(kind,obj.id)
        ids.append(obj.id)
    w.selection.set_selection(ids)
    assert w.desktop.connect_pair.isVisible()
    w.desktop.connect_pair.click()
    dialog=w.construction.active
    assert dialog.token,dialog.status.text()
    dialog.accept_button.click()
    w.desktop.extrude_design.click()
    panel=w.workspace.extrusion_panel
    assert panel.preview_button.isEnabled(),panel.action_state.text()
    panel.preview_button.click()
    assert panel.generate_button.isEnabled(),panel.action_state.text()
    panel.generate_button.click()
    assert len(w.document.project.physical_world.openings)==1


def test_draw_triangle_deck(window):
    from dmd.gui.commands.vector_commands import CreateSemanticShapeCommand
    from dmd.project.model import DMDProject
    w=window
    w.document.replace_project(DMDProject.new('Draw'))
    ids=[]
    for src in triangle().semantic_world.objects:
        cmd=CreateSemanticShapeCommand(w.document.project,'REFERENCE',None,src.footprint,
                                       on_change=w.document.notify_content_changed)
        w.document.push(cmd)
        w.assign_semantic_to_object(src.kind,cmd.created.id)
        ids.append(cmd.created.id)
    w.selection.set_selection(ids)
    w._run_deck_action('create')
    w.desktop.extrude_design.click()
    panel=w.workspace.extrusion_panel
    assert panel.preview_button.isEnabled(),panel.action_state.text()
    panel.preview_button.click()
    assert panel.generate_button.isEnabled(),panel.action_state.text()
    panel.generate_button.click()
    assert w.document.project.physical_world.openings[0]['contact_axis']=='local'


def test_reference_guidance(window):
    w=window
    w.create_semantic_shape('REFERENCE')
    w.desktop.extrude_design.click()
    assert w.workspace.current=='SVG'
    assert w.tools_panel.svg_tabs.tabText(w.tools_panel.svg_tabs.currentIndex())=='Semantic'
