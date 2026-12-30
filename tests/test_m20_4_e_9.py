from PySide6.QtTest import QTest
from PySide6.QtWidgets import QToolButton
from tests.test_m20_4_e import window
from tests.test_post_m19_3_construction import launch


def test_resize(window,tmp_path):
    w=window
    w.construction.activate('Build')
    room=launch(w,'Parametric room')
    room.frame_preview()
    QTest.qWait(120)
    token=room.token
    assert token
    bar=w.desktop.adaptive[w.workspace.stack.currentWidget()]
    for width,height in [(1920,1080),(1024,768),(1280,720),(1366,768),(2560,1440),(3840,2160)]:
        w.resize(round(width/w.devicePixelRatioF()),round(height/w.devicePixelRatioF()))
        QTest.qWait(150)
        print(width,height,w.width(),w.height(),w.devicePixelRatioF(),bar.mode,w.workspace.width(),bar.panel.width(),room.accept_button.isVisible(),flush=True)
        assert room.token is token
        assert room.accept_button.isVisible()
        assert room.accept_button.height()>=28
        assert room.accept_button.visibleRegion().boundingRect().height()>=28
        if width in (1024,1920):
            w.grab().save(str(tmp_path/f'room-{width}.png'))
    old=w.actions['frame_selection'].shortcut()
    bar.fit(260)
    assert bar.more.isVisible() and bar.hidden
    bar.populate()
    assert any(a.menu() or a in w.actions.values() for a in bar.menu.actions())
    assert w.actions['frame_selection'].shortcut()==old
    assert w.actions['isolate_3d'] in bar.menu.actions()
    bar.fit(270)
    assert bar.mode=='overflow'
    w.showMaximized()
    QTest.qWait(100)
    w.showNormal()
    QTest.qWait(100)
    assert room.token is token
    for dock in (w.construction.left,w.construction.right):
        if not dock.isVisible():
            dock.toggleViewAction().trigger()
            QTest.qWait(30)
        assert dock.isVisible()
        dock.toggleViewAction().trigger()
        QTest.qWait(30)
        assert not dock.isVisible()
        dock.toggleViewAction().trigger()
        QTest.qWait(30)
        assert dock.isVisible() and w.construction.active is room and room.token is token
    room.reject()
    assert not w.document.undo_stack.count()


def test_design_resize(window,tmp_path):
    w=window
    w.generate_layout_action.trigger()
    d=w.construction.active
    d.fields['seed'].setValue(25)
    d.preview()
    QTest.qWait(100)
    plan=d.preview_data
    assert plan
    d.fields['seed'].setFocus()
    w.resize(1024,768)
    QTest.qWait(200)
    w.grab().save(str(tmp_path/'design.png'))
    assert d.fields["seed"].hasFocus()
    assert d.preview_data is plan and d.spec().seed==25
    assert d.accept_button.isVisible()
    d.accept_button.click()
    assert w.document.undo_stack.count()==1
    w.document.undo_stack.undo()
    assert not w.document.project.semantic_world.objects
    w.document.undo_stack.redo()
    assert w.document.project.semantic_world.objects


def test_precision_and_camera(window):
    w=window
    w.workspace_actions['BRUSH'].trigger()
    QTest.qWait(100)
    tools=w.desktop.adaptive[w.workspace.stack.currentWidget()]
    tools.fit(240)
    tools.populate()
    assert tools.mode=='overflow' and tools.menu.actions()
    w.construction.activate('Build')
    panel=launch(w,'Parametric room')
    panel.frame_preview()
    for view in ('Perspective','Top','Front','Left'):
        w.workspace.spatial_view.setCurrentText(view)
        QTest.qWait(40)
        handles=list(panel.handles.geometry())
        assert handles and all(51<=((end.x()-start.x())**2+(end.y()-start.y())**2)**.5<=89
                               for i,start,end,vec in handles if i<3)
    panel.reject()
