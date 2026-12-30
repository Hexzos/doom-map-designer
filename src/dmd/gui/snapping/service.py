from enum import Enum
from dataclasses import dataclass
from math import floor,hypot

from PySide6.QtCore import QObject,Signal

GRID_VALUES=(256,128,64,32,16,8,4,2,1)


class GridService(QObject):
    changed=Signal(int);visibility_changed=Signal(bool)
    def __init__(self,value=16,parent=None):super().__init__(parent);self._value=16;self._visible=True;self.set_value(value)
    @property
    def value(self):return self._value
    @property
    def visible(self):return self._visible
    def set_visible(self,value):
        value=bool(value)
        if value!=self._visible:self._visible=value;self.visibility_changed.emit(value)
    @property
    def category(self):
        return "MACRO" if self._value>=64 else "STRUCTURAL" if self._value>=16 else "COMPLEX STRUCTURAL" if self._value==8 else "DETAIL" if self._value==4 else "FINE DETAIL"
    def set_value(self,value):
        if value not in GRID_VALUES:raise ValueError(f"Unsupported DMD grid: {value}")
        if value!=self._value:self._value=value;self.changed.emit(value)
    def quantize(self,value,spacing=None):
        """Quantize one world coordinate against the absolute zero lattice."""
        step=float(spacing or self._value)
        return floor(float(value)/step+.5)*step
    def visible_levels(self,zoom):
        """Return presentation levels without ever changing the active lattice.

        DoomEdit keeps the selected grid step stable while zooming.  A coarser
        major line may be drawn for orientation, but no finer grid may appear
        implicitly: Grid 16 remains Grid 16 at every zoom level.
        """
        active=self._value
        major=active*8
        return (major,active) if major!=active else (active,)


class SnapMode(str,Enum):
    GRID="GRID";VERTEX="VERTEX";EDGE="EDGE";MIDPOINT="MIDPOINT";INTERSECTION="INTERSECTION";ANGLE="ANGLE";CENTER="MIDPOINT";SURFACE="EDGE";GUIDE="GUIDE"

SNAP_TOLERANCE_PX=8.0
AUTOSNAP_TOLERANCE_PX=8.0
SNAP_PRIORITY={SnapMode.VERTEX:0,SnapMode.INTERSECTION:1,SnapMode.MIDPOINT:2,SnapMode.EDGE:3,SnapMode.GRID:4}

@dataclass(frozen=True)
class SnapCandidate:
    mode:SnapMode
    point:tuple[float,float]
    distance_px:float
    source_id:str|None=None
    segment:tuple[tuple[float,float],tuple[float,float]]|None=None

@dataclass(frozen=True)
class AutoSnapCandidate:
    kind:str
    delta:tuple[float,float]
    point:tuple[float,float]
    distance_px:float
    moving_id:str
    target_id:str


class SnapService(QObject):
    changed=Signal()
    def __init__(self,grid,parent=None):super().__init__(parent);self.grid=grid;self.enabled={SnapMode.GRID};self.autosnap_enabled=False;self.angle_increment=15.0;self.tolerance_px=SNAP_TOLERANCE_PX;self.last_observation={}
    def set_enabled(self,mode,enabled):
        mode=SnapMode(mode);self.enabled.add(mode) if enabled else self.enabled.discard(mode);self.changed.emit()
    def set_autosnap_enabled(self,enabled):self.autosnap_enabled=bool(enabled);self.changed.emit()
    def snap_value(self,value,spacing=None):
        return self.grid.quantize(value,spacing)
    def snap_point(self,x,y):return self.snap_value(x),self.snap_value(y)
    def snap_angle(self,value):return self.snap_value(value,self.angle_increment)
    def nearest_vertex(self,point,vertices,tolerance=8):
        candidates=sorted(vertices,key=lambda item:((item[0]-point[0])**2+(item[1]-point[1])**2,item))
        if not candidates:return None
        candidate=candidates[0]
        return candidate if (candidate[0]-point[0])**2+(candidate[1]-point[1])**2<=tolerance**2 else None
    @staticmethod
    def nearest_on_segment(point,start,end):
        dx,dy=end[0]-start[0],end[1]-start[1];denominator=dx*dx+dy*dy
        if denominator<=1e-12:return start
        ratio=max(0,min(1,((point[0]-start[0])*dx+(point[1]-start[1])*dy)/denominator));return start[0]+ratio*dx,start[1]+ratio*dy
    @staticmethod
    def segment_intersection(first,second):
        (a,b),(c,d)=first,second;rx,ry=b[0]-a[0],b[1]-a[1];sx,sy=d[0]-c[0],d[1]-c[1];denominator=rx*sy-ry*sx
        if abs(denominator)<=1e-12:return None
        qx,qy=c[0]-a[0],c[1]-a[1];t=(qx*sy-qy*sx)/denominator;u=(qx*ry-qy*rx)/denominator
        return (a[0]+t*rx,a[1]+t*ry) if 0<=t<=1 and 0<=u<=1 else None
    def resolve(self,point,objects,scene_to_screen,excluded_ids=(),bypass=False):
        if bypass:self.last_observation={"point":tuple(point),"bypass":True,"generated_snap_candidates":(),"winning_candidate":None};return None
        screen=scene_to_screen(point);excluded=set(excluded_ids);segments=[];candidates=[]
        for obj in objects:
            if obj.id in excluded or len(obj.footprint)<2:continue
            points=tuple(obj.footprint)
            for index,(start,end) in enumerate(zip(points,points[1:]+points[:1])):
                segments.append((obj.id,index,start,end));mid=((start[0]+end[0])/2,(start[1]+end[1])/2)
                if SnapMode.VERTEX in self.enabled:self._candidate(candidates,SnapMode.VERTEX,start,screen,scene_to_screen,obj.id)
                if SnapMode.MIDPOINT in self.enabled:self._candidate(candidates,SnapMode.MIDPOINT,mid,screen,scene_to_screen,obj.id,(start,end))
                if SnapMode.EDGE in self.enabled:self._candidate(candidates,SnapMode.EDGE,self.nearest_on_segment(point,start,end),screen,scene_to_screen,obj.id,(start,end))
        if SnapMode.INTERSECTION in self.enabled:
            for index,first in enumerate(segments):
                for second in segments[index+1:]:
                    if first[0]==second[0]:continue
                    value=self.segment_intersection((first[2],first[3]),(second[2],second[3]))
                    if value is not None:self._candidate(candidates,SnapMode.INTERSECTION,value,screen,scene_to_screen,f"{first[0]}|{second[0]}")
        if SnapMode.GRID in self.enabled:self._candidate(candidates,SnapMode.GRID,self.snap_point(*point),screen,scene_to_screen)
        eligible=[value for value in candidates if value.distance_px<=self.tolerance_px]
        records=tuple({"mode":value.mode.value,"point":value.point,"distance_px":value.distance_px,"source_id":value.source_id,"segment":value.segment} for value in candidates)
        if not eligible:self.last_observation={"point":tuple(point),"bypass":False,"enabled_modes":tuple(sorted(mode.value for mode in self.enabled)),"generated_snap_candidates":records,"winning_candidate":None};return None
        # Authored topology is authoritative.  Grid is a fallback and must
        # never quantize an already-valid vertex/edge/intersection target.
        geometry=[value for value in eligible if value.mode is not SnapMode.GRID]
        pool=geometry or eligible
        winner=min(pool,key=lambda value:(SNAP_PRIORITY[value.mode],value.distance_px,value.point,value.source_id or ""));self.last_observation={"point":tuple(point),"bypass":False,"enabled_modes":tuple(sorted(mode.value for mode in self.enabled)),"generated_snap_candidates":records,"winning_candidate":{"mode":winner.mode.value,"point":winner.point,"distance_px":winner.distance_px,"source_id":winner.source_id,"segment":winner.segment}};return winner
    @staticmethod
    def _candidate(output,mode,value,screen,scene_to_screen,source_id=None,segment=None):
        target=scene_to_screen(value);output.append(SnapCandidate(mode,value,hypot(target[0]-screen[0],target[1]-screen[1]),source_id,segment))

class AutoSnapService:
    def __init__(self,tolerance_px=AUTOSNAP_TOLERANCE_PX):self.tolerance_px=float(tolerance_px);self.last_observation={}
    @staticmethod
    def _features(objects):
        return tuple({"object_id":obj.id,"vertices":tuple(obj.footprint),"edges":tuple(zip(tuple(obj.footprint),tuple(obj.footprint)[1:]+tuple(obj.footprint)[:1]))} for obj in objects)
    @staticmethod
    def _candidate_record(value):
        return {"kind":value.kind,"moving_id":value.moving_id,"target_id":value.target_id,"delta":value.delta,"point":value.point,"distance_px":value.distance_px}
    def _observe(self,moving_objects,target_objects,raw_delta,source_anchor,source_id,modes,smart_guides,candidates,winner,bypass,enabled):
        self.last_observation={"raw_translation":tuple(raw_delta),"source_anchor":tuple(source_anchor) if source_anchor is not None else None,"source_id":source_id,"snap_modes":tuple(sorted(mode.value for mode in modes)),"smart_guides":bool(smart_guides),"bypass":bool(bypass),"enabled":bool(enabled),"authored_moving_features":self._features(moving_objects),"authored_target_features":self._features(target_objects),"generated_snap_candidates":tuple(self._candidate_record(value) for value in candidates),"winning_candidate":self._candidate_record(winner) if winner else None,"post_snap_correction":(winner.delta[0]-raw_delta[0],winner.delta[1]-raw_delta[1]) if winner else (0.0,0.0)}
        return winner
    def resolve(self,moving_objects,target_objects,raw_delta,scene_to_screen,bypass=False,enabled=True,source_anchor=None,source_id=None,previous=None,snap_modes=None,smart_guides=False):
        modes=set(snap_modes) if snap_modes is not None else {SnapMode.VERTEX,SnapMode.EDGE}
        candidates=[]
        if bypass or not enabled:return self._observe(moving_objects,target_objects,raw_delta,source_anchor,source_id,modes,smart_guides,candidates,None,bypass,enabled)
        # Object dragging is anchored to the feature captured at mouse-down.
        # The previous bbox/alignment pass and all-vertex search could select an
        # unrelated source feature, making a short drag look like a teleport.
        if source_anchor is not None:
            moved_point=(source_anchor[0]+raw_delta[0],source_anchor[1]+raw_delta[1]);moving_id=source_id or (moving_objects[0].id if moving_objects else "")
            for target in target_objects:
                if target.id==moving_id:continue
                points=tuple(target.footprint);edges=tuple(zip(points,points[1:]+points[:1]))
                if SnapMode.VERTEX in modes:
                    for target_point in points:self._add(candidates,"VERTEX_VERTEX",moving_id,target.id,raw_delta,(target_point[0]-moved_point[0],target_point[1]-moved_point[1]),target_point,scene_to_screen)
                if SnapMode.MIDPOINT in modes:
                    for start,end in edges:
                        midpoint=((start[0]+end[0])/2,(start[1]+end[1])/2);self._add(candidates,"VERTEX_MIDPOINT",moving_id,target.id,raw_delta,(midpoint[0]-moved_point[0],midpoint[1]-moved_point[1]),midpoint,scene_to_screen)
                if SnapMode.EDGE in modes:
                    for edge in edges:
                        nearest=SnapService.nearest_on_segment(moved_point,*edge)
                        if nearest not in edge:self._add(candidates,"VERTEX_EDGE",moving_id,target.id,raw_delta,(nearest[0]-moved_point[0],nearest[1]-moved_point[1]),nearest,scene_to_screen)
            if SnapMode.INTERSECTION in modes:
                segments=[(target.id,start,end) for target in target_objects for start,end in zip(tuple(target.footprint),tuple(target.footprint)[1:]+tuple(target.footprint)[:1])]
                for index,first in enumerate(segments):
                    for second in segments[index+1:]:
                        if first[0]==second[0]:continue
                        point=SnapService.segment_intersection((first[1],first[2]),(second[1],second[2]))
                        if point is not None:self._add(candidates,"VERTEX_INTERSECTION",moving_id,f"{first[0]}|{second[0]}",raw_delta,(point[0]-moved_point[0],point[1]-moved_point[1]),point,scene_to_screen)
            held=[value for value in candidates if previous is not None and value.kind==previous.kind and value.target_id==previous.target_id and value.point==previous.point and value.distance_px<=self.tolerance_px*1.5]
            eligible=held or [value for value in candidates if value.distance_px<=self.tolerance_px]
            priority={"VERTEX_VERTEX":0,"VERTEX_INTERSECTION":1,"VERTEX_MIDPOINT":2,"VERTEX_EDGE":3}
            winner=min(eligible,key=lambda value:(priority[value.kind],value.distance_px,value.target_id,value.point)) if eligible else None
            return self._observe(moving_objects,target_objects,raw_delta,source_anchor,source_id,modes,smart_guides,candidates,winner,bypass,enabled)
        for moving in moving_objects:
            moved=tuple((x+raw_delta[0],y+raw_delta[1]) for x,y in moving.footprint);moving_edges=tuple(zip(moved,moved[1:]+moved[:1]))
            for target in target_objects:
                if target.id==moving.id:continue
                target_points=tuple(target.footprint);target_edges=tuple(zip(target_points,target_points[1:]+target_points[:1]))
                for source_point in moved:
                    if SnapMode.VERTEX in modes:
                        for target_point in target_points:self._add(candidates,"VERTEX_VERTEX",moving.id,target.id,raw_delta,(target_point[0]-source_point[0],target_point[1]-source_point[1]),target_point,scene_to_screen)
                    if SnapMode.EDGE in modes:
                        for edge in target_edges:
                            nearest=SnapService.nearest_on_segment(source_point,*edge)
                            if nearest not in edge:self._add(candidates,"VERTEX_EDGE",moving.id,target.id,raw_delta,(nearest[0]-source_point[0],nearest[1]-source_point[1]),nearest,scene_to_screen)
                for source_edge in (moving_edges if smart_guides else ()):
                    sdx,sdy=source_edge[1][0]-source_edge[0][0],source_edge[1][1]-source_edge[0][1];sl=hypot(sdx,sdy)
                    if sl<=1e-9:continue
                    for target_edge in target_edges:
                        tdx,tdy=target_edge[1][0]-target_edge[0][0],target_edge[1][1]-target_edge[0][1];tl=hypot(tdx,tdy)
                        if tl<=1e-9 or abs(sdx*tdy-sdy*tdx)>1e-6*sl*tl:continue
                        normal=(-sdy/sl,sdx/sl);distance=(target_edge[0][0]-source_edge[0][0])*normal[0]+(target_edge[0][1]-source_edge[0][1])*normal[1];correction=(normal[0]*distance,normal[1]*distance);shifted=((source_edge[0][0]+correction[0],source_edge[0][1]+correction[1]),(source_edge[1][0]+correction[0],source_edge[1][1]+correction[1]));axis=0 if abs(sdx)>=abs(sdy) else 1;overlap=min(max(p[axis] for p in shifted),max(p[axis] for p in target_edge))-max(min(p[axis] for p in shifted),min(p[axis] for p in target_edge))
                        if overlap>1e-6:self._add(candidates,"EDGE_EDGE",moving.id,target.id,raw_delta,correction,shifted[0],scene_to_screen)
        eligible=[value for value in candidates if value.distance_px<=self.tolerance_px]
        priority={"VERTEX_VERTEX":0,"VERTEX_INTERSECTION":1,"VERTEX_MIDPOINT":2,"VERTEX_EDGE":3,"EDGE_EDGE":4}
        winner=min(eligible,key=lambda value:(priority[value.kind],value.distance_px,abs(value.delta[0]-raw_delta[0])+abs(value.delta[1]-raw_delta[1]),value.moving_id,value.target_id)) if eligible else None
        return self._observe(moving_objects,target_objects,raw_delta,source_anchor,source_id,modes,smart_guides,candidates,winner,bypass,enabled)
    @staticmethod
    def _add(output,kind,moving_id,target_id,raw_delta,correction,point,scene_to_screen):
        origin=scene_to_screen((0,0));screen=scene_to_screen(correction);distance=hypot(screen[0]-origin[0],screen[1]-origin[1]);output.append(AutoSnapCandidate(kind,(raw_delta[0]+correction[0],raw_delta[1]+correction[1]),point,distance,moving_id,target_id))
