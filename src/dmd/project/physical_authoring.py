"""M14.16 local Physical World authoring, box CSG, lights and visportals."""
from __future__ import annotations
from dataclasses import dataclass,field
from enum import Enum
from itertools import combinations
from math import floor,isfinite,sqrt
from typing import Any

from dmd.core.geometry import Brush,Plane,SurfaceState,create_box_brush
from dmd.project.model import PhysicalObject,new_id
from dmd.project.physical_editing import PlaneSolidService,PhysicalSafetyStatus

TECHNICAL_KEY="org.doom-map-designer.technical-entities-v1"
Bounds=tuple[float,float,float,float,float,float]

@dataclass(frozen=True)
class ClipPlane:
    point:tuple[float,float,float]
    normal:tuple[float,float,float]
    def equation(self):
        if len(self.point)!=3 or len(self.normal)!=3 or not all(isfinite(value) for value in (*self.point,*self.normal)):raise ValueError("CLIP_INVALID_PLANE")
        length=sqrt(sum(value*value for value in self.normal))
        if length<=1e-9:raise ValueError("CLIP_INVALID_PLANE")
        normal=tuple(value/length for value in self.normal);return Plane(*normal,-sum(normal[index]*self.point[index] for index in range(3)))

class CSGOperation(str,Enum):SUBTRACT="SUBTRACT";INTERSECT="INTERSECT";MERGE="MERGE";SHELL="SHELL";CLIP="CLIP";SPLIT="SPLIT"
class AuthoringStatus(str,Enum):ACCEPTED="ACCEPTED";EMPTY="EMPTY";REJECTED="REJECTED";WARNING="WARNING"
@dataclass(frozen=True)
class AuthoringDiagnostic:code:str;message:str;severity:str="ERROR"
@dataclass(frozen=True)
class BrushAuthoringProposal:
    operation:str;status:AuthoringStatus;brushes:tuple[Brush,...];source_ids:tuple[str,...]=();diagnostics:tuple[AuthoringDiagnostic,...]=();metadata:dict[str,Any]=field(default_factory=dict)
    @property
    def can_commit(self):return self.status in {AuthoringStatus.ACCEPTED,AuthoringStatus.WARNING} and bool(self.brushes)

def _bounds(brush):
    report=PlaneSolidService().analyze(brush)
    if report.status is PhysicalSafetyStatus.BLOCKED:raise ValueError(report.code)
    return report.metrics.bounds
def _volume(value):return max(0,value[3]-value[0])*max(0,value[4]-value[1])*max(0,value[5]-value[2])
def _intersection(a,b):
    value=(max(a[0],b[0]),max(a[1],b[1]),max(a[2],b[2]),min(a[3],b[3]),min(a[4],b[4]),min(a[5],b[5]));return value if _volume(value)>1e-6 else None
def _brush(value,material):return create_box_brush(*value,material)
def _surface_for_plane(plane,sources,fallback):
    for source in sources:
        for index,candidate in enumerate(source.planes):
            if all(abs(a-b)<=1e-7 for a,b in zip((plane.a,plane.b,plane.c,plane.d),(candidate.a,candidate.b,candidate.c,candidate.d))):return source.surfaces[index]
    return fallback
def _materialized_box(value,sources,new_surface):
    brush=_brush(value,new_surface.material);brush.surfaces=[_surface_for_plane(plane,sources,new_surface) for plane in brush.planes];brush.material=brush.surfaces[0].material;return brush
def _plane_intersection(first,second,third):
    determinant=first.a*(second.b*third.c-second.c*third.b)-first.b*(second.a*third.c-second.c*third.a)+first.c*(second.a*third.b-second.b*third.a)
    if abs(determinant)<=1e-9:return None
    rhs=(-first.d,-second.d,-third.d)
    x=(rhs[0]*(second.b*third.c-second.c*third.b)-first.b*(rhs[1]*third.c-second.c*rhs[2])+first.c*(rhs[1]*third.b-second.b*rhs[2]))/determinant
    y=(first.a*(rhs[1]*third.c-second.c*rhs[2])-rhs[0]*(second.a*third.c-second.c*third.a)+first.c*(second.a*rhs[2]-rhs[1]*third.a))/determinant
    z=(first.a*(second.b*rhs[2]-rhs[1]*third.b)-first.b*(second.a*rhs[2]-rhs[1]*third.a)+rhs[0]*(second.a*third.b-second.b*third.a))/determinant
    return x,y,z

class BrushAuthoringService:
    def create(self,start,end,base_z,height,grid=16,material="_emptyname",snap=True):
        if grid<=0 or height<=0 or not all(isfinite(v) for v in (*start,*end,base_z,height)):return BrushAuthoringProposal("CREATE",AuthoringStatus.REJECTED,(),diagnostics=(AuthoringDiagnostic("INVALID_CREATION_INTERVAL","Creation dimensions and Z interval must be finite and positive."),))
        quantize=lambda v:floor(v/grid+.5)*grid if snap else float(v);x0,x1=sorted((quantize(start[0]),quantize(end[0])));y0,y1=sorted((quantize(start[1]),quantize(end[1])));z0,z1=base_z,base_z+height
        if x1<=x0 or y1<=y0:return BrushAuthoringProposal("CREATE",AuthoringStatus.EMPTY,(),diagnostics=(AuthoringDiagnostic("ZERO_DRAG","Zero-area drag creates no Brush.","INFO"),))
        brush=_brush((x0,y0,z0,x1,y1,z1),material);dims=(x1-x0,y1-y0,height);tiny=min(dims)<grid
        return BrushAuthoringProposal("CREATE",AuthoringStatus.WARNING if tiny else AuthoringStatus.ACCEPTED,(brush,),diagnostics=(AuthoringDiagnostic("TINY_BRUSH",f"Dimensions {dims}; grid {grid}.","WARNING"),) if tiny else (),metadata={"bounds":(x0,y0,z0,x1,y1,z1),"dimensions":dims,"grid":grid})
    def physical_object(self,proposal,name="Manual Brush",physical_id=None,provenance="MANUAL_PHYSICAL"):
        if not proposal.can_commit:raise ValueError("AUTHORING_PROPOSAL_NOT_COMMITTABLE")
        physical_id=physical_id or new_id("physical");roles=proposal.metadata.get("brush_roles",[proposal.operation]*len(proposal.brushes));return PhysicalObject(physical_id,name,"BRUSH_GROUP",proposal.brushes,properties={"provenance":provenance,"physical_override_state":"MANUALLY_ADDED","brush_ids":[f"brush:{physical_id}:{i}" for i in range(len(proposal.brushes))],"brush_roles":list(roles),"internal_edit_locked":False,"m14_16":{"operation":proposal.operation,"source_ids":list(proposal.source_ids),**proposal.metadata}})

class PhysicalCSGService:
    """Deterministic convex CSG; AABBs are broad-phase rejection only."""
    def subtract(self,target,cutter):
        a,b=_bounds(target),_bounds(cutter);hit=_intersection(a,b)
        if hit is None:return BrushAuthoringProposal(CSGOperation.SUBTRACT.value,AuthoringStatus.ACCEPTED,(target,),metadata={"m14_15_services":["BrushCandidate validation"]})
        exact=self._solid_from_planes([*target.planes,*cutter.planes],[*target.surfaces,*cutter.surfaces],target.material)
        if exact is None:return BrushAuthoringProposal(CSGOperation.SUBTRACT.value,AuthoringStatus.ACCEPTED,(target,),metadata={"exact_intersection":False,"aabb_overlap":True})
        remaining=target;fragments=[]
        for index,plane in enumerate(cutter.planes):
            surface=cutter.surfaces[index] if index<len(cutter.surfaces) else SurfaceState(material=cutter.material,provenance="CSG_CUT_FACE")
            outside,inside=self._split_equation_parts(remaining,plane,surface)
            if outside is not None:fragments.append(outside)
            if inside is None:
                # This cutter half-space misses the remainder, so there is no
                # true solid intersection despite the broad-phase AABB hit.
                remaining=None;break
            remaining=inside
        if remaining is target:return BrushAuthoringProposal(CSGOperation.SUBTRACT.value,AuthoringStatus.ACCEPTED,(target,))
        if not fragments:return BrushAuthoringProposal(CSGOperation.SUBTRACT.value,AuthoringStatus.EMPTY,(),diagnostics=(AuthoringDiagnostic("CSG_TARGET_REMOVED","Cutter completely removes target.","INFO"),))
        return self._brush_result(CSGOperation.SUBTRACT,fragments,{"removed_volume":_volume(hit),"exact_halfspace_csg":True,"material_policy":"surviving target faces preserved; new cut faces inherit cutter","m14_15_services":["BrushCandidate validation","complexity/fidelity policy"]})
    def intersect(self,first,second):
        hit=_intersection(_bounds(first),_bounds(second))
        if hit is None:return BrushAuthoringProposal(CSGOperation.INTERSECT.value,AuthoringStatus.EMPTY,(),diagnostics=(AuthoringDiagnostic("CSG_EMPTY_INTERSECTION","Brushes do not overlap.","INFO"),))
        planes=[*first.planes,*second.planes];surfaces=[*first.surfaces,*second.surfaces]
        candidate=self._solid_from_planes(planes,surfaces,first.material)
        if candidate is None:return BrushAuthoringProposal(CSGOperation.INTERSECT.value,AuthoringStatus.EMPTY,(),diagnostics=(AuthoringDiagnostic("CSG_EMPTY_INTERSECTION","AABBs overlap but convex solids do not.","INFO"),),metadata={"aabb_overlap":True,"exact_intersection":False})
        return self._brush_result(CSGOperation.INTERSECT,(candidate,),{"exact_halfspace_csg":True,"material_policy":"matching source faces preserved"})
    def merge(self,first,second):
        a,b=_bounds(first),_bounds(second);union=(min(a[0],b[0]),min(a[1],b[1]),min(a[2],b[2]),max(a[3],b[3]),max(a[4],b[4]),max(a[5],b[5]));overlap=_intersection(a,b);expected=_volume(a)+_volume(b)-(_volume(overlap) if overlap else 0)
        if abs(_volume(union)-expected)>1e-6:return BrushAuthoringProposal(CSGOperation.MERGE.value,AuthoringStatus.REJECTED,(),diagnostics=(AuthoringDiagnostic("CSG_NON_CONVEX_UNION","Selection cannot become one convex Brush."),))
        return self._result(CSGOperation.MERGE,(union,),first.material,{"material_policy":"matching source faces preserved; new faces inherit first"},(first,second),first.surfaces[0])
    def shell(self,solid,thickness):
        x0,y0,z0,x1,y1,z1=_bounds(solid)
        if thickness<=0 or min(x1-x0,y1-y0,z1-z0)<=2*thickness:return BrushAuthoringProposal(CSGOperation.SHELL.value,AuthoringStatus.REJECTED,(),diagnostics=(AuthoringDiagnostic("CSG_SHELL_COLLAPSES_INTERIOR","Thickness consumes the interior."),))
        t=thickness;boxes=((x0,y0,z0,x1,y1,z0+t),(x0,y0,z1-t,x1,y1,z1),(x0,y0,z0+t,x0+t,y1,z1-t),(x1-t,y0,z0+t,x1,y1,z1-t),(x0+t,y0,z0+t,x1-t,y0+t,z1-t),(x0+t,y1-t,z0+t,x1-t,y1,z1-t));return self._result(CSGOperation.SHELL,boxes,solid.material,{"thickness":t,"brush_roles":["FLOOR","CEILING","WALL_1","WALL_2","WALL_3","WALL_4"],"construction":"HOLLOW","component_editing":"INDEPENDENT_PHYSICAL","material_policy":"outer faces preserved; inner/edge faces inherit source","m14_15_services":["Rectilinear decomposition","BrushCandidate validation"]},(solid,),solid.surfaces[0])
    def split(self,solid,axis,coordinate):
        vectors={"x":(1,0,0),"y":(0,1,0),"z":(0,0,1)}
        if axis not in vectors:raise ValueError("CSG_AXIS_INVALID")
        point=[0.0,0.0,0.0];point["xyz".index(axis)]=float(coordinate);return self.split_plane(solid,ClipPlane(tuple(point),vectors[axis]))
    def clip(self,solid,axis,coordinate,keep="LOW"):
        vectors={"x":(1,0,0),"y":(0,1,0),"z":(0,0,1)}
        if axis not in vectors:raise ValueError("CSG_AXIS_INVALID")
        point=[0.0,0.0,0.0];point["xyz".index(axis)]=float(coordinate);mode="KEEP_BACK" if keep=="LOW" else "KEEP_FRONT";return self.clip_plane(solid,ClipPlane(tuple(point),vectors[axis]),mode)
    def split_plane(self,solid,clip_plane):
        parts=self._clip_plane_parts(solid,clip_plane)
        if not all(parts):return BrushAuthoringProposal(CSGOperation.SPLIT.value,AuthoringStatus.REJECTED,(),diagnostics=(AuthoringDiagnostic("SPLIT_INVALID_RESULT","ClipPlane must cross the Brush interior."),))
        return BrushAuthoringProposal(CSGOperation.SPLIT.value,AuthoringStatus.ACCEPTED,parts,metadata={"clip_plane":clip_plane,"material_policy":"inherited faces preserved; cap inherits source face material"})
    def clip_plane(self,solid,clip_plane,keep="KEEP_FRONT"):
        if keep not in {"KEEP_FRONT","KEEP_BACK","KEEP_BOTH"}:raise ValueError("CLIP_KEEP_MODE_INVALID")
        front,back=self._clip_plane_parts(solid,clip_plane);values=(front,back) if keep=="KEEP_BOTH" else (front,) if keep=="KEEP_FRONT" else (back,)
        if any(value is None for value in values):return BrushAuthoringProposal(CSGOperation.CLIP.value,AuthoringStatus.REJECTED,(),diagnostics=(AuthoringDiagnostic("CLIP_EMPTY_FRONT" if keep=="KEEP_FRONT" else "CLIP_EMPTY_BACK" if keep=="KEEP_BACK" else "SPLIT_INVALID_RESULT","Selected ClipPlane side has no valid volume."),))
        return BrushAuthoringProposal(CSGOperation.CLIP.value,AuthoringStatus.ACCEPTED,tuple(values),metadata={"clip_plane":clip_plane,"keep":keep,"material_policy":"inherited faces preserved; cap inherits source face material"})
    @staticmethod
    def _clip_plane_parts(solid,clip_plane):
        plane=clip_plane.equation();surface=solid.surfaces[0] if solid.surfaces else SurfaceState(material=solid.material,provenance="CLIP_CAP")
        return PhysicalCSGService._split_equation_parts(solid,plane,surface)
    @staticmethod
    def _split_equation_parts(solid,plane,surface):
        values=[]
        for cap in (Plane(-plane.a,-plane.b,-plane.c,-plane.d),plane):
            values.append(PhysicalCSGService._solid_from_planes([*solid.planes,cap],[*solid.surfaces,surface],solid.material))
        return tuple(values)
    @staticmethod
    def _solid_from_planes(planes,surfaces,material):
        vertices=[]
        for indices in combinations(range(len(planes)),3):
            point=_plane_intersection(*(planes[index] for index in indices))
            if point is not None and all(item.a*point[0]+item.b*point[1]+item.c*point[2]+item.d<=1e-6 for item in planes) and not any(sum((point[i]-other[i])**2 for i in range(3))<=1e-12 for other in vertices):vertices.append(point)
        active=[index for index,item in enumerate(planes) if sum(abs(item.a*point[0]+item.b*point[1]+item.c*point[2]+item.d)<=1e-5 for point in vertices)>=3]
        if len(vertices)<4 or len(active)<4:return None
        candidate=Brush([planes[index] for index in active],material,[surfaces[index] for index in active])
        try:return PlaneSolidService()._validated(candidate)
        except ValueError:return None
    @staticmethod
    def _brush_result(operation,brushes,metadata=None):
        values=tuple(brushes)
        if not values or any(PlaneSolidService().analyze(value).status is PhysicalSafetyStatus.BLOCKED for value in values):return BrushAuthoringProposal(operation.value if isinstance(operation,Enum) else str(operation),AuthoringStatus.REJECTED,(),diagnostics=(AuthoringDiagnostic("CSG_INVALID_RESULT","Result failed Brush Safety."),))
        name=operation.value if isinstance(operation,Enum) else str(operation)
        return BrushAuthoringProposal(name,AuthoringStatus.ACCEPTED,values,metadata=metadata or {})
    def extrude_face(self,solid,face_index,distance):
        if not isfinite(distance) or distance<=0:raise ValueError("EXTRUSION_DISTANCE_INVALID")
        report=PlaneSolidService().analyze(solid)
        if report.metrics is None or not 0<=face_index<len(solid.planes):raise ValueError("EXTRUSION_FACE_INVALID")
        face=solid.planes[face_index];length=sqrt(face.a**2+face.b**2+face.c**2)
        n=(face.a/length,face.b/length,face.c/length);d=face.d/length
        vertices=tuple(p for p in report.metrics.vertices if abs(sum(n[i]*p[i] for i in range(3))+d)<1e-5)
        if len(vertices)<3:raise ValueError("EXTRUSION_FACE_INVALID")
        # Project adjacent half-spaces onto the face plane. Their intersection
        # is the real face contour, swept along its unit normal.
        planes=[Plane(*(-v for v in n),-d),Plane(*n,d-distance)]
        for index,side in enumerate(solid.planes):
            if index==face_index:continue
            m=(side.a,side.b,side.c);dot=sum(m[i]*n[i] for i in range(3));t=tuple(m[i]-dot*n[i] for i in range(3));size=sqrt(sum(v*v for v in t))
            if size<1e-9:continue
            planes.append(Plane(*(v/size for v in t),(side.d-dot*d)/size))
        surface=solid.surfaces[face_index];candidate=self._solid_from_planes(planes,[surface]*len(planes),surface.material)
        if candidate is None:raise ValueError("EXTRUSION_UNSAFE_RESULT")
        return self._brush_result("EXTRUDE_FACE",(candidate,),{"face_index":face_index,"shared_boundary":"EXACT","normal":n})
    @staticmethod
    def _result(operation,boxes,material,metadata=None,sources=(),new_surface=None):
        fallback=new_surface or SurfaceState(material=material,provenance="CSG_NEW_FACE")
        brushes=tuple(_materialized_box(tuple(value),sources,fallback) for value in boxes)
        if any(PlaneSolidService().analyze(value).status is PhysicalSafetyStatus.BLOCKED for value in brushes):return BrushAuthoringProposal(str(operation),AuthoringStatus.REJECTED,(),diagnostics=(AuthoringDiagnostic("CSG_INVALID_RESULT","Result failed Brush Safety."),))
        name=operation.value if isinstance(operation,Enum) else str(operation);return BrushAuthoringProposal(name,AuthoringStatus.ACCEPTED,brushes,metadata=metadata or {})

class TechnicalEntityService:
    def all(self,project):return project.physical_world.extensions.setdefault(TECHNICAL_KEY,[])
    def unique_name(self,project,prefix):
        names={item.get("name") for item in self.all(project)};index=1
        while f"{prefix}_{index:03d}" in names:index+=1
        return f"{prefix}_{index:03d}"
    def point_light(self,project,origin,radius=(300,300,300),color=(1,1,1),name=None):
        if not all(isfinite(v) for v in (*origin,*radius,*color)) or min(radius)<=0:raise ValueError("LIGHT_INVALID")
        return {"id":new_id("technical"),"kind":"LIGHT","classname":"light","light_type":"POINT","name":name or self.unique_name(project,"light"),"origin":list(origin),"light_radius":list(radius),"_color":list(color),"texture":"","provenance":"TECHNICAL"}
    def projected_light(self,project,origin,target=(0,0,-256),right=(128,0,0),up=(0,128,0),start=(0,0,0),end=(0,0,-256),name=None):
        if not all(isfinite(v) for seq in (origin,target,right,up,start,end) for v in seq):raise ValueError("PROJECTED_LIGHT_INVALID")
        return {"id":new_id("technical"),"kind":"LIGHT","classname":"light","light_type":"PROJECTED","name":name or self.unique_name(project,"light"),"origin":list(origin),"light_target":list(target),"light_right":list(right),"light_up":list(up),"light_start":list(start),"light_end":list(end),"provenance":"TECHNICAL"}
    def player_spawn(self,project,origin,angle=0,name=None):
        if len(origin)!=3 or not all(isfinite(v) for v in (*origin,angle)):raise ValueError("PLAYER_SPAWN_INVALID_ORIGIN")
        return {"id":new_id("technical"),"kind":"PLAYER_SPAWN","classname":"info_player_start","name":name or self.unique_name(project,"info_player_start"),"origin":list(origin),"angle":float(angle),"reference_bounds":[-16,-16,0,16,16,74],"provenance":"TECHNICAL"}
    def visportal(self,project,bounds,physical_id,name=None,source_opening_id=None):
        if len(bounds)!=6 or not all(isfinite(v) for v in bounds):raise ValueError("VISPORTAL_INVALID_PLANE")
        return {"id":new_id("technical"),"kind":"VISPORTAL","classname":"dmd_visportal_authoring","name":name or self.unique_name(project,"visportal"),"origin":[(bounds[0]+bounds[3])/2,(bounds[1]+bounds[4])/2,(bounds[2]+bounds[5])/2],"bounds":list(bounds),"owned_physical_ids":[physical_id],"source_opening_id":source_opening_id,"provenance":"TECHNICAL"}

@dataclass(frozen=True)
class PortalSealReport:
    left:str;right:str;top:str;bottom:str;overall:str
    diagnostics:tuple[AuthoringDiagnostic,...]=()
    @property
    def valid(self):return self.overall=="VALID"

class PortalSealValidator:
    """Conservative four-edge seal check against authoritative structural Brushes."""
    def validate(self,project,bounds,thin_axis=None,grid=8):
        if len(bounds)!=6 or not all(isfinite(value) for value in bounds):return PortalSealReport("UNSEALED","UNSEALED","UNSEALED","UNSEALED","INVALID",(AuthoringDiagnostic("VISPORTAL_INVALID_BOUNDS","Portal bounds are invalid."),))
        dims=[bounds[i+3]-bounds[i] for i in range(3)];thin_axis=min(range(3),key=lambda index:dims[index]) if thin_axis is None else int(thin_axis)
        if any(value<=0 for value in dims) or thin_axis not in range(3):return PortalSealReport("UNSEALED","UNSEALED","UNSEALED","UNSEALED","INVALID",(AuthoringDiagnostic("VISPORTAL_NOT_PLANAR","Portal must be a positive planar volume."),))
        plane_axes=tuple(index for index in range(3) if index!=thin_axis);u_axis,v_axis=plane_axes;structural=[]
        for obj in project.physical_world.objects:
            if obj.properties.get("technical_owner_id") or obj.properties.get("decorative") or obj.properties.get("non_structural"):continue
            for brush in obj.brushes:
                report=PlaneSolidService().analyze(brush)
                if report.status is PhysicalSafetyStatus.SAFE:structural.append(brush)
        def sealed(side):
            # The exported portal is the negative face of the thin axis.
            # Clip its actual perimeter against convex world planes, never AABBs
            # or a band that could jump across an air gap beside the portal.
            edge_axis,span_axis=(u_axis,v_axis) if side in {"LEFT","RIGHT"} else (v_axis,u_axis)
            start=list(bounds[:3]);end=list(bounds[:3])
            start[edge_axis]=end[edge_axis]=bounds[edge_axis+(3 if side in {"RIGHT","TOP"} else 0)]
            end[span_axis]=bounds[span_axis+3]
            intervals=[]
            for brush in structural:
                interval=self._edge_interval(brush,start,end)
                if interval is not None:intervals.append(interval)
            cursor=0.0
            for low,high in sorted(intervals):
                if low>cursor+1e-8:return False
                cursor=max(cursor,high)
                if cursor>=1.0-1e-8:return True
            return False
        states={name:("SEALED" if sealed(name) else "UNSEALED") for name in ("LEFT","RIGHT","TOP","BOTTOM")};diagnostics=tuple(AuthoringDiagnostic(f"VISPORTAL_{name}_UNSEALED",f"{name.title()} perimeter is not backed by structural world geometry.") for name,value in states.items() if value=="UNSEALED");overall="VALID" if not diagnostics else "UNSEALED"
        return PortalSealReport(states["LEFT"],states["RIGHT"],states["TOP"],states["BOTTOM"],overall,diagnostics)

    @staticmethod
    def _edge_interval(brush,start,end):
        low,high=0.0,1.0
        direction=tuple(end[i]-start[i] for i in range(3))
        for plane in brush.planes:
            normal=(plane.a,plane.b,plane.c);value=sum(normal[i]*start[i] for i in range(3))+plane.d;slope=sum(normal[i]*direction[i] for i in range(3))
            if abs(slope)<1e-12:
                if value>1e-7:return None
            elif slope>0:high=min(high,-value/slope)
            else:low=max(low,-value/slope)
            if low>high:return None
        return (low,high) if high-low>1e-10 else None

class VisportalValidator:
    MATERIAL="textures/editor/visportal"
    def validate(self,bounds,grid=8,opening=None,project=None,advanced=False):
        if len(bounds)!=6 or not all(isfinite(v) for v in bounds):return (AuthoringDiagnostic("VISPORTAL_NOT_PLANAR","Portal bounds are invalid."),)
        dims=[bounds[3+i]-bounds[i] for i in range(3)];thin=[i for i,value in enumerate(dims) if 0<value<=grid]
        diagnostics=[]
        if any(value<=0 for value in dims):diagnostics.append(AuthoringDiagnostic("VISPORTAL_ZERO_AREA","Portal dimensions must be positive."))
        if len(thin)!=1:diagnostics.append(AuthoringDiagnostic("VISPORTAL_NOT_PLANAR","Portal must have one thin axis."))
        if any(abs(value/grid-round(value/grid))>1e-7 for value in bounds):diagnostics.append(AuthoringDiagnostic("VISPORTAL_OFF_GRID","Portal is not aligned to the active grid.","WARNING"))
        if opening:
            base=tuple(opening.get("bounds",()))
            if len(base)!=6:diagnostics.append(AuthoringDiagnostic("VISPORTAL_OPENING_BOUNDS_MISSING","Resolved Opening has no physical bounds."))
            else:
                base_dims=[base[i+3]-base[i] for i in range(3)];opening_axis={"x":0,"y":1}.get(str(opening.get("contact_axis","")).lower(),min(range(3),key=lambda index:base_dims[index]))
                if any(bounds[i]>base[i]+1e-7 or bounds[i+3]<base[i+3]-1e-7 for i in range(3) if i!=opening_axis):diagnostics.append(AuthoringDiagnostic("VISPORTAL_NOT_COVERING_OPENING","Portal must cover the complete structural opening perimeter."))
            if project:
                objects={value.id:value for value in project.semantic_world.objects};kinds={str(objects[value].kind).upper() for value in (opening.get("source_semantic_id"),opening.get("target_semantic_id")) if value in objects}
                if not advanced and kinds!={"ROOM","CORRIDOR"}:diagnostics.append(AuthoringDiagnostic("VISPORTAL_PRESET_REQUIRES_ROOM_CORRIDOR","Preset requires one Room and one Corridor."))
                if advanced and (not kinds or not kinds<={"ROOM","CORRIDOR"}):diagnostics.append(AuthoringDiagnostic("VISPORTAL_ADVANCED_SEMANTIC_CONTEXT","Advanced uses geometric validation for this Brush connection.","WARNING"))
        if project:diagnostics.extend(self._portal_conflicts(project,bounds,grid))
        return tuple(diagnostics)
    @staticmethod
    def _portal_conflicts(project,bounds,grid,exclude_id=None):
        diagnostics=[]
        for entity in project.physical_world.extensions.get(TECHNICAL_KEY,()):
            if (exclude_id is not None and entity.get("id")==exclude_id) or entity.get("kind")!="VISPORTAL" or len(entity.get("bounds",()))!=6:continue
            other=entity["bounds"];overlap=[min(bounds[i+3],other[i+3])-max(bounds[i],other[i]) for i in range(3)]
            if all(value>1e-6 for value in overlap):diagnostics.append(AuthoringDiagnostic("VISPORTAL_INTERSECTS_EXISTING",f"Candidate intersects {entity.get('name','another Visportal')}."));continue
            distance=sqrt(sum(max(0,max(bounds[i],other[i])-min(bounds[i+3],other[i+3]))**2 for i in range(3)))
            if distance<=2*grid:diagnostics.append(AuthoringDiagnostic("VISPORTAL_NEARBY_REDUNDANT",f"Candidate is near {entity.get('name','another Visportal')}; verify it is meaningful.","WARNING"))
        return tuple(diagnostics)
    def fit_opening(self,project,opening,grid=8,advanced=False,overlap=None):
        base=tuple(opening.get("bounds",()))
        if len(base)!=6:return self.create(base,grid,opening,project,advanced)
        dims=[base[i+3]-base[i] for i in range(3)];thin_axis={"x":0,"y":1}.get(str(opening.get("contact_axis","")).lower(),min(range(3),key=lambda index:dims[index]));penetration=max(.25,min(2.0,float(grid)/8)) if overlap is None else float(overlap)
        if not isfinite(penetration) or penetration<=0 or penetration>max(8,float(grid)):return BrushAuthoringProposal("VISPORTAL",AuthoringStatus.REJECTED,(),diagnostics=(AuthoringDiagnostic("VISPORTAL_OVERLAP_INVALID","Structural overlap must be positive and conservative."),))
        fitted=list(base);plane_axes=tuple(index for index in range(3) if index!=thin_axis)
        for axis in plane_axes:fitted[axis]-=penetration;fitted[axis+3]+=penetration
        center=(base[thin_axis]+base[thin_axis+3])/2;depth=max(.25,min(1.0,float(grid)/16));fitted[thin_axis]=center-depth/2;fitted[thin_axis+3]=center+depth/2
        proposal=self.create(tuple(fitted),grid,opening,project,advanced);seal=PortalSealValidator().validate(project,tuple(fitted),thin_axis,grid);diagnostics=proposal.diagnostics+seal.diagnostics;status=AuthoringStatus.REJECTED if any(value.severity=="ERROR" for value in diagnostics) else AuthoringStatus.WARNING if diagnostics else AuthoringStatus.ACCEPTED
        return BrushAuthoringProposal("VISPORTAL",status,proposal.brushes if status is not AuthoringStatus.REJECTED else (),proposal.source_ids,diagnostics,{**proposal.metadata,"base_bounds":list(base),"fitted_bounds":list(fitted),"thin_axis":thin_axis,"structural_overlap":penetration,"seal":{"LEFT":seal.left,"RIGHT":seal.right,"TOP":seal.top,"BOTTOM":seal.bottom,"overall":seal.overall},"advanced":bool(advanced)})
    def create(self,bounds,grid=8,opening=None,project=None,advanced=False):
        diagnostics=self.validate(bounds,grid,opening,project,advanced)
        seal=None
        if project is not None and not opening and not any(value.severity=="ERROR" for value in diagnostics):
            seal=PortalSealValidator().validate(project,bounds,grid=grid);diagnostics+=seal.diagnostics
        if any(value.severity=="ERROR" for value in diagnostics):return BrushAuthoringProposal("VISPORTAL",AuthoringStatus.REJECTED,(),diagnostics=diagnostics)
        brush=create_box_brush(*bounds,"textures/common/caulk");dims=[bounds[3+i]-bounds[i] for i in range(3)];thin_axis=min(range(3),key=lambda index:dims[index]);portal_face={0:4,1:2,2:0}[thin_axis];brush.surfaces[portal_face]=SurfaceState(material=self.MATERIAL,provenance="TECHNICAL_VISPORTAL");brush.material=self.MATERIAL
        metadata={"technical_role":"VISPORTAL","portal_face":portal_face,"opening_id":opening.get("id") if opening else None,"fitted_bounds":list(bounds),"thin_axis":thin_axis,"advanced":advanced,"structural_overlap":0}
        if seal:metadata["seal"]={"LEFT":seal.left,"RIGHT":seal.right,"TOP":seal.top,"BOTTOM":seal.bottom,"overall":seal.overall}
        return BrushAuthoringProposal("VISPORTAL",AuthoringStatus.WARNING if diagnostics else AuthoringStatus.ACCEPTED,(brush,),diagnostics=diagnostics,metadata=metadata)
