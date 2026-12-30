"""Pre-HOLLOW materialization of resolved semantic Corridor topology."""
from __future__ import annotations
from dataclasses import dataclass
from dmd.core.decomposition import decompose_to_convex
from dmd.core.footprint import Footprint2D,Point2D
from dmd.core.geometry import create_convex_prism_brush
from dmd.core.extrusion import mitered_boundary_wall_quad
from dmd.core.shell import StructuralShell
from dmd.project.semantic_spatial import EPS,_parts,_subtract

Point=tuple[float,float]
@dataclass(frozen=True)
class ResolvedBoundarySegment:
    owner_id:str;source_edge:int;start:Point;end:Point;disposition:str
@dataclass(frozen=True)
class ResolvedCorridorConstruction:
    owner_id:str;floor_regions:tuple[tuple[Point,...],...];boundary_segments:tuple[ResolvedBoundarySegment,...]

@dataclass(frozen=True)
class ResolvedRoomConstruction:
    owner_id:str;boundary_segments:tuple[ResolvedBoundarySegment,...]

def _cross(a,b,p):return (b[0]-a[0])*(p[1]-a[1])-(b[1]-a[1])*(p[0]-a[0])
def _on_segment(p,a,b):return abs(_cross(a,b,p))<=EPS and min(a[0],b[0])-EPS<=p[0]<=max(a[0],b[0])+EPS and min(a[1],b[1])-EPS<=p[1]<=max(a[1],b[1])+EPS
def _inside(p,poly):
    inside=False
    for a,b in zip(poly,poly[1:]+poly[:1]):
        if _on_segment(p,a,b):return True
        if (a[1]>p[1])!=(b[1]>p[1]) and p[0]<(b[0]-a[0])*(p[1]-a[1])/(b[1]-a[1])+a[0]:inside=not inside
    return inside
def _intersection_t(a,b,c,d):
    rx,ry=b[0]-a[0],b[1]-a[1];sx,sy=d[0]-c[0],d[1]-c[1];den=rx*sy-ry*sx
    if abs(den)<=EPS:return None
    qx,qy=c[0]-a[0],c[1]-a[1];t=(qx*sy-qy*sx)/den;u=(qx*ry-qy*rx)/den
    return t if EPS<t<1-EPS and -EPS<=u<=1+EPS else None
def _edge_segments(owner_id,index,a,b,others):
    values={0.0,1.0}
    for poly in others:
        for c,d in zip(poly,poly[1:]+poly[:1]):
            value=_intersection_t(a,b,c,d)
            if value is not None:values.add(value)
    ordered=sorted(values);result=[]
    for lo,hi in zip(ordered,ordered[1:]):
        start=(a[0]+(b[0]-a[0])*lo,a[1]+(b[1]-a[1])*lo);end=(a[0]+(b[0]-a[0])*hi,a[1]+(b[1]-a[1])*hi);mid=((start[0]+end[0])/2,(start[1]+end[1])/2)
        internal=any(_inside(mid,poly) for poly in others)
        result.append(ResolvedBoundarySegment(owner_id,index,start,end,"MERGED_INTERNAL_BOUNDARY" if internal else "EXTERIOR_BOUNDARY"))
    return result

def resolve_corridor_component(objects,blocking_polygons=None):
    blocking_polygons=blocking_polygons or {}
    ordered=sorted(objects,key=lambda value:value.id);previous=[];result={}
    for obj in ordered:
        polygon=tuple((float(x),float(y)) for x,y in obj.footprint);regions=_subtract(_parts(polygon),previous) if previous else _parts(polygon);previous.extend(_parts(polygon));others=[tuple(other.footprint) for other in ordered if other.id!=obj.id]+[tuple(value) for value in blocking_polygons.get(obj.id,())];segments=[]
        for index,(a,b) in enumerate(zip(polygon,polygon[1:]+polygon[:1])):segments.extend(_edge_segments(obj.id,index,a,b,others))
        result[obj.id]=ResolvedCorridorConstruction(obj.id,tuple(regions),tuple(segments))
    return result

def _fit_passage_end(quad, index, contacts):
    """Meet the actual shared plane at both outer and inner wall edges."""
    outer = quad[index]
    inner = 3-index
    opposite = quad[2+index]
    for a,b in contacts:
        if not any(abs(p[0]-outer[0])<EPS and abs(p[1]-outer[1])<EPS for p in (a,b)):
            continue
        # Intersect the offset side line with the finite contact segment.
        d0 = _cross(a,b,quad[inner])
        d1 = _cross(a,b,opposite)
        if abs(d0-d1)<EPS:
            raise ValueError("Passage parallel to corridor side")
        t = d0/(d0-d1)
        point = tuple(x+t*(y-x) for x,y in zip(quad[inner],opposite))
        if t>=1 or not _on_segment(point,a,b):
            raise ValueError("Insufficient wall length at passage")
        quad[inner] = point
        return


def build_resolved_corridor_shell(obj,resolution,material="_emptyname",*,contacts=()):
    z0=obj.base_z;z1=z0+obj.height;t=obj.thickness;floor=[];ceiling=[];walls=[]
    for region in resolution.floor_regions:
        fp=Footprint2D(points=[Point2D(*point) for point in region])
        for part in decompose_to_convex(fp):
            points=[(value.x,value.y) for value in part.normalized_vertices()];floor.append(create_convex_prism_brush(points,z0-t,z0,material));ceiling.append(create_convex_prism_brush(points,z1,z1+t,material))
    polygon=tuple(obj.footprint);signed=sum(a[0]*b[1]-b[0]*a[1] for a,b in zip(polygon,polygon[1:]+polygon[:1]));direction=1 if signed>=0 else -1;finish=obj.properties.get("connection_finish","ROOM_COVERED_STRAIGHT");connection_points=tuple(point for value in resolution.boundary_segments if value.disposition=="MERGED_INTERNAL_BOUNDARY" for point in (value.start,value.end))
    for segment in resolution.boundary_segments:
        if segment.disposition!="EXTERIOR_BOUNDARY":continue
        a,b=segment.start,segment.end;dx,dy=b[0]-a[0],b[1]-a[1];length=(dx*dx+dy*dy)**.5
        if length<=EPS:continue
        quad=list(mitered_boundary_wall_quad(polygon,segment.source_edge,a,b,t))
        if finish=="ROOM_COVERED_STRAIGHT":
            nx,ny=direction*(-dy/length),direction*(dx/length)
            if any((a[0]-p[0])**2+(a[1]-p[1])**2<=EPS**2 for p in connection_points):quad[3]=(a[0]+nx*t,a[1]+ny*t)
            if any((b[0]-p[0])**2+(b[1]-p[1])**2<=EPS**2 for p in connection_points):quad[2]=(b[0]+nx*t,b[1]+ny*t)
        if contacts:
            _fit_passage_end(quad,0,contacts)
            _fit_passage_end(quad,1,contacts)
        walls.append(create_convex_prism_brush(tuple(quad),z0,z1,material))
    return StructuralShell(floor_brushes=floor,wall_brushes=walls,ceiling_brushes=ceiling)

def resolve_room_partitions(objects,intervals):
    by_owner={obj.id:[] for obj in objects}
    for value in intervals:
        if value.owner_id in by_owner and value.relationship.value=="PRESERVE_PARTITIONS":by_owner[value.owner_id].append(value)
    output={}
    for obj in sorted(objects,key=lambda value:value.id):
        polygon=tuple((float(x),float(y)) for x,y in obj.footprint);segments=[]
        for edge,(a,b) in enumerate(zip(polygon,polygon[1:]+polygon[:1])):
            cuts={0.0,1.0};matches=[];dx,dy=b[0]-a[0],b[1]-a[1];den=dx*dx+dy*dy
            for value in by_owner[obj.id]:
                if value.source_edge!=edge or den<=EPS:continue
                lo=((value.start[0]-a[0])*dx+(value.start[1]-a[1])*dy)/den;hi=((value.end[0]-a[0])*dx+(value.end[1]-a[1])*dy)/den;lo,hi=sorted((max(0,min(1,lo)),max(0,min(1,hi))));cuts.update((lo,hi));matches.append((lo,hi,value.disposition.value))
            ordered=sorted(cuts)
            for lo,hi in zip(ordered,ordered[1:]):
                if hi-lo<=EPS:continue
                mid=(lo+hi)/2;disposition=next((kind for start,end,kind in matches if start-EPS<=mid<=end+EPS),"GENERATE_WALL");start=(a[0]+dx*lo,a[1]+dy*lo);end=(a[0]+dx*hi,a[1]+dy*hi);segments.append(ResolvedBoundarySegment(obj.id,edge,start,end,disposition))
        output[obj.id]=ResolvedRoomConstruction(obj.id,tuple(segments))
    return output

def build_resolved_room_shell(obj,resolution,material="_emptyname"):
    polygon=tuple((float(x),float(y)) for x,y in obj.footprint);fp=Footprint2D(points=[Point2D(*point) for point in polygon]);z0=obj.base_z;z1=z0+obj.height;t=obj.thickness;floor=[];ceiling=[];walls=[]
    for part in decompose_to_convex(fp):
        points=[(value.x,value.y) for value in part.normalized_vertices()];floor.append(create_convex_prism_brush(points,z0-t,z0,material));ceiling.append(create_convex_prism_brush(points,z1,z1+t,material))
    signed=sum(a[0]*b[1]-b[0]*a[1] for a,b in zip(polygon,polygon[1:]+polygon[:1]));direction=1 if signed>=0 else -1
    for segment in resolution.boundary_segments:
        if segment.disposition=="SUPPRESS_SHARED_BOUNDARY":continue
        a,b=segment.start,segment.end;dx,dy=b[0]-a[0],b[1]-a[1];length=(dx*dx+dy*dy)**.5
        if length<=EPS:continue
        nx,ny=direction*(-dy/length),direction*(dx/length)
        if segment.disposition=="CANONICAL_SHARED_BOUNDARY":quad=((a[0]-nx*t/2,a[1]-ny*t/2),(b[0]-nx*t/2,b[1]-ny*t/2),(b[0]+nx*t/2,b[1]+ny*t/2),(a[0]+nx*t/2,a[1]+ny*t/2))
        else:quad=mitered_boundary_wall_quad(polygon,segment.source_edge,a,b,t)
        walls.append(create_convex_prism_brush(quad,z0,z1,material))
    return StructuralShell(floor_brushes=floor,wall_brushes=walls,ceiling_brushes=ceiling)
