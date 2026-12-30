"""M15.2 editable technical entities and conservative Auto Light Set V1."""
from __future__ import annotations
from dataclasses import dataclass,field
from math import ceil,cos,isfinite,radians,sin,sqrt
from typing import Any
from dmd.project.model import new_id
from dmd.project.physical_authoring import TECHNICAL_KEY,TechnicalEntityService

@dataclass(frozen=True)
class LightPlacementProfile:
    target_radius:float=256.0;effective_coverage_ratio:float=.75
    minimum_overlap:float=32.0;target_overlap:float=64.0;maximum_overlap:float=160.0
    wall_clearance:float=32.0;ceiling_offset:float=32.0;maximum_lights:int=64
    light_preset:str="POINT_DEFAULT";intensity_policy:str="RADIUS_ONLY"
    def validate(self):
        values=(self.target_radius,self.effective_coverage_ratio,self.minimum_overlap,self.target_overlap,self.maximum_overlap,self.wall_clearance,self.ceiling_offset)
        if not all(isfinite(value) and value>=0 for value in values) or self.target_radius<=0 or not 0<self.effective_coverage_ratio<=1 or self.maximum_lights<1:raise ValueError("LIGHT_PLACEMENT_PROFILE_INVALID")
        if not self.minimum_overlap<=self.target_overlap<=self.maximum_overlap:raise ValueError("LIGHT_OVERLAP_POLICY_INVALID")

@dataclass(frozen=True)
class LightCandidate:
    id:str;origin:tuple[float,float,float];radius:tuple[float,float,float];coverage_status:str;region_id:str

@dataclass(frozen=True)
class AutoLightSetProposal:
    id:str;region_id:str;candidates:tuple[LightCandidate,...];diagnostics:tuple[str,...]=();profile:LightPlacementProfile=field(default_factory=LightPlacementProfile)
    @property
    def can_commit(self):return bool(self.candidates) and not any(value.startswith("ERROR:") for value in self.diagnostics)

class AutoLightBlocked(RuntimeError):pass

def _inside(point,polygon):
    x,y=point;inside=False
    for a,b in zip(polygon,polygon[1:]+polygon[:1]):
        if (a[1]>y)!=(b[1]>y):
            crossing=(b[0]-a[0])*(y-a[1])/(b[1]-a[1])+a[0]
            if x<crossing:inside=not inside
    return inside

def _segment_distance(point,a,b):
    px,py=point;dx,dy=b[0]-a[0],b[1]-a[1];length=dx*dx+dy*dy
    if length<=1e-12:return sqrt((px-a[0])**2+(py-a[1])**2)
    t=max(0,min(1,((px-a[0])*dx+(py-a[1])*dy)/length));qx,qy=a[0]+t*dx,a[1]+t*dy
    return sqrt((px-qx)**2+(py-qy)**2)

class AutoLightSetService:
    def propose(self,semantic,profile=None):
        profile=profile or LightPlacementProfile();profile.validate()
        if semantic is None:raise AutoLightBlocked("AUTO_LIGHT_NO_VALID_REGION: semantic owner is missing")
        points=tuple(semantic.footprint or ())
        if len(points)<3 or semantic.kind.upper() not in {"ROOM","CORRIDOR","AREA/CORRIDOR","AREA/ROOM"}:raise AutoLightBlocked("AUTO_LIGHT_NO_VALID_REGION: select a Room or Corridor with a valid footprint")
        xs=[p[0] for p in points];ys=[p[1] for p in points];x0,x1,y0,y1=min(xs),max(xs),min(ys),max(ys);width,depth=x1-x0,y1-y0
        if min(width,depth)<=0:raise AutoLightBlocked("AUTO_LIGHT_NO_VALID_REGION: footprint has no usable area")
        floor_thickness=max(0,float(semantic.thickness));playable_z=semantic.base_z+floor_thickness;ceiling_z=semantic.base_z+semantic.height-floor_thickness
        if ceiling_z<=playable_z:raise AutoLightBlocked("AUTO_LIGHT_NO_VALID_REGION: no playable vertical interval")
        light_z=max(playable_z+1,min(ceiling_z-1,ceiling_z-profile.ceiling_offset,(playable_z+ceiling_z)/2));vertical=abs(light_z-playable_z);radius=max(profile.target_radius,vertical+profile.wall_clearance);effective=radius*profile.effective_coverage_ratio;span=max(width,depth);spacing=max(1,2*effective-profile.target_overlap);count=max(1,min(profile.maximum_lights,ceil(max(0,span-2*effective)/spacing)+1));axis=0 if width>=depth else 1;diagnostics=[]
        if vertical>radius:diagnostics.append("ERROR:VERTICAL_UNDER_COVERAGE")
        candidates=[]
        raw=[]
        for index in range(count):
            t=(index+.5)/count;raw.append(((x0+x1)/2 if axis else x0+t*width,y0+t*depth if axis else (y0+y1)/2))
        # Concave regions may not contain their bounding-box centre.  Search a
        # deterministic interior grid and retain only points in the authored
        # region, preferring the requested wall clearance when space permits.
        grid=[(x0+(ix+.5)*width/9,y0+(iy+.5)*depth/9) for iy in range(9) for ix in range(9)]
        ranked=sorted((p for p in (*raw,*grid) if _inside(p,points)),key=lambda p:(-min(_segment_distance(p,a,b) for a,b in zip(points,points[1:]+points[:1])),p[1],p[0]))
        chosen=[]
        for point in ranked:
            if point in chosen or any(sqrt((point[0]-p[0])**2+(point[1]-p[1])**2)<max(1,spacing*.5) for p in chosen):continue
            chosen.append(point)
            if len(chosen)>=count:break
        if not chosen:raise AutoLightBlocked("AUTO_LIGHT_NO_VALID_REGION: no interior placement candidate")
        for index,(x,y) in enumerate(chosen):
            nearest=min(_segment_distance((x,y),a,b) for a,b in zip(points,points[1:]+points[:1]));status="ACCEPTABLE" if nearest>=min(profile.wall_clearance,min(width,depth)/4) else "LIMITED_CLEARANCE";candidates.append(LightCandidate(f"candidate:{semantic.id}:{index}",(x,y,light_z),(radius,radius,radius),status,semantic.id))
        return AutoLightSetProposal(new_id("light-proposal"),semantic.id,tuple(candidates),tuple(diagnostics),profile)
    def entities(self,project,proposal):
        if not proposal.can_commit:raise AutoLightBlocked("AUTO_LIGHT_PROPOSAL_NOT_COMMITTABLE")
        service=TechnicalEntityService();return tuple(service.point_light(project,item.origin,item.radius,name=service.unique_name(project,"auto_light"))|{"placement_source":"AUTO_LIGHT_SET_V1","proposal_id":proposal.id,"region_id":proposal.region_id} for item in proposal.candidates)

def technical_entities(project):return project.physical_world.extensions.setdefault(TECHNICAL_KEY,[])
def find_technical(project,entity_id):
    try:return next(item for item in technical_entities(project) if item.get("id")==entity_id)
    except StopIteration as exc:raise ValueError("TECHNICAL_ENTITY_NOT_FOUND") from exc

def validate_technical(entity):
    origin=entity.get("origin",())
    if len(origin)!=3 or not all(isfinite(value) for value in origin):return ("PLAYER_SPAWN_INVALID_ORIGIN" if entity.get("kind")=="PLAYER_SPAWN" else "TECHNICAL_ENTITY_INVALID",)
    expected={"PLAYER_SPAWN":"info_player_start","LIGHT":"light"}
    if entity.get("kind") in expected and entity.get("classname")!=expected[entity["kind"]]:return ("TECHNICAL_ENTITY_INVALID",)
    if entity.get("kind")=="LIGHT" and entity.get("light_type")=="POINT":
        radius=entity.get("light_radius",())
        if len(radius)!=3 or not all(isfinite(value) and value>0 for value in radius):return ("LIGHT_INVALID_RADIUS",)
    if entity.get("kind")=="LIGHT" and entity.get("light_type")=="PROJECTED":
        keys=("light_target","light_right","light_up","light_start","light_end")
        if any(len(entity.get(key,()))!=3 or not all(isfinite(value) for value in entity[key]) for key in keys):return ("PROJECTED_LIGHT_INVALID_PROJECTION",)
    if entity.get("kind")=="VISPORTAL" and len(entity.get("bounds",()))!=6:return ("VISPORTAL_INVALID_PLANE",)
    return ()

def validate_player_placement(project,entity):
    if entity.get("kind")!="PLAYER_SPAWN":return ()
    from dmd.project.physical_editing import PlaneSolidService,PhysicalSafetyStatus
    x,y,z=entity["origin"];bounds=(x-16,y-16,z,x+16,y+16,z+74);diagnostics=[]
    for obj in project.physical_world.objects:
        if obj.properties.get("technical_owner_id"):continue
        for brush in obj.brushes:
            report=PlaneSolidService().analyze(brush)
            if report.status is not PhysicalSafetyStatus.SAFE:continue
            other=report.metrics.bounds;overlap=all(bounds[i]<other[i+3] and bounds[i+3]>other[i] for i in range(3))
            if overlap:
                from dmd.core.geometry import create_box_brush
                from dmd.project.physical_authoring import PhysicalCSGService
                clearance=create_box_brush(*bounds,"textures/common/caulk")
                if PhysicalCSGService._solid_from_planes([*brush.planes,*clearance.planes],[*brush.surfaces,*clearance.surfaces],brush.material) is not None:
                    diagnostics.append("PLAYER_SPAWN_INTERSECTS_SOLID");return tuple(diagnostics)
    return tuple(diagnostics)


def vertical_interval(brush,px,py):
    low,high=float('-inf'),float('inf')
    for plane in brush.planes:
        value=plane.a*px+plane.b*py+plane.d
        if abs(plane.c)<1e-9:
            if value>1e-6:return None
        elif plane.c>0:high=min(high,-value/plane.c)
        else:low=max(low,-value/plane.c)
    return (low,high) if low<=high and isfinite(low) and isfinite(high) else None


def contextual_technical_origin(project, brushes, roles, kind, grid=None):
    """Resolve an actual surface at snapped XY, then snap away from the solid."""
    from dmd.project.physical_editing import PlaneSolidService
    reports=[PlaneSolidService().analyze(brush) for brush in brushes]
    if not reports or any(report.metrics is None for report in reports):raise ValueError("PLACEMENT_INVALID_BRUSH")
    bounds=[report.metrics.bounds for report in reports]
    x=(min(b[0] for b in bounds)+max(b[3] for b in bounds))/2
    y=(min(b[1] for b in bounds)+max(b[4] for b in bounds))/2
    if grid:x,y=grid.quantize(x),grid.quantize(y)
    player=kind=="PLAYER_SPAWN";role="FLOOR" if player else "CEILING"
    candidates=[brush for index,brush in enumerate(brushes) if index<len(roles) and str(roles[index]).upper()==role] or list(brushes)
    surfaces=[]
    for brush in candidates:
        samples=[vertical_interval(brush,x+dx,y+dy) for dx,dy in ((-16,-16),(-16,16),(16,-16),(16,16))] if player else [vertical_interval(brush,x,y)]
        if all(sample is not None for sample in samples):surfaces.append(max(sample[1] for sample in samples) if player else min(sample[0] for sample in samples))
    if not surfaces:raise ValueError("PLACEMENT_NO_VALID_SURFACE: selected surface does not contain the snapped position and clearance")
    boundary=max(surfaces) if player else min(surfaces)
    z=boundary+1 if player else boundary-LightPlacementProfile().ceiling_offset
    if grid:
        target=z;z=grid.quantize(z)
        if player and z<target:z+=grid.value
        elif not player and z>target:z-=grid.value
    origin=(x,y,z)
    if player:
        errors=validate_player_placement(project,{"kind":"PLAYER_SPAWN","origin":origin})
        if errors:raise ValueError("; ".join(errors))
    else:
        for obj in project.physical_world.objects:
            if obj.properties.get("technical_owner_id"):continue
            if any(all(p.a*x+p.b*y+p.c*z+p.d<=1e-6 for p in brush.planes) for brush in obj.brushes):raise ValueError("LIGHT_INTERSECTS_SOLID")
    return origin

def rotated_projected_vectors(entity,degrees_value):
    angle=radians(float(degrees_value));c,s=cos(angle),sin(angle)
    rotate=lambda value:[value[0]*c-value[1]*s,value[0]*s+value[1]*c,value[2]]
    return {key:rotate(entity[key]) for key in ("light_target","light_right","light_up","light_start","light_end")}
