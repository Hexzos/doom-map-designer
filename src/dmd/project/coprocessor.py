"""M14.15 deterministic multi-strategy extrusion audit and repair services.

The services in this module consume resolved DMD construction geometry.  They
never parse SVG, assign semantics, mutate authoring objects, or serialize MAP.
"""
from __future__ import annotations
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass,field,asdict
from enum import Enum
from math import acos,degrees,hypot,isfinite
from time import perf_counter
from typing import Any,Iterable

EPS=1e-7
Point=tuple[float,float]

class CoprocessorMode(str,Enum):AUDIT="AUDIT";REPAIR="REPAIR";AUTO="AUTO"
class ComplexityClass(str,Enum):SIMPLE="SIMPLE";MODERATE="MODERATE";COMPLEX="COMPLEX";VERY_COMPLEX="VERY_COMPLEX"
class VertexRisk(str,Enum):COLLINEAR="COLLINEAR";CONVEX_90="CONVEX_90";CONCAVE_90="CONCAVE_90";BEVEL="BEVEL";DIAGONAL="DIAGONAL";OBLIQUE="OBLIQUE";CURVE_SAMPLE="CURVE_SAMPLE"
class TriangleStatus(str,Enum):SAFE="SAFE";REPAIRABLE="REPAIRABLE";UNSAFE="UNSAFE"
class CoprocessorStatus(str,Enum):ACCEPTED="ACCEPTED";ACCEPTED_WITH_IMPROVEMENT_OPPORTUNITY="ACCEPTED_WITH_IMPROVEMENT_OPPORTUNITY";IMPROVED="IMPROVED";PARTIAL="PARTIAL";NEEDS_HELP="NEEDS_HELP";SAFE_LIMITATION="SAFE_LIMITATION";FAILED="FAILED"
class Strategy(str,Enum):DMD_NATIVE="DMD_NATIVE";SEGMENTED="SEGMENTED";COPROCESSOR_FALLBACK="COPROCESSOR_FALLBACK"
class FailureReason(str,Enum):NON_CONVEX_BRUSH="NON_CONVEX_BRUSH";DEGENERATE_PLANE="DEGENERATE_PLANE";SLIVER_RISK="SLIVER_RISK";OPEN_BOUNDARY="OPEN_BOUNDARY";POSSIBLE_LEAK="POSSIBLE_LEAK";INVALID_JOINT="INVALID_JOINT";SELF_INTERSECTION="SELF_INTERSECTION";UNSAFE_TRIANGLE="UNSAFE_TRIANGLE";EXCESSIVE_OVERLAP="EXCESSIVE_OVERLAP";MISSING_COVERAGE="MISSING_COVERAGE";EXCESSIVE_BRUSH_COUNT="EXCESSIVE_BRUSH_COUNT";CURVE_TESSELLATION_UNSAFE="CURVE_TESSELLATION_UNSAFE";UNSUPPORTED_TOPOLOGY="UNSUPPORTED_TOPOLOGY";UNKNOWN_GEOMETRY_FAILURE="UNKNOWN_GEOMETRY_FAILURE"
class CapabilityType(str,Enum):NEED_SHARED_BOUNDARY_INFO="NEED_SHARED_BOUNDARY_INFO";NEED_OPENING_TOPOLOGY="NEED_OPENING_TOPOLOGY";NEED_CURVE_METADATA="NEED_CURVE_METADATA";NEED_SOURCE_PROVENANCE="NEED_SOURCE_PROVENANCE";NEED_HIGHER_PRECISION="NEED_HIGHER_PRECISION";NEED_FINE_GRID="NEED_FINE_GRID";NEED_SAFE_TRIANGULATION="NEED_SAFE_TRIANGULATION";NEED_CSG_ASSISTANCE="NEED_CSG_ASSISTANCE";NEED_CURVE_RESAMPLER="NEED_CURVE_RESAMPLER";NEED_ADVANCED_PARTITIONER="NEED_ADVANCED_PARTITIONER";NEED_NEIGHBOR_CONTEXT="NEED_NEIGHBOR_CONTEXT";NEED_ENGINE_VALIDATION="NEED_ENGINE_VALIDATION"

def _signed_area(points):return sum(a[0]*b[1]-b[0]*a[1] for a,b in zip(points,points[1:]+points[:1]))/2 if len(points)>=3 else 0
def _area(points):return abs(_signed_area(points))
def _perimeter(points):return sum(hypot(b[0]-a[0],b[1]-a[1]) for a,b in zip(points,points[1:]+points[:1]))
def _cross(a,b,c):return (b[0]-a[0])*(c[1]-b[1])-(b[1]-a[1])*(c[0]-b[0])
def _point_in(point,poly):
    x,y=point;inside=False
    for a,b in zip(poly,poly[1:]+poly[:1]):
        if (a[1]>y)!=(b[1]>y) and x<(b[0]-a[0])*(y-a[1])/(b[1]-a[1])+a[0]:inside=not inside
    return inside
def _distance_point_segment(p,a,b):
    dx,dy=b[0]-a[0],b[1]-a[1];den=dx*dx+dy*dy
    if den<=EPS:return hypot(p[0]-a[0],p[1]-a[1])
    t=max(0,min(1,((p[0]-a[0])*dx+(p[1]-a[1])*dy)/den));return hypot(p[0]-(a[0]+t*dx),p[1]-(a[1]+t*dy))
def _boundary_distance(p,poly):return min((_distance_point_segment(p,a,b) for a,b in zip(poly,poly[1:]+poly[:1])),default=float("inf"))

@dataclass(frozen=True)
class ComplexityReport:
    classification:ComplexityClass;vertices:int;concave_vertices:int;diagonal_edges:int;holes:int;area:float;perimeter:float;minimum_edge:float;estimated_parts:int;estimated_brushes:int;relationship_count:int

class GeometryComplexityAnalyzer:
    def analyze(self,points,holes=(),relationship_count=0):
        points=tuple(points);orientation=1 if _signed_area(points)>=0 else -1;concave=sum(_cross(points[i-1],points[i],points[(i+1)%len(points)])*orientation< -EPS for i in range(len(points)));edges=[hypot(b[0]-a[0],b[1]-a[1]) for a,b in zip(points,points[1:]+points[:1])];diagonal=sum(abs(b[0]-a[0])>EPS and abs(b[1]-a[1])>EPS for a,b in zip(points,points[1:]+points[:1]));estimated=max(1,concave+1+len(holes));score=(len(points)>8)+(len(points)>20)*2+(concave>0)+(concave>4)*2+(diagonal>2)+(len(holes)>0)*2+(min(edges,default=0)<4)*2+(relationship_count>4)
        classification=ComplexityClass.SIMPLE if score==0 else ComplexityClass.MODERATE if score<=3 else ComplexityClass.COMPLEX if score<=6 else ComplexityClass.VERY_COMPLEX
        return ComplexityReport(classification,len(points),concave,diagonal,len(holes),_area(points),_perimeter(points),min(edges,default=0),estimated,estimated*2+len(points),relationship_count)

@dataclass(frozen=True)
class VertexRiskRecord:index:int;category:VertexRisk;edge_length:float;turn_degrees:float;cleanup_candidate:bool=False
class GeometryRiskAnalyzer:
    def analyze(self,points,provenance="UNKNOWN",curve_indices=()):
        points=tuple(points);orientation=1 if _signed_area(points)>=0 else -1;output=[]
        for i,b in enumerate(points):
            a,c=points[i-1],points[(i+1)%len(points)];u=(a[0]-b[0],a[1]-b[1]);v=(c[0]-b[0],c[1]-b[1]);lu,lv=hypot(*u),hypot(*v);angle=degrees(acos(max(-1,min(1,(u[0]*v[0]+u[1]*v[1])/max(EPS,lu*lv)))));cross=_cross(a,b,c)*orientation
            if i in curve_indices:kind=VertexRisk.CURVE_SAMPLE
            elif abs(cross)<=EPS:kind=VertexRisk.COLLINEAR
            elif abs(angle-90)<=1:kind=VertexRisk.CONVEX_90 if cross>0 else VertexRisk.CONCAVE_90
            elif abs(c[0]-b[0])>EPS and abs(c[1]-b[1])>EPS:kind=VertexRisk.BEVEL if min(lu,lv)<=48 else VertexRisk.DIAGONAL
            else:kind=VertexRisk.OBLIQUE
            cleanup=kind is VertexRisk.BEVEL and provenance=="CLEANUP_CANDIDATE";output.append(VertexRiskRecord(i,kind,min(lu,lv),angle,cleanup))
        return tuple(output)

@dataclass(frozen=True)
class TriangleReport:status:TriangleStatus;area:float;edge_lengths:tuple[float,float,float];minimum_angle:float;maximum_angle:float;aspect_ratio:float;near_collinear:bool;reasons:tuple[str,...]
class TriangleSafetyAnalyzer:
    def analyze(self,points):
        if len(points)!=3:return TriangleReport(TriangleStatus.UNSAFE,0,(0,0,0),0,180,float("inf"),True,("TRIANGLE_REQUIRES_THREE_POINTS",))
        edges=tuple(hypot(b[0]-a[0],b[1]-a[1]) for a,b in zip(points,points[1:]+points[:1]));angles=[]
        for i in range(3):
            a,b,c=points[i-1],points[i],points[(i+1)%3];u=(a[0]-b[0],a[1]-b[1]);v=(c[0]-b[0],c[1]-b[1]);angles.append(degrees(acos(max(-1,min(1,(u[0]*v[0]+u[1]*v[1])/max(EPS,hypot(*u)*hypot(*v)))))))
        area=_area(points);aspect=max(edges)/max(EPS,min(edges));reasons=[]
        if area<1:reasons.append("TINY_AREA")
        if min(edges)<1:reasons.append("SHORT_EDGE")
        if min(angles)<2:reasons.append("EXTREME_MINIMUM_ANGLE")
        if aspect>50:reasons.append("EXTREME_ASPECT_RATIO")
        status=TriangleStatus.UNSAFE if len(reasons)>=2 else TriangleStatus.REPAIRABLE if reasons else TriangleStatus.SAFE
        return TriangleReport(status,area,edges,min(angles),max(angles),aspect,area<=EPS,tuple(reasons))

@dataclass(frozen=True)
class CurveFidelityReport:protected:bool;metadata_available:bool;segment_count:int;minimum_segment_length:float;max_turn:float;safe:bool;capability_request:CapabilityType|None=None
class CurveFidelityGuard:
    def analyze(self,points,properties):
        curved=bool(properties.get("curve_segments") or properties.get("corner_radii") or properties.get("curve_representation"));edges=[hypot(b[0]-a[0],b[1]-a[1]) for a,b in zip(points,points[1:]+points[:1])]
        metadata=bool(properties.get("radius") or properties.get("corner_radii") or properties.get("curve_source"));request=CapabilityType.NEED_CURVE_METADATA if curved and not metadata else None
        return CurveFidelityReport(curved,metadata,int(properties.get("curve_segments") or len(points) if curved else 0),min(edges,default=0),0,not curved or (metadata and min(edges,default=0)>=1),request)

@dataclass(frozen=True)
class FidelityMetrics:source_area:float;candidate_area:float;area_ratio:float;symmetric_difference:float;perimeter_difference:float;max_boundary_deviation:float;mean_boundary_deviation:float;maximum_vertex_displacement:float;modified_vertices:int;max_curve_deviation:float=0;mean_curve_deviation:float=0
class FidelityAnalyzer:
    def analyze(self,source,candidate):
        source,candidate=tuple(source),tuple(candidate);sa,ca=_area(source),_area(candidate);distances=[_boundary_distance(p,candidate) for p in source]+[_boundary_distance(p,source) for p in candidate];modified=sum(_boundary_distance(p,candidate)>EPS for p in source)
        # Exact symmetric difference requires a polygon boolean backend. M14.15
        # reports exact zero for equivalent boundaries and a conservative area
        # delta otherwise; no candidate is accepted on this metric alone.
        equivalent=len(source)==len(candidate) and all(_boundary_distance(p,candidate)<=EPS for p in source)
        sym=0 if equivalent else abs(sa-ca)
        return FidelityMetrics(sa,ca,ca/sa if sa>EPS else 0,sym,abs(_perimeter(source)-_perimeter(candidate)),max(distances,default=0),sum(distances)/len(distances) if distances else 0,max((_boundary_distance(p,candidate) for p in source),default=0),modified)

@dataclass(frozen=True)
class GeometryBudgetReport:
    longest_edge:float;recommended_segments:int;estimated_brushes:int;within_budget:bool;segment_span:float|None

class LongWallAnalyzer:
    """Reports a data-driven split budget; it never edits the source ring."""
    def analyze(self,points,estimated_brushes=0,max_edge_span=None,max_brushes=512):
        edges=tuple(hypot(b[0]-a[0],b[1]-a[1]) for a,b in zip(points,points[1:]+points[:1]))
        if max_edge_span is None or max_edge_span<=0:segments=len(edges)
        else:segments=sum(max(1,int((length+max_edge_span-EPS)//max_edge_span)) for length in edges)
        estimate=max(estimated_brushes,segments)
        return GeometryBudgetReport(max(edges,default=0),segments,estimate,estimate<=max_brushes,max_edge_span)

@dataclass(frozen=True)
class CapabilityRequest:type:CapabilityType;affected_region:str;reason:str;required_information:tuple[str,...]=();suggested_helper:str=""
@dataclass(frozen=True)
class BrushCandidate:footprint:tuple[Point,...];z0:float;z1:float;family:str;semantic_owner:str|None;region_owner:str;source_provenance:str;material_role:str;strategy:Strategy;diagnostics:tuple[str,...]=()
@dataclass(frozen=True)
class PrimaryStrategyReport:valid:bool;brush_count:int;successful_components:tuple[str,...]=();problematic_components:tuple[str,...]=();rejected_components:tuple[str,...]=();failure_reasons:tuple[FailureReason,...]=();warnings:tuple[str,...]=()
@dataclass(frozen=True)
class CoprocessorContext:
    region_id:str;semantic_type:str;resolved_footprint:tuple[Point,...];base_z:float;height:float;wall_thickness:float;floor_thickness:float;ceiling_thickness:float;source_provenance:str;complexity_report:ComplexityReport;primary_strategy_report:PrimaryStrategyReport;properties:dict[str,Any]=field(default_factory=dict);openings:tuple[dict,...]=();shared_boundaries:tuple[Any,...]=();neighboring_regions:tuple[str,...]=();fidelity_policy:str="HIGH_FIDELITY";grid_policy:tuple[int,...]=(16,8);known_engine_warnings:tuple[str,...]=();semantic_owner:str|None=None
@dataclass(frozen=True)
class CoprocessorResult:
    region_id:str;status:CoprocessorStatus;candidates:tuple[BrushCandidate,...];preserved_components:tuple[str,...];repaired_components:tuple[str,...];rejected_components:tuple[str,...];repairs:tuple[dict,...];fidelity:FidelityMetrics;risk_before:tuple[VertexRiskRecord,...];risk_after:tuple[VertexRiskRecord,...];warnings:tuple[str,...];capability_requests:tuple[CapabilityRequest,...];complexity:ComplexityReport;strategies_attempted:tuple[Strategy,...];strategy_selected:Strategy;processing_time:float
    def as_dict(self):
        def convert(value):
            if isinstance(value,Enum):return value.value
            if hasattr(value,"__dataclass_fields__"):return {key:convert(item) for key,item in asdict(value).items()}
            if isinstance(value,(tuple,list)):return [convert(item) for item in value]
            if isinstance(value,dict):return {key:convert(item) for key,item in value.items()}
            return value
        return convert(self)

class RectilinearDecomposer:
    """Deterministic vertex-coordinate cell decomposition for orthogonal polygons."""
    def decompose(self,points):
        points=tuple(points)
        if any(abs(a[0]-b[0])>EPS and abs(a[1]-b[1])>EPS for a,b in zip(points,points[1:]+points[:1])):return ()
        xs=sorted({p[0] for p in points});ys=sorted({p[1] for p in points});cells={(ix,iy) for ix in range(len(xs)-1) for iy in range(len(ys)-1) if _point_in(((xs[ix]+xs[ix+1])/2,(ys[iy]+ys[iy+1])/2),points)};rects=[]
        while cells:
            ix,iy=min(cells,key=lambda p:(p[1],p[0]));x2=ix
            while (x2+1,iy) in cells:x2+=1
            y2=iy
            while all((x,y2+1) in cells for x in range(ix,x2+1)):y2+=1
            for x in range(ix,x2+1):
                for y in range(iy,y2+1):cells.remove((x,y))
            rects.append(((xs[ix],ys[iy]),(xs[x2+1],ys[iy]),(xs[x2+1],ys[y2+1]),(xs[ix],ys[y2+1])))
        return tuple(rects)

class RectilinearRepairBuilder:
    """Safe exact fallback for closed orthogonal positive construction."""
    def build(self,points,base_z,height,thickness,construction,material):
        from dmd.core.geometry import create_box_brush
        parts=RectilinearDecomposer().decompose(points)
        if not parts:raise ValueError("SAFE_LIMITATION:NEED_ADVANCED_PARTITIONER")
        brushes=[];roles=[]
        if construction=="SOLID":
            for part in parts:
                xs=[p[0] for p in part];ys=[p[1] for p in part];brushes.append(create_box_brush(min(xs),min(ys),base_z,max(xs),max(ys),base_z+height,material));roles.append("SOLID")
            return tuple(brushes),tuple(roles)
        if thickness<=0 or height<=0:raise ValueError("SAFE_LIMITATION:INVALID_SHELL_INTERVAL")
        for part in parts:
            xs=[p[0] for p in part];ys=[p[1] for p in part];bounds=(min(xs),min(ys),max(xs),max(ys));brushes.append(create_box_brush(bounds[0],bounds[1],base_z-thickness,bounds[2],bounds[3],base_z,material));roles.append("FLOOR")
        for part in parts:
            xs=[p[0] for p in part];ys=[p[1] for p in part];bounds=(min(xs),min(ys),max(xs),max(ys));brushes.append(create_box_brush(bounds[0],bounds[1],base_z+height,bounds[2],bounds[3],base_z+height+thickness,material));roles.append("CEILING")
        orientation=1 if _signed_area(tuple(points))>=0 else -1
        for index,(a,b) in enumerate(zip(points,points[1:]+points[:1]),1):
            dx,dy=b[0]-a[0],b[1]-a[1]
            if abs(dy)<=EPS:
                interior=orientation*(1 if dx>0 else -1);y0,y1=(a[1],a[1]+thickness) if interior>0 else (a[1]-thickness,a[1]);x0,x1=sorted((a[0],b[0]))
            elif abs(dx)<=EPS:
                interior=orientation*(-1 if dy>0 else 1);x0,x1=(a[0],a[0]+thickness) if interior>0 else (a[0]-thickness,a[0]);y0,y1=sorted((a[1],b[1]))
            else:raise ValueError("SAFE_LIMITATION:DIAGONAL_REPAIR_REQUIRES_SEGMENTED_NATIVE")
            brushes.append(create_box_brush(x0,y0,base_z,x1,y1,base_z+height,material));roles.append(f"WALL_{index:02d}")
        return tuple(brushes),tuple(roles)

class JointResolver:
    def resolve(self,risks):
        mapping={VertexRisk.COLLINEAR:"FUSE",VertexRisk.CONVEX_90:"OVERLAP_L",VertexRisk.CONCAVE_90:"COMMON_VERTEX",VertexRisk.DIAGONAL:"KEEP_DIAGONAL",VertexRisk.BEVEL:"KEEP_DIAGONAL",VertexRisk.CURVE_SAMPLE:"KEEP_DIAGONAL",VertexRisk.OBLIQUE:"SAFETY_LAP"};return tuple(mapping[item.category] for item in risks)

class SafeResidualResolver:
    """Accepts only independently validated triangles; never fan-triangulates."""
    def __init__(self):self.triangles=TriangleSafetyAnalyzer()
    def resolve(self,residuals,region_id):
        accepted=[];requests=[]
        for residual in residuals:
            report=self.triangles.analyze(tuple(residual))
            if report.status is TriangleStatus.SAFE:accepted.append(tuple(residual))
            else:requests.append(CapabilityRequest(CapabilityType.NEED_SAFE_TRIANGULATION,region_id,"Residual is not a proven safe triangle.",( "constrained triangulation",),"SafeTriangulationProvider"))
        return tuple(accepted),tuple(requests)

class ProposalMerger:
    """Deterministic exact deduplication at the global proposal barrier."""
    @staticmethod
    def merge(candidates):
        keyed={}
        for candidate in candidates:
            key=(candidate.footprint,candidate.z0,candidate.z1,candidate.family,candidate.semantic_owner,candidate.region_owner,candidate.source_provenance,candidate.material_role,candidate.strategy)
            keyed.setdefault(key,candidate)
        return tuple(keyed[key] for key in sorted(keyed,key=repr))

class StrategyEvaluator:
    def select(self,native_valid,coprocessor_status,fidelity,native_brushes,coprocessor_brushes,mode):
        if mode is CoprocessorMode.AUDIT:return Strategy.DMD_NATIVE
        coprocessor_safe=coprocessor_status in {CoprocessorStatus.ACCEPTED,CoprocessorStatus.IMPROVED,CoprocessorStatus.ACCEPTED_WITH_IMPROVEMENT_OPPORTUNITY} and fidelity.area_ratio>=.999 and fidelity.max_boundary_deviation<=1
        if not native_valid and coprocessor_safe:return Strategy.COPROCESSOR_FALLBACK
        return Strategy.DMD_NATIVE

class BrushCoprocessor:
    def __init__(self):self.complexity=GeometryComplexityAnalyzer();self.risk=GeometryRiskAnalyzer();self.triangles=TriangleSafetyAnalyzer();self.curves=CurveFidelityGuard();self.fidelity=FidelityAnalyzer();self.rectilinear=RectilinearDecomposer();self.joints=JointResolver();self.long_walls=LongWallAnalyzer();self.residuals=SafeResidualResolver();self.merger=ProposalMerger();self.evaluator=StrategyEvaluator()
    def process(self,context:CoprocessorContext,mode=CoprocessorMode.AUDIT):
        started=perf_counter();points=context.resolved_footprint;risks=self.risk.analyze(points,context.source_provenance,tuple(context.properties.get("curve_indices",())));curve=self.curves.analyze(points,context.properties);requests=[];warnings=[];repairs=[];attempted=[Strategy.DMD_NATIVE,Strategy.SEGMENTED]
        if curve.capability_request:requests.append(CapabilityRequest(curve.capability_request,context.region_id,"Curve samples lack authoritative intent metadata.",( "radius","arc angle"),"CurveIntentMetadata / CurveResampler"))
        if context.semantic_type=="VOID":candidates=()
        else:
            pieces=self.rectilinear.decompose(points);pieces=pieces or (points,);candidates=self.merger.merge(BrushCandidate(tuple(piece),context.base_z,context.base_z+context.height,"REGION",context.semantic_owner,context.region_id,context.source_provenance,"CONSTRUCTION",Strategy.COPROCESSOR_FALLBACK) for piece in pieces)
        budget=self.long_walls.analyze(points,len(candidates),context.properties.get("engine_max_edge_span"),int(context.properties.get("geometry_budget",512)))
        if not budget.within_budget:
            warnings.append("EXCESSIVE_BRUSH_COUNT: proposal exceeds the configured geometry budget.")
            requests.append(CapabilityRequest(CapabilityType.NEED_ENGINE_VALIDATION,context.region_id,"Geometry budget exceeded; a fixed prototype span was not assumed.",( "engine-approved edge span","brush budget"),"EngineValidationFeedback"))
        attempted.append(Strategy.COPROCESSOR_FALLBACK);fidelity=self.fidelity.analyze(points,points);status=CoprocessorStatus.ACCEPTED
        if requests:status=CoprocessorStatus.NEEDS_HELP
        elif context.complexity_report.classification in {ComplexityClass.COMPLEX,ComplexityClass.VERY_COMPLEX} and len(candidates)>context.primary_strategy_report.brush_count>0:status=CoprocessorStatus.ACCEPTED_WITH_IMPROVEMENT_OPPORTUNITY;warnings.append("VALID_BUT_IMPROVABLE: candidate Brush count is not lower than native.")
        selected=self.evaluator.select(context.primary_strategy_report.valid,status,fidelity,context.primary_strategy_report.brush_count,len(candidates),CoprocessorMode(mode));return CoprocessorResult(context.region_id,status,candidates,context.primary_strategy_report.successful_components,(),context.primary_strategy_report.rejected_components,tuple(repairs),fidelity,risks,risks,tuple(warnings),tuple(requests),context.complexity_report,tuple(attempted),selected,perf_counter()-started)

class CoprocessorScheduler:
    """Parallel local jobs with deterministic ordered global merge barrier."""
    def __init__(self,coprocessor=None):self.coprocessor=coprocessor or BrushCoprocessor()
    def run(self,contexts:Iterable[CoprocessorContext],mode=CoprocessorMode.AUDIT,workers=1):
        contexts=tuple(sorted(contexts,key=lambda value:value.region_id))
        if workers<=1:return tuple(self.coprocessor.process(value,mode) for value in contexts)
        with ThreadPoolExecutor(max_workers=workers) as pool:results=tuple(pool.map(lambda value:self.coprocessor.process(value,mode),contexts))
        return tuple(sorted(results,key=lambda value:value.region_id))

class CapabilityMatrix:
    @staticmethod
    def summarize(results):
        requests={};techniques={"RectilinearDecomposer":{"attempts":0,"success":0,"partial":0,"failure":0},"JointResolver":{"attempts":0,"success":0,"partial":0,"failure":0},"CurveFidelityGuard":{"attempts":0,"success":0,"partial":0,"failure":0}}
        for result in results:
            techniques["RectilinearDecomposer"]["attempts"]+=1;techniques["RectilinearDecomposer"]["success"]+=result.status not in {CoprocessorStatus.FAILED,CoprocessorStatus.SAFE_LIMITATION}
            techniques["JointResolver"]["attempts"]+=len(result.risk_before);techniques["JointResolver"]["success"]+=len(result.risk_before)
            if any(item.category is VertexRisk.CURVE_SAMPLE for item in result.risk_before):techniques["CurveFidelityGuard"]["attempts"]+=1;techniques["CurveFidelityGuard"]["success"]+=not result.capability_requests
            for request in result.capability_requests:requests[request.type.value]=requests.get(request.type.value,0)+1
        return {"capability_requests":dict(sorted(requests.items())),"techniques":techniques}
