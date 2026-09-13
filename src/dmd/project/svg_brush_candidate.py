"""Transient SVG-to-Brush candidates for direct physical authoring.

The candidate deliberately lives outside DMDProject.  Loading, transforming and
previewing an SVG therefore cannot create semantic ownership or dirty a project.
"""
from __future__ import annotations

from dataclasses import dataclass,field
from math import cos,isfinite,radians,sin
from pathlib import Path
from uuid import uuid4

from dmd.core.decomposition import decompose_to_convex
from dmd.core.footprint import Footprint2D,Point2D
from dmd.core.geometry import create_convex_prism_brush
from dmd.importers.svg_production_importer import SvgProductionImporter
from dmd.project.physical_authoring import AuthoringDiagnostic,AuthoringStatus,BrushAuthoringProposal
from dmd.project.physical_editing import PlaneSolidService,PhysicalSafetyStatus


COMPONENTS=frozenset({"WALLS","FLOOR","CEILING"})


@dataclass
class SvgBrushCandidate:
    source_path:str
    source_footprints:tuple[tuple[tuple[float,float],...],...]
    offset:tuple[float,float]=(0.0,0.0)
    rotation:float=0.0
    scale_delta:tuple[float,float]=(0.0,0.0)
    mirror_x:bool=False
    mirror_y:bool=False
    base_z:float=0.0
    height:float=128.0
    construction:str="SOLID"
    components:frozenset[str]=field(default_factory=lambda:COMPONENTS)
    wall_thickness:float=16.0
    floor_thickness:float=8.0
    ceiling_thickness:float=8.0
    material:str="_emptyname"
    candidate_id:str=field(default_factory=lambda:f"svg-candidate:{uuid4()}")

    @staticmethod
    def scale_factor(delta):return max(.1,min(2.0,1.0+float(delta)/100.0))

    def transformed(self):
        values=[];angle=radians(self.rotation%360);ca,sa=cos(angle),sin(angle);sx=self.scale_factor(self.scale_delta[0])*(-1 if self.mirror_x else 1);sy=self.scale_factor(self.scale_delta[1])*(-1 if self.mirror_y else 1)
        for footprint in self.source_footprints:
            cx=sum(x for x,_ in footprint)/len(footprint);cy=sum(y for _,y in footprint)/len(footprint);points=[]
            for x,y in footprint:
                x=(x-cx)*sx;y=(y-cy)*sy;points.append((cx+x*ca-y*sa+self.offset[0],cy+x*sa+y*ca+self.offset[1]))
            values.append(tuple(points))
        return tuple(values)


class SvgBrushCandidateService:
    def load(self,path):
        regions,diagnostics=SvgProductionImporter().normalize(path)
        errors=[item for item in diagnostics if item.severity=="ERROR"]
        closed=[item for item in regions if item.closed and item.footprint is not None and not item.diagnostics]
        invalid=[item for item in regions if item.footprint is None or not item.closed or item.diagnostics]
        if errors or invalid:raise ValueError("SVG_CANDIDATE_INVALID_CONTOUR")
        if not closed:raise ValueError("SVG_CANDIDATE_NO_CLOSED_PROFILE")
        footprints=tuple(tuple((float(v.x),float(v.y)) for v in item.footprint.normalized_vertices()) for item in closed)
        return SvgBrushCandidate(str(Path(path).resolve()),footprints)

    def propose(self,candidate):
        if not isfinite(candidate.height) or candidate.height<=0:return self._reject("SVG_CANDIDATE_HEIGHT_INVALID","Height must be finite and positive.")
        if candidate.construction not in {"SOLID","HOLLOW"}:return self._reject("SVG_CANDIDATE_CONSTRUCTION_INVALID","Construction must be Solid or Hollow.")
        if candidate.construction=="HOLLOW" and not candidate.components:return self._reject("SVG_CANDIDATE_EMPTY_COMPONENT_SET","Select Walls, Floor and/or Ceiling.")
        brushes=[];roles=[]
        try:
            for raw in candidate.transformed():
                outer=Footprint2D(points=[Point2D(*point) for point in raw])
                if candidate.construction=="SOLID":self._slab(outer,candidate.base_z,candidate.base_z+candidate.height,candidate.material,brushes,roles,"SOLID")
                else:self._hollow(outer,candidate,brushes,roles)
            if not brushes:return self._reject("SVG_CANDIDATE_EMPTY_RESULT","Candidate creates no physical component.")
            safety=PlaneSolidService()
            for brush in brushes:
                report=safety.analyze(brush)
                if report.status is PhysicalSafetyStatus.BLOCKED:return self._reject("SVG_CANDIDATE_BRUSH_SAFETY",report.code)
        except ValueError as exc:return self._reject(str(exc),str(exc))
        metadata={"generator":"SVG_BRUSH_CANDIDATE","source_svg":candidate.source_path,"construction":candidate.construction,"components":sorted(candidate.components),"brush_roles":roles,"candidate_transform":{"offset":candidate.offset,"rotation":candidate.rotation%360,"scale_delta":candidate.scale_delta,"mirror_x":candidate.mirror_x,"mirror_y":candidate.mirror_y}}
        return BrushAuthoringProposal("SVG_CANDIDATE",AuthoringStatus.ACCEPTED,tuple(brushes),metadata=metadata)

    @staticmethod
    def _reject(code,message):return BrushAuthoringProposal("SVG_CANDIDATE",AuthoringStatus.REJECTED,(),diagnostics=(AuthoringDiagnostic(code,message),))

    @staticmethod
    def _slab(footprint,z0,z1,material,brushes,roles,role):
        if z1-z0<=1e-7:raise ValueError("SVG_CANDIDATE_COMPONENT_THICKNESS_INVALID")
        for part in decompose_to_convex(footprint):
            points=[(v.x,v.y) for v in part.normalized_vertices()];brushes.append(create_convex_prism_brush(points,z0,z1,material));roles.append(role)

    def _hollow(self,outer,candidate,brushes,roles):
        z0=candidate.base_z;z1=z0+candidate.height
        if "FLOOR" in candidate.components:self._slab(outer,z0,z0+candidate.floor_thickness,candidate.material,brushes,roles,"FLOOR")
        if "CEILING" in candidate.components:self._slab(outer,z1-candidate.ceiling_thickness,z1,candidate.material,brushes,roles,"CEILING")
        if "WALLS" not in candidate.components:return
        thickness=float(candidate.wall_thickness)
        if not isfinite(thickness) or thickness<=0:raise ValueError("SVG_CANDIDATE_WALL_THICKNESS_INVALID")
        if thickness*2>=min(outer.bounds.width,outer.bounds.depth):raise ValueError("SVG_CANDIDATE_INSET_COLLAPSED")
        vertices=outer.normalized_vertices();inner=[]
        # Intersections of adjacent inward-offset lines produce deterministic
        # mitred wall strips while leaving the imported outer XY boundary exact.
        lines=[]
        for a,b in zip(vertices,vertices[1:]+vertices[:1]):
            dx,dy=b.x-a.x,b.y-a.y;length=(dx*dx+dy*dy)**.5
            if length<=1e-8:raise ValueError("SVG_CANDIDATE_TINY_EDGE")
            nx,ny=-dy/length,dx/length;lines.append(((a.x+nx*thickness,a.y+ny*thickness),(dx,dy)))
        for index,(point,direction) in enumerate(lines):
            previous=lines[index-1];den=previous[1][0]*direction[1]-previous[1][1]*direction[0]
            if abs(den)<=1e-9:raise ValueError("SVG_CANDIDATE_INSET_COLLAPSED")
            qx,qy=point[0]-previous[0][0],point[1]-previous[0][1];t=(qx*direction[1]-qy*direction[0])/den;inner.append((previous[0][0]+t*previous[1][0],previous[0][1]+t*previous[1][1]))
        try:inset=Footprint2D(points=[Point2D(*point) for point in inner])
        except ValueError:raise ValueError("SVG_CANDIDATE_INSET_COLLAPSED")
        if inset.area<=1e-7 or inset.signed_area<=0:raise ValueError("SVG_CANDIDATE_INSET_COLLAPSED")
        wall_z0=z0+(candidate.floor_thickness if "FLOOR" in candidate.components else 0);wall_z1=z1-(candidate.ceiling_thickness if "CEILING" in candidate.components else 0)
        for index,(a,b) in enumerate(zip(vertices,vertices[1:]+vertices[:1])):
            quad=Footprint2D(points=[Point2D(a.x,a.y),Point2D(b.x,b.y),Point2D(*inner[(index+1)%len(inner)]),Point2D(*inner[index])])
            self._slab(quad,wall_z0,wall_z1,candidate.material,brushes,roles,f"WALL_{index:02d}")
