"""Rotation-invariant, dependency-free corridor footprint measurements."""
from dataclasses import dataclass
from math import hypot


@dataclass(frozen=True)
class CorridorGeometryMetrics:
    oriented_aspect_ratio:float
    perimeter_area_ratio:float
    reflex_vertices:int
    corridor_like:bool
    confidence:str|None


def analyze_corridor_geometry(footprint,straight_aspect_threshold=2.4,l_shape_ratio_threshold=28.0):
    points=[(vertex.x,vertex.y) for vertex in footprint.ordered_vertices];area=footprint.area
    if len(points)<3 or area<=0:return CorridorGeometryMetrics(0,0,0,False,None)
    perimeter=sum(hypot(b[0]-a[0],b[1]-a[1]) for a,b in zip(points,points[1:]+points[:1]));best=None
    for a,b in zip(points,points[1:]+points[:1]):
        dx,dy=b[0]-a[0],b[1]-a[1];length=hypot(dx,dy)
        if length<=1e-12:continue
        ux,uy=dx/length,dy/length;vx,vy=-uy,ux;along=[x*ux+y*uy for x,y in points];across=[x*vx+y*vy for x,y in points];width=max(along)-min(along);depth=max(across)-min(across)
        candidate=(width*depth,max(width,depth)/max(min(width,depth),1e-12))
        if best is None or candidate[0]<best[0]:best=candidate
    oriented_aspect=best[1] if best else 0;normalized=points if footprint.signed_area>0 else list(reversed(points));reflex=0
    for index,b in enumerate(normalized):
        a,c=normalized[index-1],normalized[(index+1)%len(normalized)];cross=(b[0]-a[0])*(c[1]-b[1])-(b[1]-a[1])*(c[0]-b[0]);reflex+=cross< -1e-8
    path_ratio=perimeter*perimeter/area;straight=footprint.is_convex and oriented_aspect>=straight_aspect_threshold;bent=not footprint.is_convex and reflex>=1 and path_ratio>=l_shape_ratio_threshold
    return CorridorGeometryMetrics(oriented_aspect,path_ratio,reflex,straight or bent,"HIGH" if straight else "MEDIUM" if bent else None)
