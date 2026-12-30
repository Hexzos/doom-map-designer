from pathlib import Path
import re
from tests.test_fg import sample,build
from dmd.project.adaptive import inspect,options,prepare


def test_corner():
    p=sample()
    r,c=p.semantic_world.objects
    r.footprint=((0,0),(264,-264),(528,0),(264,264))
    c.footprint=((-256,0),(0,0),(0,192),(-256,192))
    c.height=c.thickness=0
    c.properties.pop("extrusion_configured",None)
    rows=inspect(p)
    assert not any(level=="ERROR" for level,*_ in rows)
    opt=options(r,c,16)[0]
    assert opt.solution=="Fill gap"
    staged,record=prepare(p,r.id,c.id,opt,16)
    assert c.height==0 and record["defaults"]
    assert build(staged).physical_world.openings


def test_real_errors():
    p=sample()
    c=p.semantic_world.objects[1]
    c.properties["extrusion_configured"]=True
    c.height=0
    assert any(level=="ERROR" and "Height" in text for level,text,_ in inspect(p))
    c.footprint=c.footprint*2
    assert any(level=="ERROR" and "duplicates" in text for level,text,_ in inspect(p))


def test_encoding():
    for p in (Path(__file__).parents[1]/"src").rglob("*.py"):
        assert not re.search(r"[\u00c2\u00c3\u00e2][^\x00-\x7f]|[\ufffd\u0080-\u009f]",p.read_text("utf8")),p


def separated():
    p=sample()
    r,c=p.semantic_world.objects
    r.footprint=((272,0),(400,-128),(528,0),(400,128))
    c.footprint=((0,0),(256,0),(256,112),(0,112))
    return p


def test_near_face_only():
    for reverse in (False,True):
        p=separated()
        r,c=p.semantic_world.objects
        if reverse:
            r.footprint=r.footprint[::-1]
        moves=options(r,c,16)
        assert len(moves)==1 and moves[0].gap==16
        assert set(moves[0].segment)=={(272,0),(384,112)}
        staged,_=prepare(p,r.id,c.id,moves[0],16)
        assert len(build(staged).physical_world.openings)==1


def test_separated_unassigned():
    p=separated()
    p.decks.clear()
    r,c=p.semantic_world.objects
    for obj in (r,c):
        obj.deck_id=None
        obj.height=obj.thickness=0
    staged,rec=prepare(p,r.id,c.id,options(r,c,16)[0],16)
    assert not p.decks and not r.deck_id
    assert rec['defaults'] and staged.decks
    assert len(build(staged).physical_world.openings)==1


from tests.test_m20_4_e import window
from PySide6.QtTest import QTest


def test_gap_inspector(window,tmp_path):
    w=window
    p=separated()
    p.decks.clear()
    for o in p.semantic_world.objects:
        o.deck_id=None
        o.height=o.thickness=0
    w.document.replace_project(p)
    w.selection.set_selection(['ROOM','CORRIDOR'])
    w.connection_action.trigger()
    dialog=w.construction.active
    assert dialog.token,dialog.status.text()
    assert dialog.solutions.count()==1
    QTest.qWait(120)
    w.grab().save(str(tmp_path/'gap.png'))
    assert not p.decks
    dialog.accept_button.click()
    assert p.decks
    w.document.undo_stack.undo()
    assert not p.decks


def test_closest_pair_before_total_motion():
    p=separated()
    r,c=p.semantic_world.objects
    # U-shaped room, diagonal left wall 16 away, flat right wall 48 away.
    r.footprint=((-256,-160),(464,-160),(464,256),(304,256),
                 (304,-64),(48,-64),(-192,176),(-192,256),(-256,256))
    moves=options(r,c,16)
    assert len(moves)==2
    assert moves[0].gap<moves[1].gap and moves[0].cost>moves[1].cost
