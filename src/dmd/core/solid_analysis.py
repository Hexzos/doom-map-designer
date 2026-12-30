"""Pure solid analysis shared by the editor and isolated geometry workers."""
from dataclasses import dataclass
from enum import Enum
from itertools import combinations
from math import isfinite,sqrt

class PhysicalSafetyStatus(str,Enum):SAFE="SAFE";BLOCKED="BLOCKED"


@dataclass(frozen=True)
class PhysicalBrushMetrics:
    vertices:tuple[tuple[float,float,float],...]
    edges:tuple[tuple[int,int],...]
    bounds:tuple[float,float,float,float,float,float]
    plane_count:int
    approximate_volume:float


@dataclass(frozen=True)
class PhysicalSafetyReport:
    status:PhysicalSafetyStatus
    code:str
    message:str
    metrics:PhysicalBrushMetrics|None


def _eval(p,v):return p.a*v[0]+p.b*v[1]+p.c*v[2]+p.d
def _distance(a,b):return sqrt(sum((a[i]-b[i])**2 for i in range(3)))
def _intersection(p,q,r):
    det=p.a*(q.b*r.c-q.c*r.b)-p.b*(q.a*r.c-q.c*r.a)+p.c*(q.a*r.b-q.b*r.a)
    if abs(det)<1e-9:return None
    x=(-p.d*(q.b*r.c-q.c*r.b)+p.b*(q.d*r.c-q.c*r.d)-p.c*(q.d*r.b-q.b*r.d))/det
    y=(-p.a*(q.d*r.c-q.c*r.d)+p.d*(q.a*r.c-q.c*r.a)-p.c*(q.a*r.d-q.d*r.a))/det
    z=(-p.a*(q.b*r.d-q.d*r.b)+p.b*(q.a*r.d-q.d*r.a)-p.d*(q.a*r.b-q.b*r.a))/det
    return (x,y,z)


def analyze_planes(planes,epsilon=1e-6):
    if len(planes)<4 or any(not all(isfinite(v) for v in (p.a,p.b,p.c,p.d)) for p in planes):return PhysicalSafetyReport(PhysicalSafetyStatus.BLOCKED,"INVALID_PLANES","Brush planes must be finite and contain a closed solid.",None)
    vertices=[];incidence=[]
    for triple in combinations(range(len(planes)),3):
        point=_intersection(*(planes[i] for i in triple))
        if point is None or any(_eval(p,point)>epsilon for p in planes):continue
        if not any(_distance(point,value)<epsilon for value in vertices):vertices.append(point)
    vertices.sort(key=lambda value:tuple(round(v,8) for v in value))
    if len(vertices)<4:return PhysicalSafetyReport(PhysicalSafetyStatus.BLOCKED,"ZERO_VOLUME","Plane intersection has no non-zero convex volume.",None)
    for point in vertices:incidence.append({i for i,p in enumerate(planes) if abs(_eval(p,point))<=1e-5})
    if any(sum(i in item for item in incidence)<3 for i in range(len(planes))):return PhysicalSafetyReport(PhysicalSafetyStatus.BLOCKED,"DEGENERATE_PLANE","Every plane must bound a valid face.",None)
    edges=[]
    for a,b in combinations(range(len(vertices)),2):
        if len(incidence[a]&incidence[b])>=2:edges.append((a,b))
    xs=[p[0] for p in vertices];ys=[p[1] for p in vertices];zs=[p[2] for p in vertices];bounds=(min(xs),min(ys),min(zs),max(xs),max(ys),max(zs));volume=(bounds[3]-bounds[0])*(bounds[4]-bounds[1])*(bounds[5]-bounds[2])
    if volume<=epsilon:return PhysicalSafetyReport(PhysicalSafetyStatus.BLOCKED,"ZERO_VOLUME","Brush bounds collapse to zero volume.",None)
    return PhysicalSafetyReport(PhysicalSafetyStatus.SAFE,"SAFE","Convex plane solid is valid.",PhysicalBrushMetrics(tuple(vertices),tuple(edges),bounds,len(planes),volume))

