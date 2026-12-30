"""Isolated functional smoke on a disposable document."""
import json
from PySide6.QtCore import Qt
from PySide6.QtTest import QTest
from dmd.gui.construction import catalog
from dmd.gui.runtime import is_frozen
from dmd.project.model import DMDProject
from dmd.project.modular_layout import Layout, stage_layout


def exercise(w, report):
    out = report.with_suffix(".shots")
    out.mkdir()
    checks = []
    def check(label, ok):
        if not ok:
            raise RuntimeError(label)
        checks.append(label)

    def shot(name):
        QTest.qWait(220)
        check(name, w.grab().save(str(out/(name+".png"))))

    def launch(title):
        w.construction.launch(next(e for e in catalog() if e.title == title))
        return w.construction.active

    w.document.autosave_timer.stop()
    p = stage_layout(DMDProject.new("Orbital"), Layout("default","ROOM",0,0,0,320,96,192,16,128),16)[0]
    w.document.replace_project(p)
    w.resize(1280,800)
    w.show()
    w.construction.physical.trigger()
    w.grid.set_value(16)
    w.workspace.spatial_view.setCurrentText("Orbital")
    v = w.construction.view
    QTest.qWait(350)
    v.frame_project()
    shot("orbital")
    check("roof and near walls",len(v._ghosts)==3)
    old = set(v._ghosts)
    QTest.keyClick(v, Qt.Key.Key_Right, Qt.KeyboardModifier.AltModifier)
    QTest.qWait(150)
    check("rotation", len(old-set(v._ghosts))==1)
    w.selection.set_selection((p.physical_world.objects[0].id,))
    d = launch("Pillar")
    QTest.qWait(180)
    QTest.mouseClick(v,Qt.MouseButton.LeftButton,pos=v._project((160,160,0)).toPoint())
    check("pillar "+d.status.text(), d.accept_button.isEnabled() and v._generation_preview)
    shot("pillar")
    w.construction.cancel()
    check("cancel", not v._generation_preview and not w.document.undo_stack.count())
    d = launch("Rooms + straight corridor")
    v.camera.target=(520,160,80)
    v.camera.distance=1250
    v.update()
    QTest.qWait(200)
    QTest.mouseClick(v,Qt.MouseButton.LeftButton,pos=v._project((640,64,0)).toPoint())
    check("layout "+d.status.text(),d.accept_button.isEnabled() and v._generation_preview)
    shot("layout")
    w.construction.repeat.setChecked(True)
    d.accept_button.click()
    check("repeat",w.construction.active is d and len(p.semantic_world.objects)==4)
    w.construction.cancel()
    w.document.undo_stack.undo()
    check("undo",len(p.semantic_world.objects)==1)
    w.document.undo_stack.redo()
    check("redo",len(p.semantic_world.objects)==4)
    v.frame_project()
    shot("connected")
    w.document.undo_stack.setClean()
    with report.open("x",encoding="utf8") as f:
        json.dump(dict(frozen=is_frozen(),scale=w.devicePixelRatioF(),checks=checks),f,indent=2)
    w.close()
    return 0
