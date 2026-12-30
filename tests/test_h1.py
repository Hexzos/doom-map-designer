from tests.test_m20_4_h import linear,build,edit,window,revision,QTest,Qt
from dmd.project.svg_integration import SvgProjectImportService,DMDProject
from dmd.gui.semantic_review import classify,suggest
from dmd.project.boundary_connections import BoundaryConnectionService
from copy import deepcopy
import pytest

SVG='''<svg xmlns="http://www.w3.org/2000/svg" width="1408" height="384" viewBox="0 0 1408 384"><rect id="Room_A" width="384" height="384"/><rect id="Corridor_A" x="384" y="128" width="640" height="128"/><rect id="Room_B" x="1024" width="384" height="384"/></svg>'''

def imported(path):
    p=DMDProject.new('Test')
    SvgProjectImportService().import_svg(p,path)
    return p

def central():
    p=linear()
    r,c,b=p.semantic_world.objects
    for obj in (c,b):
        clone=deepcopy(obj)
        clone.id=clone.name='Second'+obj.id
        clone.footprint=tuple((x+1024,y) for x,y in obj.footprint)
        p.semantic_world.objects.append(clone)
    BoundaryConnectionService().refresh_project(p)
    return p

@pytest.mark.parametrize('built',[True,False])
@pytest.mark.parametrize('amount',[128,-128,560])
def test_central(amount,built):
    p=central()
    if built:build(p)
    before=deepcopy(p)
    if amount==560:
        with pytest.raises(ValueError):edit(p,'Move room',amount)
    else:
        q=edit(p,'Move room',amount)
        assert q.semantic_world.get('SecondCORRIDOR').footprint[0][0]==1024+amount
        if not built:build(q)
        assert len(q.physical_world.openings)==4
    assert p==before

def test_import(tmp_path):
    path=tmp_path/'input.svg'
    path.write_text(SVG)
    p=imported(path)
    roles={o.id:suggest(o)[0] for o in p.semantic_world.objects}
    q=classify(p,roles,True)
    build(q)
    assert len(q.physical_world.openings)==2
    from dmd.project.local_connection import stage,Edit
    c,r,b=q.semantic_world.objects
    result=stage(q,Edit(c.id,'Move room',64,16,room=b.id))[0]
    assert result.semantic_world.get(b.id).footprint[0][0]==1088

def test_types(window,tmp_path):
    w=window
    path=tmp_path/'room.svg'
    path.write_text(SVG)
    p=imported(path)
    w.document.replace_project(p)
    baseline=revision(p)
    w.selection.set_selection([o.id for o in p.semantic_world.objects])
    w.type_review_action.trigger()
    d=w.construction.active
    d.hollow.setChecked(True)
    d.seal.setChecked(True)
    QTest.qWait(150)
    w.grab().save(str(tmp_path/'types.png'))
    assert d.accept_button.isVisible()
    d.accept_button.click()
    assert len(p.semantic_world.relationships)==2,d.status.text()
    w.document.undo_stack.undo()
    assert revision(p)==baseline
    w.document.undo_stack.redo()
    assert len(p.semantic_world.relationships)==2

def test_spatial(window,tmp_path):
    w=window
    p=build(central())
    w.document.replace_project(p)
    w.construction.activate('Build')
    v=w.workspace.views['3D']
    v.set_view('Top')
    v.frame_project()
    key=next(o.id for o in p.physical_world.objects if o.semantic_object_id=='East')
    w.selection.select(key)
    before=revision(p)
    w.edit_connection_action.trigger()
    d=w.construction.active
    assert d.token,d.status.text()
    assert d.view is v
    QTest.qWait(240)
    d.frame_target()
    point,axis,field,_=next(d.controls())
    start=v._project(point).toPoint()
    end=v._project((point[0]+64,point[1],point[2])).toPoint()
    assert v.rect().contains(start)
    QTest.mousePress(v,Qt.MouseButton.LeftButton,pos=start)
    QTest.mouseMove(v,end)
    QTest.mouseRelease(v,Qt.MouseButton.LeftButton,pos=end)
    assert d.token and field.value()==128,(field.value(),d.status.text())
    assert revision(p)==before
    geometry=deepcopy((p.physical_world,p.semantic_world))
    for name in ('Top','Perspective'):
        v.set_view(name)
        if name!='Top':v.frame_project()
        QTest.qWait(230)
        w.grab().save(str(tmp_path/(name+'.png')))
    assert geometry==(p.physical_world,p.semantic_world)
    before=revision(p)
    d.accept_button.click()
    assert revision(p)!=before
    w.document.undo_stack.undo()
    assert revision(p)==before

@pytest.mark.parametrize('name,role',[('HABITACIÓN_2','ROOM'),('PASILLO','CORRIDOR'),('Room_Corridor',None),('Unknown',None)])
def test_name(name,role):
    o=linear().semantic_world.objects[1]
    o.properties['semantic_resolved']=False
    o.name=name
    assert suggest(o)[0]==role

def test_manual_choice(tmp_path):
    path=tmp_path/'input.svg'
    path.write_text(SVG)
    p=imported(path)
    before=deepcopy(p)
    q=classify(p,{o.id:'ROOM' for o in p.semantic_world.objects})
    assert [o.footprint for o in q.semantic_world.objects]==[o.footprint for o in p.semantic_world.objects]
    assert all(o.kind=='ROOM' for o in q.semantic_world.objects)
    assert p==before
    p.semantic_world.objects[-1].properties['geometry_closed']=False
    with pytest.raises(ValueError):classify(p,{o.id:'ROOM' for o in p.semantic_world.objects})

def test_lock():
    p=build(linear())
    with pytest.raises(ValueError):classify(p,{'East':'CORRIDOR'})

@pytest.mark.parametrize('op,view,label',[('Width','Top','Width'),('Height','Front','Height'),('Opening','Front','Height'),('Opening','Top','Slide'),('Opening','Top','Width')])
def test_drag(window,op,view,label):
    w=window
    p=build(linear())
    w.document.replace_project(p)
    w.construction.activate('Build')
    v=w.workspace.views['3D']
    v.set_view(view)
    w.selection.select(next(o.id for o in p.physical_world.objects if o.semantic_object_id=='CORRIDOR'))
    w.edit_connection_action.trigger()
    d=w.construction.active
    d.op.setCurrentText(op)
    d.configure()
    if op=='Opening':
        d.amount.setValue(64)
        d.height_field.setValue(96)
        d.preview()
    QTest.qWait(200)
    d.frame_target()
    assert d.token,d.status.text()
    pt,axis,field,_=next(i for i in d.controls() if i[-1]==label)
    value=field.value()
    change=32 if op=="Width" else 16
    target=tuple(x+change*t/sum(s*s for s in axis) for x,t in zip(pt,axis))
    start,end=[v._project(i).toPoint() for i in (pt,target)]
    QTest.mousePress(v,Qt.MouseButton.LeftButton,pos=start)
    QTest.mouseMove(v,end)
    QTest.mouseRelease(v,Qt.MouseButton.LeftButton,pos=end)
    assert field.value()==value+change and d.token,d.status.text()
    d.reject()
    assert not w.document.undo_stack.count()

def test_material(tmp_path):
    path=tmp_path/'input.svg'
    path.write_text(SVG)
    p=imported(path)
    p.semantic_world.objects[0].properties['material']='custom/test'
    q=classify(p,{o.id:suggest(o)[0] for o in p.semantic_world.objects},True,True)
    assert [o.properties['material'] for o in q.semantic_world.objects]==['custom/test']+['textures/common/caulk']*2

def test_obstacle():
    from dmd.project.physical_editing import create_manual_block
    p=build(central())
    p.physical_world.objects.append(create_manual_block('Block',(1056,160,0,1104,208,64)))
    with pytest.raises(ValueError,match='Block'):
        edit(p,'Move room',128)
