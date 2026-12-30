"""Non-destructive CLOSED-boundary authority for OPEN Solid construction."""
from __future__ import annotations
from dataclasses import dataclass
from enum import Enum
from dmd.core.decomposition import decompose_to_convex
from dmd.core.footprint import Footprint2D,Point2D
from dmd.objects.solid import Solid
from dmd.project.authoring import display_kind
from dmd.project.semantic_spatial import EPS,_area,_intersections,_subtract

class BoundaryAuthority(str,Enum):CLOSED_SEMANTIC_BOUNDARY="CLOSED_SEMANTIC_BOUNDARY";OPEN_CONSTRUCTION_PATH="OPEN_CONSTRUCTION_PATH"
class BoundaryResolution(str,Enum):AUTHORITATIVE_TERMINATION="AUTHORITATIVE_TERMINATION";OPEN_SOLID_SPLIT="OPEN_SOLID_SPLIT";EXACT_TERMINATION="EXACT_TERMINATION";REDUNDANT_OVERLAP="REDUNDANT_OVERLAP";OPEN_SOLID_PARTIAL_SUPPRESSION="OPEN_SOLID_PARTIAL_SUPPRESSION"
@dataclass(frozen=True)
class BoundaryResolutionRecord:
    open_owner_id:str;closed_owner_ids:tuple[str,...];classification:BoundaryResolution;z_interval:tuple[float,float];source_preserved:bool=True
@dataclass(frozen=True)
class ResolvedOpenConstruction:
    brushes:tuple;roles:tuple[str,...];records:tuple[BoundaryResolutionRecord,...];source_footprint:tuple[tuple[float,float],...]

def _parts(points):
    footprint=Footprint2D(points=[Point2D(*point) for point in points]);return [tuple((vertex.x,vertex.y) for vertex in part.vertices) for part in decompose_to_convex(footprint)]
def _point_on_segment(point,a,b):
    cross=(b[0]-a[0])*(point[1]-a[1])-(b[1]-a[1])*(point[0]-a[0]);dot=(point[0]-a[0])*(point[0]-b[0])+(point[1]-a[1])*(point[1]-b[1]);return abs(cross)<=EPS and dot<=EPS
def _endpoint_on_boundary(open_object,closed):
    edges=tuple(zip(closed.footprint,closed.footprint[1:]+closed.footprint[:1]));return any(_point_on_segment(endpoint,*edge) for endpoint in (open_object.footprint[0],open_object.footprint[-1]) for edge in edges)
def _collinear_overlap(open_object,closed):
    closed_edges=tuple(zip(closed.footprint,closed.footprint[1:]+closed.footprint[:1]))
    for a,b in zip(open_object.footprint,open_object.footprint[1:]):
        dx,dy=b[0]-a[0],b[1]-a[1]
        for c,d in closed_edges:
            ex,ey=d[0]-c[0],d[1]-c[1]
            if abs(dx*ey-dy*ex)>EPS or abs(dx*(c[1]-a[1])-dy*(c[0]-a[0]))>EPS:continue
            axis=0 if abs(dx)>=abs(dy) else 1;lo=max(min(a[axis],b[axis]),min(c[axis],d[axis]));hi=min(max(a[axis],b[axis]),max(c[axis],d[axis]))
            if hi-lo>EPS:return True
    return False
def _parallel_to_boundary(open_object,closed):
    for a,b in zip(open_object.footprint,open_object.footprint[1:]):
        dx,dy=b[0]-a[0],b[1]-a[1]
        for c,d in zip(closed.footprint,closed.footprint[1:]+closed.footprint[:1]):
            length=(dx*dx+dy*dy)**.5
            if length>EPS and abs(dx*(d[1]-c[1])-dy*(d[0]-c[0]))<=EPS and abs(dx*(c[1]-a[1])-dy*(c[0]-a[0]))/length<=max(float(closed.thickness),EPS):return True
    return False

class ClosedBoundaryResolver:
    """Resolves construction copies only; authored semantic geometry is immutable."""
    def resolve(self,open_object,open_runtime,closed_objects):
        source=tuple(open_object.footprint);base_parts=_parts(tuple((vertex.x,vertex.y) for vertex in open_runtime.footprint.vertices));z0=float(open_object.base_z);z1=z0+float(open_object.height);authorities=[]
        for item in closed_objects:
            if item.id==open_object.id or not item.properties.get("geometry_closed",True) or display_kind(item.kind) not in {"ROOM","CORRIDOR","SOLID"}:continue
            lo=max(z0,float(item.base_z));hi=min(z1,float(item.base_z)+float(item.height));cuts=_parts(item.footprint)
            if hi-lo>EPS and (_intersections(base_parts,cuts) or _endpoint_on_boundary(open_object,item)):authorities.append((item,lo,hi,cuts))
        if not authorities:
            brushes=tuple(open_runtime.generate_brushes());return ResolvedOpenConstruction(brushes,("WALL",)*len(brushes),(),source)
        levels=sorted({z0,z1,*[value for _,lo,hi,_ in authorities for value in (lo,hi)]});brushes=[];records=[];material=open_object.properties.get("material","_emptyname")
        for lo,hi in zip(levels,levels[1:]):
            if hi-lo<=EPS:continue
            active=[entry for entry in authorities if entry[1]<hi-EPS and entry[2]>lo+EPS];parts=list(base_parts)
            for _,_,_,cuts in active:parts=_subtract(parts,cuts)
            for part in parts:brushes.extend(Solid(open_object.name,Footprint2D(points=[Point2D(*point) for point in part]),lo,hi-lo,material,open_object.deck_id).generate_brushes())
            if active:
                original_area=sum(_area(part) for part in base_parts);remaining=sum(_area(part) for part in parts);owners=tuple(sorted(item.id for item,_,_,_ in active));exact=any(_endpoint_on_boundary(open_object,item) for item,_,_,_ in active);parallel=any(_collinear_overlap(open_object,item) or _parallel_to_boundary(open_object,item) for item,_,_,_ in active);classification=BoundaryResolution.REDUNDANT_OVERLAP if remaining<=EPS else BoundaryResolution.OPEN_SOLID_PARTIAL_SUPPRESSION if parallel and remaining<original_area-EPS else BoundaryResolution.EXACT_TERMINATION if exact and abs(remaining-original_area)<=EPS else BoundaryResolution.OPEN_SOLID_SPLIT if len(parts)>1 else BoundaryResolution.AUTHORITATIVE_TERMINATION;records.append(BoundaryResolutionRecord(open_object.id,owners,classification,(lo,hi)))
        return ResolvedOpenConstruction(tuple(brushes),("WALL",)*len(brushes),tuple(records),source)
