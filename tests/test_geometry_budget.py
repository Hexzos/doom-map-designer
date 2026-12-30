from copy import deepcopy
from dataclasses import replace
import pytest
from dmd.core import geometry_budget as g
from dmd.core.geometry import create_box_brush
from dmd.project.physical_editing import PlaneSolidService,create_manual_block
from tests.test_room_pair import pair,RoomPairCommand


@pytest.mark.parametrize("cores,free,workers,entries",[
    (1,128,1,512),(2,2048,2,4096),(8,1024,2,2048),
    (8,8192,7,16384),(64,65536,16,32768)])
def test_budget(cores,free,workers,entries):
    assert g.budget(cores,free)==(workers,entries)


def test_snapshot_and_cache():
    a=create_box_brush(0,0,0,16,16,16)
    b=deepcopy(a)
    service=PlaneSolidService()
    r=service.analyze(a)
    assert service.analyze(b) is r
    b.surfaces[0]=replace(b.surfaces[0],material="changed")
    assert b.surfaces!=a.surfaces and service.analyze(b) is r
    b.planes[0]=replace(b.planes[0],d=b.planes[0].d+2)
    assert b.planes!=a.planes and service.analyze(b)!=r
    assert service.analyze(b)==g.analyze_planes(tuple(b.planes))


def test_scoped_history():
    p,ids=pair((480,0,0))
    other=create_manual_block("other",(1024,16,0,1056,48,16))
    p.physical_world.objects.append(other)
    cmd=RoomPairCommand(p,ids,"Connect",16,None)
    assert len(cmd.before)==2 and len(cmd.after)==3
    for action in (cmd.redo,cmd.undo,cmd.redo):
        action()
        assert p.physical_world.objects[2] is other


def test_worker_failure(monkeypatch):
    monkeypatch.setattr(g,"resources",lambda:(16,16000))
    def fail(**kwargs):raise OSError("Unavailable")
    monkeypatch.setattr(g,"ProcessPoolExecutor",fail)
    monkeypatch.setattr(g,"_limit",g._limit)
    monkeypatch.setattr(g,"_cache",g.OrderedDict())
    b=create_box_brush(0,0,0,16,16,16)
    g.prepare_geometry(create_box_brush(i,0,0,i+16,16,16) for i in range(4800))
    assert g.last_batch["fallback"]
    assert PlaneSolidService().analyze(b)==g.analyze_planes(tuple(b.planes))


def test_low_memory(monkeypatch):
    monkeypatch.setattr(g,"resources",lambda:(2,250))
    monkeypatch.setattr(g,"_limit",g._limit)
    monkeypatch.setattr(g,"_cache",g.OrderedDict())
    g.prepare_geometry([])
    for i in range(600):
        PlaneSolidService().analyze(create_box_brush(i,0,0,i+16,16,16))
    assert len(g._cache)==512 and not g.last_batch["workers"]
