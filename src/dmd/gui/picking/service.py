"""Stable-ID layered picking for the SVG viewport."""
from dataclasses import dataclass
from math import hypot

PICK_TOLERANCE_PX=6.0
CYCLE_POSITION_TOLERANCE_PX=8.0

@dataclass(frozen=True)
class PickEntry:
    object_id:str
    points:tuple[tuple[float,float],...]
    render_order:int
    visible:bool=True
    selectable:bool=True

@dataclass(frozen=True)
class PickCandidate:
    object_id:str
    hit_kind:str
    render_order:int

def _inside(point,polygon):
    x,y=point;inside=False
    for a,b in zip(polygon,polygon[1:]+polygon[:1]):
        if (a[1]>y)!=(b[1]>y):
            crossing=(b[0]-a[0])*(y-a[1])/(b[1]-a[1])+a[0]
            if x<crossing:inside=not inside
    return inside

def _segment_distance(point,a,b):
    dx,dy=b[0]-a[0],b[1]-a[1];denominator=dx*dx+dy*dy
    if denominator<=1e-12:return hypot(point[0]-a[0],point[1]-a[1])
    ratio=max(0,min(1,((point[0]-a[0])*dx+(point[1]-a[1])*dy)/denominator));closest=(a[0]+ratio*dx,a[1]+ratio*dy);return hypot(point[0]-closest[0],point[1]-closest[1])

class LayeredPickingService:
    def __init__(self,tolerance_px=PICK_TOLERANCE_PX):self.tolerance_px=float(tolerance_px)
    def pick_stack(self,screen_point,entries,scene_to_screen):
        candidates=[]
        for entry in entries:
            if not entry.visible or not entry.selectable or len(entry.points)<3:continue
            polygon=tuple(scene_to_screen(point) for point in entry.points);interior=_inside(screen_point,polygon);boundary=min(_segment_distance(screen_point,a,b) for a,b in zip(polygon,polygon[1:]+polygon[:1]))<=self.tolerance_px
            if interior or boundary:candidates.append(PickCandidate(entry.object_id,"INTERIOR" if interior else "BOUNDARY",entry.render_order))
        return tuple(sorted(candidates,key=lambda value:(0 if value.hit_kind=="INTERIOR" else 1,-value.render_order,value.object_id)))
    def pick_best(self,screen_point,entries,scene_to_screen):
        stack=self.pick_stack(screen_point,entries,scene_to_screen);return stack[0] if stack else None
