"""Reusable Smart Alignment candidate collection and dimension descriptions."""
from dataclasses import dataclass
from math import hypot

@dataclass(frozen=True)
class AlignmentGuide:
    axis:str;value:float;kind:str;moving_id:str;target_id:str
@dataclass(frozen=True)
class AlignmentResult:
    delta:tuple[float,float];guides:tuple[AlignmentGuide,...];distance_px:float

class AlignmentService:
    def __init__(self,tolerance_px=8):self.tolerance_px=float(tolerance_px)
    @staticmethod
    def bounds(points):
        xs=[p[0] for p in points];ys=[p[1] for p in points];return min(xs),min(ys),max(xs),max(ys)
    def find_candidates(self,moving,target,raw_delta,scene_to_screen=lambda value:value):
        mb=self.bounds(tuple((x+raw_delta[0],y+raw_delta[1]) for x,y in moving.footprint));tb=self.bounds(target.footprint);mx=(mb[0]+mb[2])/2;my=(mb[1]+mb[3])/2;tx=(tb[0]+tb[2])/2;ty=(tb[1]+tb[3])/2;values=[]
        for axis,a,b,kind in (("X",mx,tx,"CENTER_X"),("Y",my,ty,"CENTER_Y"),("X",mb[0],tb[0],"LEFT"),("X",mb[2],tb[2],"RIGHT"),("Y",mb[1],tb[1],"TOP"),("Y",mb[3],tb[3],"BOTTOM")):
            correction=(b-a,0) if axis=="X" else (0,b-a);origin=scene_to_screen((0,0));screen=scene_to_screen(correction);distance=hypot(screen[0]-origin[0],screen[1]-origin[1])
            if distance<=self.tolerance_px:values.append(AlignmentResult((raw_delta[0]+correction[0],raw_delta[1]+correction[1]),(AlignmentGuide(axis,b,kind,moving.id,target.id),),distance))
        return tuple(values)
    def resolve_snap(self,moving_objects,target_objects,raw_delta,scene_to_screen=lambda value:value,enabled=True):
        if not enabled:return None
        candidates=[value for moving in moving_objects for target in target_objects for value in self.find_candidates(moving,target,raw_delta,scene_to_screen)]
        if not candidates:return None
        # Combine independent X/Y winners to support center-on-center snapping.
        x=min((value for value in candidates if value.guides[0].axis=="X"),key=lambda value:(value.distance_px,value.guides[0].kind),default=None);y=min((value for value in candidates if value.guides[0].axis=="Y"),key=lambda value:(value.distance_px,value.guides[0].kind),default=None);dx=x.delta[0] if x else raw_delta[0];dy=y.delta[1] if y else raw_delta[1];guides=tuple(value.guides[0] for value in (x,y) if value);return AlignmentResult((dx,dy),guides,max((value.distance_px for value in (x,y) if value),default=0))
    collect_targets=lambda self,values,current_ids=():tuple(value for value in values if value.id not in set(current_ids))
    rank_candidates=lambda self,values:tuple(sorted(values,key=lambda value:value.distance_px))
    produce_guides=lambda self,result:result.guides if result else ()

class DimensionService:
    @staticmethod
    def semantic(obj):
        x0,y0,x1,y1=AlignmentService.bounds(obj.footprint);return {"width":x1-x0,"height":y1-y0,"label":"bounds" if len(obj.footprint)!=4 else "size","units":"u"}
    @staticmethod
    def brush(report):
        if not report.metrics:return None
        x0,y0,z0,x1,y1,z1=report.metrics.bounds;axis_aligned=all(sum(abs(value)>1e-7 for value in (p.a,p.b,p.c))==1 for p in report.metrics.planes) if hasattr(report.metrics,"planes") else False
        return {"width":x1-x0,"depth":y1-y0,"height":z1-z0,"label":"size" if axis_aligned else "world bounds","units":"u"}
