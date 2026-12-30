from pathlib import Path
import runpy
import pytest
from dmd.project.xyz import extract, validate_edit, revision
from dmd.project.physical_commit import PhysicalCommitService
from dmd.project.physical_editing import create_manual_block
from dmd.core.connector_placement import ConnectorReservation,PlannedConnectorType
from dmd.core.deck_import import LayoutBounds2D
from dmd.project.brush_replica import generate_replica

s=runpy.run_path(str(Path(__file__).with_name('test_m19_2_xyz.py')))


@pytest.mark.parametrize('reason',['opening','reservation','lock','stale','selection'])
def test_blocked(reason):
    p=s['blocks']()
    reservations=[]
    if reason=='opening':
        p.physical_world.openings.append(dict(id='hole',bounds=[8,32,0,64,48,64]))
    if reason=='reservation':
        reservations.append(ConnectorReservation('r',PlannedConnectorType.LIFT_SHAFT,
            LayoutBounds2D(8,32,64,48),0,128,'a','b','COMMITTED'))
    if reason=='lock':p.physical_world.objects[0].properties['physical_locked']=True
    x=extract(p,['a'])
    if reason=='stale':p.physical_world.objects[-1].name='changed'
    before=revision(p)
    with pytest.raises(ValueError):
        PhysicalCommitService().prepare_xyz(p,['b' if reason=='selection' else 'a'],x,
            dict(pivot=(0,0,0),delta=(0,32,0)),8,reservations)
    assert revision(p)==before


def test_real_room():
    p=runpy.run_path(str(Path(__file__).with_name('m18_1_support.py')))['scenario']('F03').project
    p.physical_world.objects.append(create_manual_block('loose',(48,48,32,64,64,48),'loose'))
    x=extract(p,['loose'])
    validate_edit(p,x,x.transform((0,0,0),delta=(8,0,0)),8)
    with pytest.raises(ValueError):
        validate_edit(p,x,x.transform((0,0,0),delta=(1024,0,0)),8)


def test_surface_evidence():
    path=Path('examples/snapmap/maps/UAC.map')
    if not path.exists():pytest.skip('Optional local MAP')
    p,report=generate_replica(path)
    obj=p.physical_world.objects[0]
    face=obj.properties['map_faces'][0]
    assert face['material']=='textures/common/monster_clip'
    assert face['matrix']==[[.03125,0,0],[0,.03125,0]]
    assert obj.brushes[0].surfaces[0].material==report['material']
    assert report['unsupported']>0
    assert all(len(o.properties['map_faces'])==len(o.brushes[0].planes) for o in p.physical_world.objects)
