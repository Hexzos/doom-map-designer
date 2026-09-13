"""M14.13 authoritative, non-destructive pre-extrusion spatial resolution."""
from __future__ import annotations
from dataclasses import dataclass
from enum import Enum
from hashlib import sha256
import json

from dmd.core.decomposition import decompose_to_convex
from dmd.core.footprint import Footprint2D,Point2D
from dmd.project.authoring import display_kind

EPS=1e-7
Point=tuple[float,float]

class SameTypeOverlapPolicy(str,Enum):
    DERIVED_REGIONS="CREATE_DERIVED_REGIONS"
    UNION="UNION_SAME_TYPE_GEOMETRY"
class SharedBoundaryPolicy(str,Enum):AUTO_OPTIMIZED="AUTO_OPTIMIZED";PRESERVE_DOUBLE_WALL="PRESERVE_DOUBLE_WALL"

class SpatialRelationship(str,Enum):
    DISJOINT="DISJOINT";SHARED_BOUNDARY="SHARED_BOUNDARY";CONNECTION="CONNECTION";CLOSED_CONTACT="CLOSED_CONTACT";INTERSECTION="INTERSECTION";NESTED_ROOM="NESTED_ROOM";Z_SEPARATED="Z_SEPARATED";MERGED_REGION="MERGED_REGION";PRESERVE_PARTITIONS="PRESERVE_PARTITIONS";AUTHORITATIVE_BOUNDARY="AUTHORITATIVE_BOUNDARY";EXACT_OVERLAP="EXACT_OVERLAP"

class BoundaryDisposition(str,Enum):GENERATE_WALL="GENERATE_WALL";CANONICAL_SHARED_BOUNDARY="CANONICAL_SHARED_BOUNDARY";SUPPRESS_SHARED_BOUNDARY="SUPPRESS_SHARED_BOUNDARY";OPENING_SEGMENT="OPENING_SEGMENT";MERGED_INTERNAL_BOUNDARY="MERGED_INTERNAL_BOUNDARY"
@dataclass(frozen=True)
class SharedBoundaryInterval:
    owner_id:str;other_owner_ids:tuple[str,...];source_edge:int;start:Point;end:Point;z_interval:tuple[float,float];disposition:BoundaryDisposition;relationship:SpatialRelationship;provenance:str="SEMANTIC_RESOLVER"

@dataclass(frozen=True)
class ResolvedConstructionRegion:
    id:str;semantic_type:str;source_ids:tuple[str,...];derivation_type:str
    footprint:tuple[Point,...];base_z:float;height:float;owner_id:str|None

@dataclass(frozen=True)
class SpatialRelation:
    first_id:str;second_id:str;relationship:SpatialRelationship
    xy_area:float;z_interval:tuple[float,float]|None;opening_eligible:bool=False

@dataclass(frozen=True)
class SpatialDiagnostic:
    code:str;severity:str;object_ids:tuple[str,...];message:str

@dataclass(frozen=True)
class SemanticSpatialResult:
    regions:tuple[ResolvedConstructionRegion,...]
    relationships:tuple[SpatialRelation,...]
    derived_regions:tuple[ResolvedConstructionRegion,...]
    diagnostics:tuple[SpatialDiagnostic,...]
    unresolved_references:tuple[str,...]
    source_fingerprint:str
    boundary_intervals:tuple[SharedBoundaryInterval,...]=()

    @property
    def can_generate(self):return not self.unresolved_references and not any(item.severity=="ERROR" for item in self.diagnostics)

def _area(points):return abs(sum(a[0]*b[1]-b[0]*a[1] for a,b in zip(points,points[1:]+points[:1]))/2) if len(points)>=3 else 0
def _cross(a,b,p):return (b[0]-a[0])*(p[1]-a[1])-(b[1]-a[1])*(p[0]-a[0])
def _clean(points):
    out=[]
    for p in points:
        p=(round(float(p[0]),9),round(float(p[1]),9))
        if not out or abs(p[0]-out[-1][0])>EPS or abs(p[1]-out[-1][1])>EPS:out.append(p)
    if len(out)>1 and abs(out[0][0]-out[-1][0])<=EPS and abs(out[0][1]-out[-1][1])<=EPS:out.pop()
    return tuple(out) if len(out)>=3 and _area(out)>EPS else ()
def _ccw(points):return tuple(points) if sum(a[0]*b[1]-b[0]*a[1] for a,b in zip(points,points[1:]+points[:1]))>=0 else tuple(reversed(points))
def _line_hit(s,e,a,b):
    dx,dy=e[0]-s[0],e[1]-s[1];cx,cy=b[0]-a[0],b[1]-a[1];den=dx*cy-dy*cx
    if abs(den)<=EPS:return e
    t=((a[0]-s[0])*cy-(a[1]-s[1])*cx)/den
    return s[0]+t*dx,s[1]+t*dy
def _halfplane(poly,a,b,inside=True):
    if not poly:return ()
    result=[]
    def keep(p):return _cross(a,b,p)>=-EPS if inside else _cross(a,b,p)<=EPS
    for s,e in zip(poly[-1:]+poly[:-1],poly):
        ks,ke=keep(s),keep(e)
        if ke:
            if not ks:result.append(_line_hit(s,e,a,b))
            result.append(e)
        elif ks:result.append(_line_hit(s,e,a,b))
    return _clean(result)
def convex_intersection(first,second):
    result=_ccw(first)
    for a,b in zip(_ccw(second),_ccw(second)[1:]+_ccw(second)[:1]):
        result=_halfplane(result,a,b,True)
        if not result:break
    return result
def convex_difference(subject,clip):
    remaining=_ccw(subject);outside=[];clip=_ccw(clip)
    for a,b in zip(clip,clip[1:]+clip[:1]):
        part=_halfplane(remaining,a,b,False)
        if part:outside.append(part)
        remaining=_halfplane(remaining,a,b,True)
        if not remaining:break
    return tuple(outside)
def _parts(points):
    fp=Footprint2D(points=[Point2D(*p) for p in points]);return [tuple((v.x,v.y) for v in part.vertices) for part in decompose_to_convex(fp)]
def _subtract(parts,cut_parts):
    output=list(parts)
    for cut in cut_parts:
        next_parts=[]
        for part in output:next_parts.extend(convex_difference(part,cut))
        output=next_parts
    return output
def _intersections(a_parts,b_parts):return [hit for a in a_parts for b in b_parts if (hit:=convex_intersection(a,b)) and _area(hit)>EPS]
def _z(a,b):
    lo=max(a.base_z,b.base_z);hi=min(a.base_z+a.height,b.base_z+b.height);return (lo,hi) if hi-lo>EPS else None
def _rid(kind,sources,derivation,points,z,h):
    payload=json.dumps([kind,sorted(sources),derivation,[[round(x,9),round(y,9)] for x,y in points],z,h],separators=(",",":"));return "resolved:"+sha256(payload.encode()).hexdigest()[:20]

class SemanticSpatialResolver:
    def resolve(self,project,deck_ids=None,policy=None):
        from dmd.project.performance import performance_stage
        objects=[o for o in project.semantic_world.objects if not deck_ids or o.deck_id in set(deck_ids)]
        with performance_stage("semantic_resolver",input_count=len(objects),candidate_pairs=len(objects)*(len(objects)-1)//2):return self._resolve(project,deck_ids,policy)
    def _resolve(self,project,deck_ids=None,policy=None):
        policy=SameTypeOverlapPolicy(policy or project.extensions.get("same_type_overlap_policy",SameTypeOverlapPolicy.DERIVED_REGIONS.value));deck_ids=set(deck_ids) if deck_ids else None
        boundary_policy=SharedBoundaryPolicy(project.extensions.get("shared_boundary_policy",SharedBoundaryPolicy.AUTO_OPTIMIZED.value))
        objects=sorted((o for o in project.semantic_world.objects if deck_ids is None or o.deck_id in deck_ids),key=lambda o:o.id)
        refs=tuple(o.id for o in objects if display_kind(o.kind)=="REFERENCE")
        diagnostics=[SpatialDiagnostic("UNRESOLVED_REFERENCE","ERROR",(value,),"Reference requires semantic assignment before generation.") for value in refs]
        from dmd.project.editable_geometry import EditableGeometryService
        positive=[o for o in objects if display_kind(o.kind) in {"ROOM","CORRIDOR","SOLID"} and o.properties.get("geometry_closed",True) and EditableGeometryService().validate(o).valid]
        cells={o.id:_parts(o.footprint) for o in positive};changed=set();relations=[];derived=[];intervals=[];suppressed=set()
        for index,a in enumerate(positive):
            for b in positive[index+1:]:
                z=_z(a,b);ak,bk=display_kind(a.kind),display_kind(b.kind);hits=_intersections(cells[a.id],cells[b.id])
                if hits and not z:relations.append(SpatialRelation(a.id,b.id,SpatialRelationship.Z_SEPARATED,sum(_area(p) for p in hits),None));continue
                if not hits:continue
                area=sum(_area(p) for p in hits)
                if ak==bk:
                    a_area=sum(_area(p) for p in cells[a.id]);b_area=sum(_area(p) for p in cells[b.id]);nested=ak=="ROOM" and abs(area-min(a_area,b_area))<=EPS
                    exact=abs(area-a_area)<=EPS and abs(area-b_area)<=EPS
                    relation=SpatialRelationship.EXACT_OVERLAP if exact else SpatialRelationship.MERGED_REGION if ak=="CORRIDOR" and boundary_policy is SharedBoundaryPolicy.AUTO_OPTIMIZED else SpatialRelationship.PRESERVE_PARTITIONS if ak=="ROOM" else SpatialRelationship.INTERSECTION
                    relations.append(SpatialRelation(a.id,b.id,relation,area,z))
                    if boundary_policy is SharedBoundaryPolicy.PRESERVE_DOUBLE_WALL:pass
                    elif exact and ak=="CORRIDOR" and boundary_policy is SharedBoundaryPolicy.AUTO_OPTIMIZED:suppressed.add(max(a.id,b.id))
                    elif ak=="ROOM":pass
                    elif not nested and policy is SameTypeOverlapPolicy.DERIVED_REGIONS and relation is not SpatialRelationship.MERGED_REGION:
                        cells[a.id]=_subtract(cells[a.id],hits);cells[b.id]=_subtract(cells[b.id],hits);changed.update((a.id,b.id))
                        for hit in hits:derived.append(ResolvedConstructionRegion(_rid(ak,(a.id,b.id),"INTERSECTION",hit,z[0],z[1]-z[0]),ak,(a.id,b.id),"INTERSECTION",hit,z[0],z[1]-z[0],None))
                elif {ak,bk}=={"ROOM","CORRIDOR"}:
                    room=a if ak=="ROOM" else b;corridor=b if room is a else a
                    cells[corridor.id]=_subtract(cells[corridor.id],_parts(room.footprint));changed.add(corridor.id);relations.append(SpatialRelation(a.id,b.id,SpatialRelationship.AUTHORITATIVE_BOUNDARY,area,z,True))
                elif "SOLID" in {ak,bk} and "CORRIDOR" in {ak,bk}:
                    solid=a if ak=="SOLID" else b;corridor=b if solid is a else a
                    cells[corridor.id]=_subtract(cells[corridor.id],_parts(solid.footprint));changed.add(corridor.id);relations.append(SpatialRelation(a.id,b.id,SpatialRelationship.CLOSED_CONTACT,area,z,False))
                else:relations.append(SpatialRelation(a.id,b.id,SpatialRelationship.CLOSED_CONTACT,area,z,False))
        regions=[]
        for obj in positive:
            if obj.id in suppressed:continue
            kind=display_kind(obj.kind)
            parts=cells[obj.id] if obj.id in changed else [tuple(obj.footprint)]
            for part in parts:regions.append(ResolvedConstructionRegion(_rid(kind,(obj.id,),"SOURCE_OWNED",part,obj.base_z,obj.height),kind,(obj.id,),"SOURCE_OWNED",part,obj.base_z,obj.height,obj.id))
        regions.extend(derived);regions.sort(key=lambda r:r.id);derived.sort(key=lambda r:r.id);relations.sort(key=lambda r:(r.first_id,r.second_id,r.relationship.value))
        fingerprint=sha256(json.dumps([[o.id,o.kind,o.footprint,o.base_z,o.height] for o in objects],sort_keys=True,separators=(",",":")).encode()).hexdigest()
        from dmd.project.boundary_connections import BoundaryConnectionService
        for connection in BoundaryConnectionService().analyze_project(project):
            if not connection.shared_segment or not connection.opening_eligible:continue
            first=next((obj for obj in positive if obj.id==connection.source_id),None);second=next((obj for obj in positive if obj.id==connection.target_id),None)
            if not first or not second:continue
            kinds={display_kind(first.kind),display_kind(second.kind)};relationship=SpatialRelationship.AUTHORITATIVE_BOUNDARY if kinds=={"ROOM","CORRIDOR"} else SpatialRelationship.MERGED_REGION if kinds=={"CORRIDOR"} else SpatialRelationship.PRESERVE_PARTITIONS;disposition=BoundaryDisposition.SUPPRESS_SHARED_BOUNDARY if relationship is SpatialRelationship.AUTHORITATIVE_BOUNDARY else BoundaryDisposition.MERGED_INTERNAL_BOUNDARY if relationship is SpatialRelationship.MERGED_REGION else BoundaryDisposition.GENERATE_WALL
            if not any({value.first_id,value.second_id}=={first.id,second.id} for value in relations):relations.append(SpatialRelation(first.id,second.id,relationship,0.0,_z(first,second),relationship is SpatialRelationship.AUTHORITATIVE_BOUNDARY))
            for owner,other,edge in ((first,second,connection.source_edge),(second,first,connection.target_edge)):
                owner_disposition=disposition
                if relationship is SpatialRelationship.AUTHORITATIVE_BOUNDARY and display_kind(owner.kind)=="ROOM":owner_disposition=BoundaryDisposition.GENERATE_WALL
                if boundary_policy is SharedBoundaryPolicy.PRESERVE_DOUBLE_WALL:owner_disposition=BoundaryDisposition.GENERATE_WALL
                intervals.append(SharedBoundaryInterval(owner.id,(other.id,),edge,connection.shared_segment[0],connection.shared_segment[1],_z(first,second),owner_disposition,relationship,"IMPORTED_SVG" if owner.source_id else "MANUAL_DMD"))
        # Room identity and partition semantics remain independent from the
        # physical wall owner. Adjacent Rooms were historically skipped by
        # BoundaryConnectionService.analyze_project (Corridor-only), causing
        # both HOLLOW shells to emit an inward wall. Resolve exact/partial
        # collinear intervals here before physical construction.
        rooms=[obj for obj in positive if display_kind(obj.kind)=="ROOM"]
        connection_service=BoundaryConnectionService()
        for index,first in enumerate(rooms):
            for second in rooms[index+1:]:
                if first.deck_id!=second.deck_id:continue
                connection=connection_service.analyze_pair(first,second)
                if not connection.shared_segment:continue
                z_overlap=_z(first,second);compatible=z_overlap is not None and abs(first.base_z-second.base_z)<=EPS and abs(first.base_z+first.height-second.base_z-second.height)<=EPS
                if not any({value.first_id,value.second_id}=={first.id,second.id} and value.relationship is SpatialRelationship.PRESERVE_PARTITIONS for value in relations):relations.append(SpatialRelation(first.id,second.id,SpatialRelationship.PRESERVE_PARTITIONS,0.0,z_overlap,False))
                canonical=min(first.id,second.id)
                for owner,other,edge in ((first,second,connection.source_edge),(second,first,connection.target_edge)):
                    disposition=BoundaryDisposition.GENERATE_WALL
                    if boundary_policy is SharedBoundaryPolicy.AUTO_OPTIMIZED and compatible:disposition=BoundaryDisposition.CANONICAL_SHARED_BOUNDARY if owner.id==canonical else BoundaryDisposition.SUPPRESS_SHARED_BOUNDARY
                    intervals.append(SharedBoundaryInterval(owner.id,(other.id,),edge,connection.shared_segment[0],connection.shared_segment[1],z_overlap,disposition,SpatialRelationship.PRESERVE_PARTITIONS,"IMPORTED_SVG" if owner.source_id else "MANUAL_DMD"))
        intervals.sort(key=lambda value:(value.owner_id,value.source_edge,value.start,value.end));relations.sort(key=lambda r:(r.first_id,r.second_id,r.relationship.value));return SemanticSpatialResult(tuple(regions),tuple(relations),tuple(derived),tuple(diagnostics),refs,"sha256:"+fingerprint,tuple(intervals))
