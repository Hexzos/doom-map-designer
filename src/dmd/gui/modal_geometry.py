from dataclasses import dataclass,field
from enum import Enum

from dmd.project import PhysicalEditingService
from dmd.project.physical_authoring import ClipPlane,PhysicalCSGService


class ModalToolState(str,Enum):
    INACTIVE="INACTIVE";WAITING_POINT_A="WAITING_POINT_A";WAITING_POINT_B="WAITING_POINT_B";PREVIEW="PREVIEW";CONFIRMED="CONFIRMED";CANCELLED="CANCELLED"


@dataclass
class ClipOperation:
    brush_id:str
    view:str
    split:bool=False
    keep:str="KEEP_FRONT"
    state:ModalToolState=ModalToolState.WAITING_POINT_A
    points:list[tuple[float,float]]=field(default_factory=list)
    plane:ClipPlane|None=None
    front:object|None=None
    back:object|None=None
    def add_point(self,point,project):
        if self.state not in {ModalToolState.WAITING_POINT_A,ModalToolState.WAITING_POINT_B}:raise ValueError("CLIP_PLANE_ALREADY_COMPLETE")
        self.points.append(tuple(float(value) for value in point));self.state=ModalToolState.WAITING_POINT_B if len(self.points)==1 else ModalToolState.PREVIEW
        if self.state is ModalToolState.PREVIEW:self.plane=clip_plane_from_view(self.view,*self.points);self.update_preview(project)
    def update_preview(self,project):
        if self.plane is None:raise ValueError("CLIP_PLANE_INCOMPLETE")
        obj,index=PhysicalEditingService().find(project,self.brush_id);service=PhysicalCSGService();self.front=service.clip_plane(obj.brushes[index],self.plane,"KEEP_FRONT");self.back=service.clip_plane(obj.brushes[index],self.plane,"KEEP_BACK")
        if not self.front.can_commit and not self.back.can_commit:raise ValueError("CLIP_INVALID_PLANE")
    def proposal(self,project):
        if self.state is not ModalToolState.PREVIEW or self.plane is None:raise ValueError("CLIP_PLANE_INCOMPLETE")
        obj,index=PhysicalEditingService().find(project,self.brush_id);service=PhysicalCSGService();return service.split_plane(obj.brushes[index],self.plane) if self.split else service.clip_plane(obj.brushes[index],self.plane,self.keep)
    def cancel(self):self.state=ModalToolState.CANCELLED


@dataclass
class CSGOperandContext:
    target_id:str|None=None
    cutter_id:str|None=None
    def validate_subtract(self):
        if not self.target_id:raise ValueError("CSG_MISSING_TARGET")
        if not self.cutter_id:raise ValueError("CSG_MISSING_CUTTER")
        if self.target_id==self.cutter_id:raise ValueError("CSG_INCOMPATIBLE_OPERANDS")
    def swap(self):self.target_id,self.cutter_id=self.cutter_id,self.target_id


def clip_plane_from_view(view,a,b):
    view=str(getattr(view,"value",view)).upper()
    if view in {"FREE","PERSPECTIVE"}:raise ValueError("CLIP_REQUIRES_ORTHOGRAPHIC_VIEW")
    bases={
        "TOP":((1,0,0),(0,1,0),(0,0,1)),"BOTTOM":((1,0,0),(0,-1,0),(0,0,-1)),
        "FRONT":((1,0,0),(0,0,-1),(0,1,0)),"BACK":((-1,0,0),(0,0,-1),(0,-1,0)),
        "LEFT":((0,1,0),(0,0,-1),(-1,0,0)),"RIGHT":((0,-1,0),(0,0,-1),(1,0,0))}
    if view not in bases:raise ValueError("CLIP_REQUIRES_ORTHOGRAPHIC_VIEW")
    u,v,w=bases[view];start=tuple(a[0]*u[i]+a[1]*v[i] for i in range(3));end=tuple(b[0]*u[i]+b[1]*v[i] for i in range(3));line=tuple(end[i]-start[i] for i in range(3));normal=(line[1]*w[2]-line[2]*w[1],line[2]*w[0]-line[0]*w[2],line[0]*w[1]-line[1]*w[0]);return ClipPlane(start,normal)
