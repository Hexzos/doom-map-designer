from math import atan2, hypot, pi, sin
from pathlib import Path
import runpy
import re
import pytest
from dmd.core.geometry import Brush,Plane
from dmd.exporters.doom3_map_exporter import Doom3MapExporter
from dmd.core.parametric_primitives import regular_prism
from dmd.core.generative.contracts import GeneratedCandidate
from dmd.core.generative.spatial import SpatialQueries, ConstraintState
from dmd.project.generative_spatial import ProjectSpatialGeometry
from dmd.project.physical_editing import PlaneSolidService, PhysicalSafetyStatus

support=runpy.run_path(str(Path(__file__).with_name('m18_1_support.py')))


@pytest.mark.parametrize('sides',(6,8,12,16))
@pytest.mark.parametrize('axis',('X','Y','Z'))
@pytest.mark.parametrize('angle',(0.,17.))
def test_regular_prism_real_planes_vertices_volume_and_grid_conflict(sides,axis,angle):
    center=(128.,128.,64.);radius=32.;length=32.
    b=regular_prism(center,radius,length,sides,axis,angle)
    assert b==regular_prism(center,radius,length,sides,axis,angle)
    report=PlaneSolidService().analyze(b)
    assert report.status is PhysicalSafetyStatus.SAFE
    assert len(b.planes)==sides+2 and len(report.metrics.vertices)==2*sides
    assert len(b.surfaces)==sides+2 and all(s.texture_matrix()==b.surfaces[0].texture_matrix() for s in b.surfaces)
    assert len({(p.a,p.b,p.c,p.d) for p in b.planes})==sides+2
    normal_axis='XYZ'.index(axis);cross=[i for i in range(3) if i!=normal_axis]
    vertices=report.metrics.vertices
    section=[(v[cross[0]]-center[cross[0]],v[cross[1]]-center[cross[1]]) for v in vertices if abs(v[normal_axis]-(center[normal_axis]-length/2))<1e-6]
    section.sort(key=lambda p:atan2(p[1],p[0]))
    assert len(section)==sides
    assert all(hypot(*p)==pytest.approx(radius,abs=1e-6) for p in section)
    area=abs(sum(a[0]*b[1]-a[1]*b[0] for a,b in zip(section,section[1:]+section[:1])))/2
    assert area*length==pytest.approx(sides*radius**2*sin(2*pi/sides)/2*length)
    for p in b.planes:
        assert p.a**2+p.b**2+p.c**2==pytest.approx(1)
        assert all(p.a*v[0]+p.b*v[1]+p.c*v[2]+p.d<=1e-6 for v in vertices)
    context=support['context'](support['scenario']('F01').project)
    q=SpatialQueries(context,ProjectSpatialGeometry())
    candidate=GeneratedCandidate.from_brush('research',context.sources,b)
    assert q.within_scope(candidate).state is ConstraintState.SATISFIED
    assert q.on_grid(candidate).state is ConstraintState.VIOLATED
    assert q.evaluate(candidate).state is ConstraintState.VIOLATED
    # Exercise the real MAP number formatter, then re-analyze its actual planes.
    text=Doom3MapExporter()._write_brush(b,0)
    planes=[Plane(*(float(v) for v in match.split())) for match in re.findall(r'^\s+\( ([^()]+) \) \(',text,re.M)]
    exported=Brush(planes,b.material,list(b.surfaces))
    decoded=PlaneSolidService().analyze(exported)
    assert decoded.status is PhysicalSafetyStatus.SAFE and len(planes)==sides+2
    assert decoded.metrics.bounds==pytest.approx(report.metrics.bounds,abs=1e-5)


@pytest.mark.parametrize('kwargs',[{'sides':3},{'sides':64},{'sides':True},{'radius':0},{'length':-1},{'axis':'W'},{'angle':float('nan')}])
def test_invalid_prism_parameters(kwargs):
    values=dict(center=(0,0,0),radius=16,length=32);values.update(kwargs)
    with pytest.raises(ValueError):regular_prism(**values)


@pytest.mark.parametrize('center,radius,length',[( (65536,65536,65536),1,1),((-65536,-65536,-65536),4096,4096)])
def test_prism_numeric_limits(center,radius,length):
    assert PlaneSolidService().analyze(regular_prism(center,radius,length,16)).status is PhysicalSafetyStatus.SAFE
