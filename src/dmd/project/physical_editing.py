"""Plane-solid physical editing foundation for the Brush Workspace."""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
from itertools import combinations
from math import cos,isfinite,radians,sin,sqrt
import copy

from dmd.core.geometry import Brush,Plane,create_box_brush
from dmd.project.model import DMDProject,PhysicalObject,new_id


class PhysicalProvenance(str,Enum):
    GENERATED_PHYSICAL="GENERATED_PHYSICAL"
    GENERATED_MODIFIED="GENERATED_MODIFIED"
    MANUAL_PHYSICAL="MANUAL_PHYSICAL"


class BrushEditMode(str,Enum):OBJECT="OBJECT";BRUSH="BRUSH";FACE="FACE";EDGE="EDGE";VERTEX="VERTEX"
class BrushViewMode(str,Enum):TOP="TOP";FRONT="FRONT";SIDE="SIDE";PERSPECTIVE="PERSPECTIVE"
class PhysicalSafetyStatus(str,Enum):SAFE="SAFE";BLOCKED="BLOCKED"


@dataclass(frozen=True)
class PhysicalBrushRef:
    id:str;physical_object_id:str;brush_index:int;name:str;provenance:PhysicalProvenance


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


class PlaneSolidService:
    EPSILON=1e-6
    def analyze(self,brush:Brush)->PhysicalSafetyReport:
        if len(brush.planes)<4 or any(not all(isfinite(v) for v in (p.a,p.b,p.c,p.d)) for p in brush.planes):return PhysicalSafetyReport(PhysicalSafetyStatus.BLOCKED,"INVALID_PLANES","Brush planes must be finite and contain a closed solid.",None)
        vertices=[];incidence=[]
        for triple in combinations(range(len(brush.planes)),3):
            point=_intersection(*(brush.planes[i] for i in triple))
            if point is None or any(_eval(p,point)>self.EPSILON for p in brush.planes):continue
            if not any(_distance(point,value)<self.EPSILON for value in vertices):vertices.append(point)
        vertices.sort(key=lambda value:tuple(round(v,8) for v in value))
        if len(vertices)<4:return PhysicalSafetyReport(PhysicalSafetyStatus.BLOCKED,"ZERO_VOLUME","Plane intersection has no non-zero convex volume.",None)
        for point in vertices:incidence.append({i for i,p in enumerate(brush.planes) if abs(_eval(p,point))<=1e-5})
        if any(sum(i in item for item in incidence)<3 for i in range(len(brush.planes))):return PhysicalSafetyReport(PhysicalSafetyStatus.BLOCKED,"DEGENERATE_PLANE","Every plane must bound a valid face.",None)
        edges=[]
        for a,b in combinations(range(len(vertices)),2):
            if len(incidence[a]&incidence[b])>=2:edges.append((a,b))
        xs=[p[0] for p in vertices];ys=[p[1] for p in vertices];zs=[p[2] for p in vertices];bounds=(min(xs),min(ys),min(zs),max(xs),max(ys),max(zs));volume=(bounds[3]-bounds[0])*(bounds[4]-bounds[1])*(bounds[5]-bounds[2])
        if volume<=self.EPSILON:return PhysicalSafetyReport(PhysicalSafetyStatus.BLOCKED,"ZERO_VOLUME","Brush bounds collapse to zero volume.",None)
        return PhysicalSafetyReport(PhysicalSafetyStatus.SAFE,"SAFE","Convex plane solid is valid.",PhysicalBrushMetrics(tuple(vertices),tuple(edges),bounds,len(brush.planes),volume))

    def translated(self,brush,dx,dy,dz):return self._validated(Brush([Plane(p.a,p.b,p.c,p.d-p.a*dx-p.b*dy-p.c*dz) for p in brush.planes],brush.material,list(brush.surfaces)))
    def rotated(self,brush,degrees_value,axis="Z",center=None):
        axis=str(axis).upper()
        if axis not in {"X","Y","Z"}:raise ValueError("PHYSICAL_ROTATION_AXIS_INVALID")
        center=center or _center(self.analyze(brush).metrics.bounds);angle=radians(degrees_value);c,s=cos(angle),sin(angle);planes=[]
        for p in brush.planes:
            if axis=="X":a,b,c_out=p.a,p.b*c-p.c*s,p.b*s+p.c*c
            elif axis=="Y":a,b,c_out=p.a*c+p.c*s,p.b,-p.a*s+p.c*c
            else:a,b,c_out=p.a*c-p.b*s,p.a*s+p.b*c,p.c
            d=p.d+p.a*center[0]+p.b*center[1]+p.c*center[2]-a*center[0]-b*center[1]-c_out*center[2];planes.append(Plane(a,b,c_out,d))
        return self._validated(Brush(planes,brush.material,list(brush.surfaces)))
    def rotated_z(self,brush,degrees_value,center=None):return self.rotated(brush,degrees_value,"Z",center)
    def scaled(self,brush,sx,sy,sz,center=None):
        if not all(isfinite(v) and v>0 for v in (sx,sy,sz)):raise ValueError("PHYSICAL_SCALE_INVALID")
        center=center or _center(self.analyze(brush).metrics.bounds);planes=[]
        for p in brush.planes:
            a,b,c=p.a/sx,p.b/sy,p.c/sz;d=p.d+p.a*center[0]+p.b*center[1]+p.c*center[2]-a*center[0]-b*center[1]-c*center[2];length=sqrt(a*a+b*b+c*c);planes.append(Plane(a/length,b/length,c/length,d/length))
        return self._validated(Brush(planes,brush.material,list(brush.surfaces)))
    def moved_face(self,brush,index,distance):
        if not 0<=index<len(brush.planes) or not isfinite(distance):raise ValueError("PHYSICAL_FACE_INVALID")
        planes=list(brush.planes);p=planes[index];length=sqrt(p.a*p.a+p.b*p.b+p.c*p.c);planes[index]=Plane(p.a,p.b,p.c,p.d-distance*length);return self._validated(Brush(planes,brush.material,list(brush.surfaces)))
    def moved_edge(self,brush,index,delta):
        report=self.analyze(brush);metrics=report.metrics
        if not metrics or not 0<=index<len(metrics.edges):raise ValueError("PHYSICAL_EDGE_INVALID")
        first,second=metrics.edges[index];incident=_incident_planes(brush,metrics.vertices[first])&_incident_planes(brush,metrics.vertices[second])
        if len(incident)!=2:raise ValueError("PHYSICAL_EDGE_EDIT_RESTRICTED")
        return self._move_planes(brush,incident,delta)
    def moved_vertex(self,brush,index,delta):
        report=self.analyze(brush);metrics=report.metrics
        if not metrics or not 0<=index<len(metrics.vertices):raise ValueError("PHYSICAL_VERTEX_INVALID")
        incident=_incident_planes(brush,metrics.vertices[index])
        if len(incident)!=3:raise ValueError("PHYSICAL_VERTEX_EDIT_RESTRICTED")
        return self._move_planes(brush,incident,delta)
    def _move_planes(self,brush,indices,delta):
        if len(delta)!=3 or not all(isfinite(v) for v in delta):raise ValueError("PHYSICAL_DELTA_INVALID")
        planes=list(brush.planes)
        for index in indices:
            p=planes[index];planes[index]=Plane(p.a,p.b,p.c,p.d-p.a*delta[0]-p.b*delta[1]-p.c*delta[2])
        return self._validated(Brush(planes,brush.material,list(brush.surfaces)))
    def _validated(self,brush):
        report=self.analyze(brush)
        if report.status is PhysicalSafetyStatus.BLOCKED:raise ValueError(report.code)
        return brush


class PhysicalEditingService:
    def refs(self,project:DMDProject):
        result=[]
        for obj in project.physical_world.objects:
            ids=self.brush_ids(obj)
            provenance=physical_provenance(obj)
            result.extend(PhysicalBrushRef(ids[i],obj.id,i,f"{obj.name} Brush {i+1}",provenance) for i in range(len(obj.brushes)))
        return tuple(result)
    def brush_ids(self,obj):
        values=list(obj.properties.get("brush_ids",()))
        while len(values)<len(obj.brushes):values.append(f"brush:{obj.id}:{len(values)}")
        return tuple(values[:len(obj.brushes)])
    def find(self,project,brush_id):
        for obj in project.physical_world.objects:
            ids=self.brush_ids(obj)
            if brush_id in ids:return obj,ids.index(brush_id)
        raise ValueError(f"Unknown physical brush: {brush_id}")
    def role(self,obj,brush_id):
        index=self.brush_ids(obj).index(brush_id);roles=list(obj.properties.get("brush_roles",()))
        return roles[index] if index<len(roles) else f"BRUSH_{index+1}"
    def assert_component_editable(self,obj,brush_id):
        if obj.properties.get("physical_locked"):raise ValueError("PHYSICAL_BRUSH_LOCKED")
        if not obj.properties.get("internal_edit_locked"):return
        unlocked=set(obj.properties.get("component_unlocked_ids",()))
        if brush_id not in unlocked:raise ValueError("PHYSICAL_COMPONENT_LOCKED")
        if self.role(obj,brush_id) in {"FLOOR","CEILING"} and brush_id not in set(obj.properties.get("advanced_unlocked_ids",())):raise ValueError("ADVANCED_UNLOCK_REQUIRED")
    def mark_modified(self,obj,operation):
        props=dict(obj.properties);origin=physical_provenance(obj)
        if origin is not PhysicalProvenance.MANUAL_PHYSICAL:
            props["original_provenance"]=props.get("original_provenance",origin.value);props["provenance"]=PhysicalProvenance.GENERATED_MODIFIED.value;props["physical_group_state"]="MANUALLY_MODIFIED";props["physical_manual_divergence"]=True;props["structural_status"]="WARNING";props["leak_risk"]="PHYSICAL_MANUAL_DIVERGENCE"
        props["physical_edit_revision"]=int(props.get("physical_edit_revision",0))+1;props["physical_last_operation"]=operation;props["brush_ids"]=list(self.brush_ids(obj));return props
    def mark_group_transformed(self,obj,operation):
        props=dict(obj.properties);props["physical_group_state"]="GENERATED_TRANSFORMED";props["physical_group_transform_revision"]=int(props.get("physical_group_transform_revision",0))+1;props["physical_last_operation"]=f"GROUP_{operation}";props["internal_edit_locked"]=True;return props


def physical_provenance(obj):
    value=obj.properties.get("provenance","DMD_GENERATED")
    if value in {"DMD_GENERATED","GENERATED_PHYSICAL"}:return PhysicalProvenance.GENERATED_PHYSICAL
    if value=="GENERATED_MODIFIED":return PhysicalProvenance.GENERATED_MODIFIED
    return PhysicalProvenance.MANUAL_PHYSICAL


def create_manual_block(name,bounds,physical_id=None,material="_emptyname"):
    if len(bounds)!=6 or not all(isfinite(v) for v in bounds):raise ValueError("MANUAL_BLOCK_BOUNDS_INVALID")
    x1,y1,z1,x2,y2,z2=bounds;brush=create_box_brush(x1,y1,z1,x2,y2,z2,material);physical_id=physical_id or new_id("physical")
    obj=PhysicalObject(physical_id,name,"MANUAL_BLOCK",(brush,),properties={"provenance":"MANUAL_PHYSICAL","physical_edit_revision":1})
    obj.properties["brush_ids"]=[f"brush:{physical_id}:0"];return obj


def _eval(p,v):return p.a*v[0]+p.b*v[1]+p.c*v[2]+p.d
def _distance(a,b):return sqrt(sum((a[i]-b[i])**2 for i in range(3)))
def _intersection(p,q,r):
    det=p.a*(q.b*r.c-q.c*r.b)-p.b*(q.a*r.c-q.c*r.a)+p.c*(q.a*r.b-q.b*r.a)
    if abs(det)<1e-9:return None
    x=(-p.d*(q.b*r.c-q.c*r.b)+p.b*(q.d*r.c-q.c*r.d)-p.c*(q.d*r.b-q.b*r.d))/det
    y=(-p.a*(q.d*r.c-q.c*r.d)+p.d*(q.a*r.c-q.c*r.a)-p.c*(q.a*r.d-q.d*r.a))/det
    z=(-p.a*(q.b*r.d-q.d*r.b)+p.b*(q.a*r.d-q.d*r.a)-p.d*(q.a*r.b-q.b*r.a))/det
    return (x,y,z)
def _incident_planes(brush,point):return {i for i,p in enumerate(brush.planes) if abs(_eval(p,point))<=1e-5}
def _center(bounds):return ((bounds[0]+bounds[3])/2,(bounds[1]+bounds[4])/2,(bounds[2]+bounds[5])/2)
