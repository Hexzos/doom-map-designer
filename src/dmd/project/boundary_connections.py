"""M14.7 style-independent semantic boundary connection analysis."""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
from itertools import combinations
from math import hypot, isfinite
from pathlib import Path
import xml.etree.ElementTree as ET

from dmd.project.authoring import display_kind

NUMERIC_GEOMETRY_EPSILON = 1e-6
AUTHORING_MICRO_GAP_MM = 5.0


class BoundaryConnectionState(str, Enum):
    EXACT = "EXACT"
    NEAR = "NEAR"
    POINT_TOUCH = "POINT_TOUCH"
    OVERLAP = "OVERLAP"
    DISCONNECTED = "DISCONNECTED"
    AMBIGUOUS = "AMBIGUOUS"


class SvgUnitMode(str, Enum):
    DMD_UNITS = "DMD_UNITS"
    MILLIMETERS = "MILLIMETERS"
    CENTIMETERS = "CENTIMETERS"
    INCHES = "INCHES"
    CUSTOM = "CUSTOM"
    UNKNOWN = "UNKNOWN"


@dataclass(frozen=True)
class SvgUnitMapping:
    mode: SvgUnitMode
    millimeters_per_dmd_unit: float | None = None
    source: str = "UNKNOWN"

    @property
    def known(self):
        return self.millimeters_per_dmd_unit is not None

    def __post_init__(self):
        if self.millimeters_per_dmd_unit is not None and (not isfinite(self.millimeters_per_dmd_unit) or self.millimeters_per_dmd_unit <= 0):
            raise ValueError("millimeters_per_dmd_unit must be positive and finite")

    def as_dict(self):
        return {"mode":self.mode.value,"millimeters_per_dmd_unit":self.millimeters_per_dmd_unit,"source":self.source}

    @classmethod
    def from_dict(cls,value):
        if not value:return cls(SvgUnitMode.UNKNOWN)
        return cls(SvgUnitMode(value.get("mode","UNKNOWN")),value.get("millimeters_per_dmd_unit"),value.get("source","UNKNOWN"))


_MM={"mm":1.0,"cm":10.0,"in":25.4,"pt":25.4/72.0,"pc":25.4/6.0}


def infer_svg_unit_mapping(path: str | Path) -> SvgUnitMapping:
    """Derive physical scale only when root physical size and viewBox prove it."""
    root=ET.parse(path).getroot();view_box=root.attrib.get("viewBox")
    if not view_box:return SvgUnitMapping(SvgUnitMode.UNKNOWN,source="PHYSICAL_SCALE_REQUIRED")
    try:values=[float(v) for v in view_box.replace(","," ").split()]
    except ValueError:return SvgUnitMapping(SvgUnitMode.UNKNOWN,source="PHYSICAL_SCALE_REQUIRED")
    if len(values)!=4 or values[2]<=0 or values[3]<=0:return SvgUnitMapping(SvgUnitMode.UNKNOWN,source="PHYSICAL_SCALE_REQUIRED")
    scales=[];modes=[]
    for attr,extent in (("width",values[2]),("height",values[3])):
        raw=root.attrib.get(attr,"").strip().lower()
        for unit,factor in _MM.items():
            if raw.endswith(unit):
                try:scales.append(float(raw[:-len(unit)])*factor/extent);modes.append(unit)
                except ValueError:pass
                break
    if not scales or max(scales)-min(scales)>NUMERIC_GEOMETRY_EPSILON*max(scales):return SvgUnitMapping(SvgUnitMode.UNKNOWN,source="PHYSICAL_SCALE_REQUIRED")
    mode={"mm":SvgUnitMode.MILLIMETERS,"cm":SvgUnitMode.CENTIMETERS,"in":SvgUnitMode.INCHES}.get(modes[0],SvgUnitMode.CUSTOM)
    return SvgUnitMapping(mode,sum(scales)/len(scales),"SVG_ROOT_PHYSICAL_SIZE")


@dataclass(frozen=True)
class BoundaryConnection:
    id: str; source_id: str; target_id: str; state: BoundaryConnectionState
    gap_dmd: float; gap_mm: float | None
    source_edge: int | None = None; target_edge: int | None = None
    shared_segment: tuple[tuple[float,float],tuple[float,float]] | None = None
    shared_width: float = 0.0
    snap_delta_source: tuple[float,float] | None = None
    diagnostic: str | None = None
    marker_segment: tuple[tuple[float,float],tuple[float,float]] | None = None

    @property
    def opening_eligible(self):return self.state is BoundaryConnectionState.EXACT and self.shared_width>NUMERIC_GEOMETRY_EPSILON


def _edges(points):return tuple((points[i],points[(i+1)%len(points)]) for i in range(len(points)))
def _cross(a,b):return a[0]*b[1]-a[1]*b[0]
def _sub(a,b):return a[0]-b[0],a[1]-b[1]
def _dot(a,b):return a[0]*b[0]+a[1]*b[1]
def _point_segment(point,a,b):
    ab=_sub(b,a);den=_dot(ab,ab)
    if den<=NUMERIC_GEOMETRY_EPSILON:return hypot(point[0]-a[0],point[1]-a[1]),a
    t=max(0.0,min(1.0,_dot(_sub(point,a),ab)/den));q=(a[0]+t*ab[0],a[1]+t*ab[1]);return hypot(point[0]-q[0],point[1]-q[1]),q
def _parallel(a,b,c,d):
    u=_sub(b,a);v=_sub(d,c);return abs(_cross(u,v))<=NUMERIC_GEOMETRY_EPSILON*max(1.0,hypot(*u)*hypot(*v))
def _shared(a,b,c,d):
    u=_sub(b,a);length=hypot(*u)
    if length<=NUMERIC_GEOMETRY_EPSILON or not _parallel(a,b,c,d):return None
    if abs(_cross(u,_sub(c,a)))/length>NUMERIC_GEOMETRY_EPSILON:return None
    direction=(u[0]/length,u[1]/length);t0=_dot(_sub(c,a),direction);t1=_dot(_sub(d,a),direction);lo=max(0.0,min(t0,t1));hi=min(length,max(t0,t1))
    if hi-lo<=NUMERIC_GEOMETRY_EPSILON:return None
    return ((a[0]+direction[0]*lo,a[1]+direction[1]*lo),(a[0]+direction[0]*hi,a[1]+direction[1]*hi),hi-lo)
def _parallel_gap(a,b,c,d):
    if not _parallel(a,b,c,d):return None
    u=_sub(b,a);length=hypot(*u)
    if length<=NUMERIC_GEOMETRY_EPSILON:return None
    direction=(u[0]/length,u[1]/length);c0=_dot(_sub(c,a),direction);c1=_dot(_sub(d,a),direction);lo=max(0.0,min(c0,c1));hi=min(length,max(c0,c1))
    if hi-lo<=NUMERIC_GEOMETRY_EPSILON:return None
    mid=(lo+hi)/2;source=(a[0]+direction[0]*mid,a[1]+direction[1]*mid);_,target=_point_segment(source,c,d)
    return hypot(source[0]-target[0],source[1]-target[1]),(target[0]-source[0],target[1]-source[1]),lo,hi,direction
def _point_touch(a,b,c,d):
    return any(_point_segment(p,x,y)[0]<=NUMERIC_GEOMETRY_EPSILON for p,x,y in ((a,c,d),(b,c,d),(c,a,b),(d,a,b)))


class BoundaryConnectionService:
    def __init__(self,*,numeric_epsilon=NUMERIC_GEOMETRY_EPSILON,micro_gap_mm=AUTHORING_MICRO_GAP_MM):
        self.numeric_epsilon=float(numeric_epsilon);self.micro_gap_mm=float(micro_gap_mm)

    def analyze_pair(self,source,target,unit_mapping:SvgUnitMapping|None=None):
        exact=[];points=[];near=[]
        for si,(a,b) in enumerate(_edges(source.footprint)):
            for ti,(c,d) in enumerate(_edges(target.footprint)):
                shared=_shared(a,b,c,d)
                if shared:exact.append((shared[2],si,ti,shared));continue
                if _point_touch(a,b,c,d):points.append((si,ti));continue
                gap=_parallel_gap(a,b,c,d)
                if gap:near.append((gap[0],si,ti,gap))
        identifier=f"connection:{source.id}->{target.id}"
        if exact:
            width,si,ti,segment=max(exact);return BoundaryConnection(identifier,source.id,target.id,BoundaryConnectionState.EXACT,0.0,0.0,si,ti,(segment[0],segment[1]),width,(0.0,0.0),"EXACT_SHARED_SEGMENT",(segment[0],segment[1]))
        if points:
            si,ti=points[0];return BoundaryConnection(identifier,source.id,target.id,BoundaryConnectionState.POINT_TOUCH,0.0,0.0,si,ti,diagnostic="POINT_TOUCH_NOT_TRAVERSABLE")
        if near:
            gap,si,ti,data=min(near);mapping=unit_mapping or SvgUnitMapping(SvgUnitMode.UNKNOWN);gap_mm=gap*mapping.millimeters_per_dmd_unit if mapping.known else None
            if gap<=self.numeric_epsilon:return BoundaryConnection(identifier,source.id,target.id,BoundaryConnectionState.EXACT,0.0,0.0,si,ti,snap_delta_source=data[1],diagnostic="NUMERIC_EQUIVALENCE")
            state=BoundaryConnectionState.NEAR if gap_mm is not None and gap_mm<=self.micro_gap_mm+self.numeric_epsilon else BoundaryConnectionState.DISCONNECTED
            diagnostic="NEAR_CONNECTION_NOT_CONNECTED" if state is BoundaryConnectionState.NEAR else "PHYSICAL_SCALE_REQUIRED" if gap_mm is None else "INTENTIONAL_DESIGN_GAP"
            a,b=_edges(source.footprint)[si];lo,hi,direction=data[2],data[3],data[4];mid=(lo+hi)/2;source_point=(a[0]+direction[0]*mid,a[1]+direction[1]*mid);target_point=(source_point[0]+data[1][0],source_point[1]+data[1][1])
            return BoundaryConnection(identifier,source.id,target.id,state,gap,gap_mm,si,ti,snap_delta_source=data[1],diagnostic=diagnostic,marker_segment=(source_point,target_point))
        return BoundaryConnection(identifier,source.id,target.id,BoundaryConnectionState.DISCONNECTED,float("inf"),None,diagnostic="DISCONNECTED")

    def analyze_project(self,project):
        objects=[o for o in project.semantic_world.objects if display_kind(o.kind) in {"ROOM","CORRIDOR","SOLID"} and len(o.footprint)>=3];result=[]
        for first,second in combinations(sorted(objects,key=lambda o:o.id),2):
            if "CORRIDOR" not in {display_kind(first.kind),display_kind(second.kind)}:continue
            mapping=self._mapping(project,first,second);result.append(self.analyze_pair(first,second,mapping))
        return tuple(result)

    @staticmethod
    def _mapping(project,first,second):
        if not first.source_id or first.source_id!=second.source_id:return SvgUnitMapping(SvgUnitMode.UNKNOWN)
        source=next((s for s in project.sources if s.id==first.source_id),None)
        return SvgUnitMapping.from_dict(source.metadata.get("svg_unit_mapping") if source else None)

    def refresh_project(self,project):
        project.semantic_world.relationships[:]=[r for r in project.semantic_world.relationships if r.get("contract")!="SVG_AUTHORING_V2"]
        for item in self.analyze_project(project):
            if item.state is BoundaryConnectionState.DISCONNECTED:continue
            project.semantic_world.relationships.append({"id":item.id,"kind":"OPENING_BOUNDARY" if item.opening_eligible else "BOUNDARY_CONNECTION_DIAGNOSTIC","contract":"SVG_AUTHORING_V2","source_id":item.source_id,"target_id":item.target_id,"relationship":item.state.value,"gap_dmd":item.gap_dmd,"gap_mm":item.gap_mm,"shared_width":item.shared_width,"shared_segment":item.shared_segment,"marker_segment":item.marker_segment,"opening_eligible":item.opening_eligible,"structural_dependency":item.state in {BoundaryConnectionState.EXACT,BoundaryConnectionState.NEAR},"diagnostic":item.diagnostic})
        project.semantic_world.relationships.sort(key=lambda r:str(r.get("id","")))
        return self.analyze_project(project)
