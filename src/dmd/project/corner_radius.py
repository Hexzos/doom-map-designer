"""Gate H corner-radius candidate construction for source and physical geometry."""
from __future__ import annotations
from dataclasses import dataclass
from copy import deepcopy
from math import acos,atan2,cos,hypot,isfinite,pi,sin,sqrt
from dmd.core.geometry import Brush,Plane
from dmd.project.editable_geometry import EditableGeometryService
from dmd.project.physical_authoring import AuthoringDiagnostic,AuthoringStatus,BrushAuthoringProposal
from dmd.project.physical_editing import PlaneSolidService,PhysicalSafetyStatus

@dataclass(frozen=True)
class RoundedFootprintCandidate:
    footprint:tuple[tuple[float,float],...];radius:float;segments:int;source_indices:tuple[int,...]

class SVGCornerRadiusService:
    def propose(self,obj,indices,radius,segments=None,grid_size=16):
        radius=float(radius);indices=tuple(sorted(set(indices)))
        if not isfinite(radius) or radius<0:raise ValueError("CORNER_RADIUS_INVALID")
        points=tuple(tuple(map(float,p)) for p in obj.footprint);n=len(points)
        if n<3 or not indices or any(i<0 or i>=n for i in indices):raise ValueError("CORNER_RADIUS_DEGENERATE")
        if len(indices)!=1:raise ValueError("CORNER_RADIUS_REQUIRES_ONE_SELECTED_NODE")
        maximum,theta=self.safe_limit(points,indices[0],grid_size);effective=min(radius,maximum)
        segments=self.adaptive_segments(effective,theta,grid_size) if segments is None else int(segments)
        if segments<1 or segments>64:raise ValueError("CORNER_RADIUS_INVALID_SEGMENTS")
        if radius==0:return RoundedFootprintCandidate(points,radius,segments,indices)
        replacements={i:self._corner(points,i,effective,segments) for i in indices};output=[]
        for i,p in enumerate(points):output.extend(replacements.get(i,(p,)))
        candidate=tuple(output);copy=deepcopy(obj);copy.footprint=candidate
        if not EditableGeometryService().validate(copy).valid:raise ValueError("CORNER_RADIUS_SELF_INTERSECTION")
        return RoundedFootprintCandidate(candidate,effective,segments,indices)
    @staticmethod
    def safe_limit(points,index,grid_size=0):
        corner=points[index];previous=points[index-1];following=points[(index+1)%len(points)];a=hypot(previous[0]-corner[0],previous[1]-corner[1]);b=hypot(following[0]-corner[0],following[1]-corner[1])
        if min(a,b)<=1e-8:raise ValueError("CORNER_RADIUS_DEGENERATE")
        u=((previous[0]-corner[0])/a,(previous[1]-corner[1])/a);v=((following[0]-corner[0])/b,(following[1]-corner[1])/b);theta=acos(max(-1.,min(1.,u[0]*v[0]+u[1]*v[1])))
        if theta<=1e-6 or abs(pi-theta)<=1e-6:raise ValueError("CORNER_RADIUS_DEGENERATE")
        # Leave one physical-grid interval on both incident authored edges.
        # Without this reserve, a large SVG radius can be valid as floating
        # point vector geometry but its tangent points quantize onto adjacent
        # vertices during MAP derivation, collapsing the 2.5D shell.
        reserve=max(0.0,float(grid_size));shortest=min(a,b)
        # A node next to an already-authored bevel/arc can legitimately have
        # an incident segment no longer than one grid unit. Preserve the
        # historical 5% tangent clearance there; use the stronger one-cell
        # reserve for normal Polyline/Polygon edges where collapse was seen.
        available=shortest-reserve if reserve and shortest>reserve*2 else shortest*.95
        return available*sin(theta/2)/max(cos(theta/2),1e-9),theta
    @staticmethod
    def adaptive_segments(radius,theta,grid_size=16):
        if radius<=0:return 1
        target=max(.5,min(float(grid_size)/4,radius/3));return max(2,min(32,int((radius*theta/target)+.999999)))
    @staticmethod
    def _corner(points,index,radius,segments):
        corner=points[index];previous=points[index-1];following=points[(index+1)%len(points)]
        def unit(p):
            length=hypot(p[0]-corner[0],p[1]-corner[1])
            if length<=1e-8:raise ValueError("CORNER_RADIUS_DEGENERATE")
            return ((p[0]-corner[0])/length,(p[1]-corner[1])/length),length
        u,lu=unit(previous);v,lv=unit(following);dot=max(-1.,min(1.,u[0]*v[0]+u[1]*v[1]));theta=acos(dot)
        if theta<=1e-6 or abs(pi-theta)<=1e-6:raise ValueError("CORNER_RADIUS_DEGENERATE")
        tangent=radius*cos(theta/2)/sin(theta/2)
        if tangent>=min(lu,lv)-1e-7:raise ValueError("CORNER_RADIUS_TOO_LARGE")
        bisector=(u[0]+v[0],u[1]+v[1]);bl=hypot(*bisector)
        if bl<=1e-8:raise ValueError("CORNER_RADIUS_DEGENERATE")
        distance=radius/sin(theta/2);center=(corner[0]+bisector[0]/bl*distance,corner[1]+bisector[1]/bl*distance)
        a=(corner[0]+u[0]*tangent,corner[1]+u[1]*tangent);b=(corner[0]+v[0]*tangent,corner[1]+v[1]*tangent);aa=atan2(a[1]-center[1],a[0]-center[0]);bb=atan2(b[1]-center[1],b[0]-center[0]);delta=(bb-aa)%(2*pi)
        if u[0]*v[1]-u[1]*v[0]>0:delta-=2*pi
        return tuple((center[0]+radius*cos(aa+delta*i/segments),center[1]+radius*sin(aa+delta*i/segments)) for i in range(segments+1))

class BrushCornerRadiusService:
    def propose(self,brush,edge_index,radius,segments=4):
        radius=float(radius);segments=int(segments)
        if not isfinite(radius) or radius<=0:return self._reject("CORNER_RADIUS_INVALID")
        if segments<1 or segments>32:return self._reject("CORNER_RADIUS_INVALID_SEGMENTS")
        solid=PlaneSolidService();report=solid.analyze(brush);m=report.metrics
        if report.status is PhysicalSafetyStatus.BLOCKED or m is None or not 0<=edge_index<len(m.edges):return self._reject("CORNER_RADIUS_EDGE_UNSUPPORTED")
        ia,ib=m.edges[edge_index];a,b=m.vertices[ia],m.vertices[ib];direction=tuple(b[i]-a[i] for i in range(3));axis=max(range(3),key=lambda i:abs(direction[i]))
        if any(abs(direction[i])>1e-6 for i in range(3) if i!=axis):return self._reject("CORNER_RADIUS_EDGE_UNSUPPORTED")
        incident=[i for i,p in enumerate(brush.planes) if abs(p.a*a[0]+p.b*a[1]+p.c*a[2]+p.d)<=1e-5 and abs(p.a*b[0]+p.b*b[1]+p.c*b[2]+p.d)<=1e-5]
        if len(incident)!=2:return self._reject("CORNER_RADIUS_EDGE_UNSUPPORTED")
        normals=[]
        for i in incident:
            p=brush.planes[i];length=sqrt(p.a*p.a+p.b*p.b+p.c*p.c);normals.append((p.a/length,p.b/length,p.c/length))
        n1,n2=normals
        if abs(sum(n1[i]*n2[i] for i in range(3)))>1e-6:return self._reject("CORNER_RADIUS_EDGE_UNSUPPORTED")
        available=min(m.bounds[3+i]-m.bounds[i] for i in range(3) if i!=axis)
        if radius>=available-1e-7:return self._reject("CORNER_RADIUS_TOO_LARGE")
        midpoint=tuple((a[i]+b[i])/2 for i in range(3));center=tuple(midpoint[i]-radius*(n1[i]+n2[i]) for i in range(3));planes=[];surfaces=[];surface=brush.surfaces[incident[0]]
        for i,p in enumerate(brush.planes):
            if i not in incident:planes.append(p);surfaces.append(brush.surfaces[i])
        for step in range(segments+1):
            angle=pi/2*step/segments;n=tuple(cos(angle)*n1[i]+sin(angle)*n2[i] for i in range(3));point=tuple(center[i]+radius*n[i] for i in range(3));planes.append(Plane(*n,-sum(n[i]*point[i] for i in range(3))));surfaces.append(surface)
        candidate=Brush(planes,brush.material,surfaces);result=solid.analyze(candidate)
        if result.status is PhysicalSafetyStatus.BLOCKED:return self._reject("BRUSH_SAFETY_REJECTED",result.code)
        return BrushAuthoringProposal("CORNER_RADIUS",AuthoringStatus.ACCEPTED,(candidate,),metadata={"radius":radius,"segments":segments,"edge_index":edge_index,"material_policy":"new tangent faces inherit affected surface","surface_mapping":"deterministic inherited mapping"})
    @staticmethod
    def _reject(code,detail=""):return BrushAuthoringProposal("CORNER_RADIUS",AuthoringStatus.REJECTED,(),diagnostics=(AuthoringDiagnostic(code,detail or code),))
