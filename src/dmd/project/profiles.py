"""Transient sections. Footprint owns topology, PlaneSolid owns physical validity."""
from dataclasses import dataclass, replace
from itertools import combinations
from math import dist, hypot, isfinite
from dmd.core.decomposition import decompose_to_convex
from dmd.core.footprint import Footprint2D, Point2D
from dmd.core.geometry import Brush, profile_prism
from dmd.project.physical_authoring import ClipPlane
from dmd.project.boundary_authority import _point_on_segment
from dmd.core.generative.contracts import GeneratedCandidate, FrozenJSON
from dmd.core.generative.parameters import ParameterSpec
from dmd.project.faces import distance, normal
from dmd.project.xyz import (Selection, EPSILON, grid_check, solid, vertices,
                             revision, validate_destination)

OPTIONS = {"Rectangle": (), "Sloped": ("rise",), "Gabled": ("rise","apex"),
           "Trapezoid": ("cut",), "Hexagon": ("cut",), "Octagon": ("cut",),
           "Stepped": ("steps",), "Custom": ()}


def specs(kind):
    return tuple(ParameterSpec(k, int, default, minimum, maximum)
                 for k,default,minimum,maximum in (
                     ("width",128,1,8192), ("height",96,1,8192), ("rise",32,1,8192),
                     ("apex",64,1,8192), ("cut",16,1,8192), ("steps",2,2,8))
                 if k in OPTIONS[kind] or (kind!="Custom" and k in ("width","height")))


def footprint(points):
    if not 3 <= len(points) <= 32:
        raise ValueError("Use 3 to 32 corners.")
    fp=Footprint2D(points=[Point2D(x,y) for x,y in points])
    for i,(x,y) in enumerate(points):
        if any(j not in (i,(i-1)%len(points)) and _point_on_segment((x,y),pt,points[(j+1)%len(points)])
               for j,pt in enumerate(points)):
            raise ValueError("Corners cannot touch a non-adjacent edge.")
        a,b=points[i-1]
        c,d=points[(i+1)%len(points)]
        if abs((x-a)*(d-y)-(y-b)*(c-x))<=EPSILON:
            raise ValueError("Remove redundant or folded corners.")
    return fp


@dataclass(frozen=True)
class Profile:
    kind: str
    points: tuple
    source: str
    schema: int = 1

    @classmethod
    def custom(cls, contour, source="Contour"):
        if not contour.closed:
            raise ValueError("Close the outline first.")
        contour.validate()
        return cls("Custom",tuple((v.x,v.y) for v in contour.points),source)

    @classmethod
    def from_selection(cls, project, identifier):
        for obj in project.semantic_world.objects:
            if obj.id==identifier and obj.properties.get("geometry_closed") is True:
                return cls.custom(footprint(obj.footprint),identifier), "Z",obj.base_z
        paths=project.extensions.get("org.doom-map-designer.brush-authored-paths-v1",{})
        for item in paths.get("items",()):
            if item["id"]!=identifier or not item["closed"]:
                continue
            axis={"XY":"Z","XZ":"Y","YZ":"X"}.get(item["working_plane"])
            if not axis:break
            i="XYZ".index(axis)
            heights={pt[i] for pt in item["points"]}
            if len(heights)!=1:break
            pts=[tuple(v for j,v in enumerate(pt) if j!=i) for pt in item["points"]]
            return cls.custom(footprint(pts),identifier),axis,heights.pop()
        raise ValueError("Select one closed semantic outline or saved Polyline.")

    def normalized(self, grid):
        fp=footprint(self.points)
        if grid_check([(x,y,0) for x,y in self.points],grid)[0]!="GRID_ALIGNED":
            raise ValueError("Corners must lie on the current grid.")
        return fp if fp.signed_area>0 else footprint(self.points[::-1])


def profile(kind, **values):
    if kind not in OPTIONS or kind=="Custom":
        raise ValueError("Choose a parametric section.")
    params={s.name:s.normalize(values.get(s.name,s.default)) for s in specs(kind)}
    if values.keys()-params.keys():
        raise ValueError("Unused parameter.")
    w,h=params["width"],params["height"]
    c=params.get("cut",0)
    r=params.get("rise",0)
    if 2*c>=w or (kind=="Octagon" and 2*c>=h) or r>=h or params.get("apex",0)>=w:
        raise ValueError("Reduce the cut, apex or rise to keep all faces.")
    pts=[(0,0),(w,0),(w,h),(0,h)]
    if kind=="Sloped":
        pts[-1]=(0,h-r)
    elif kind=="Gabled":
        pts[2:]=[(w,h-r),(params["apex"],h),(0,h-r)]
    elif kind=="Trapezoid":
        pts[2:]=[(w-c,h),(c,h)]
    elif kind=="Hexagon":
        pts=[(c,0),(w-c,0),(w,h/2),(w-c,h),(c,h),(0,h/2)]
    elif kind=="Octagon":
        pts=[(c,0),(w-c,0),(w,c),(w,h-c),(w-c,h),(c,h),(0,h-c),(0,c)]
    elif kind=="Stepped":
        n=params["steps"]
        pts=pts[:2]+[pt for i in range(n,0,-1) for pt in ((i*w/n,i*h/n),((i-1)*w/n,i*h/n))]
    return Profile(kind,tuple(pts),"Parametric")


def extrude(section, axis, depth, origin, grid):
    depth=ParameterSpec("depth",int,64,1,8192).normalize(depth)
    if axis not in ("X","Y","Z") or grid_check([origin],grid)[0]!="GRID_ALIGNED":
        raise ValueError("Choose X, Y or Z and a grid-aligned origin.")
    fp=section.normalized(grid)
    parts=[fp] if fp.is_convex else decompose_to_convex(fp)
    if len(parts)>16 or abs(sum(part.area for part in parts)-fp.area)>EPSILON:
        raise ValueError("Cannot cover this outline within 16 convex pieces.")
    pieces=[]
    for i,part in enumerate(parts):
        brush=profile_prism([(v.x,v.y) for v in part.points],0,depth,"textures/common/caulk",axis)
        brush=solid.translated(brush,*origin)
        pieces.append(GeneratedCandidate.from_brush(f"profile-{i}",(),brush))
    if grid_check(vertices(pieces),grid)[0]!="GRID_ALIGNED":
        raise ValueError("Depth or decomposition misses the grid.")
    return tuple(pieces)


def propose(project,section,axis,depth,origin,grid,reservations=None):
    if "dmd.brush-replica" in project.physical_world.extensions or project.imported_meshes:
        raise ValueError("Use a native project without reference meshes.")
    pieces=extrude(section,axis,depth,origin,grid)
    target=Selection(project.identity.id,revision(project),(),pieces,
                     FrozenJSON.capture(dict(profile=section.kind,source=section.source,
                                             schema=section.schema,axis=axis,depth=depth,origin=list(origin))),
                     vertices(pieces))
    validate_destination(project,target,grid,reservations)
    return target


def reconstruct(selection,vertex,delta):
    if len(selection.pieces)!=1 or not 0<=vertex<len(selection.vertices):
        raise ValueError("Choose one vertex on a single manual brush.")
    if len(delta)!=3 or not all(map(isfinite,delta)):
        raise ValueError("Use finite XYZ offsets.")
    if len(selection.pieces[0].planes)>32:
        raise ValueError("Select a brush with at most 32 planes.")
    old=selection.vertices
    pts=list(old)
    pts[vertex]=tuple(a+b for a,b in zip(old[vertex],delta))
    if any(dist(a,b)<=EPSILON for a,b in combinations(pts,2)):
        raise ValueError("Vertices would merge.")
    piece=selection.pieces[0]
    planes=[]
    for plane in piece.planes:
        face=[i for i,v in enumerate(old) if abs(distance(plane,v))<=EPSILON]
        if vertex in face:
            a,b,c=(pts[i] for i in face[:3])
            u,v,w=(x-y for x,y in zip(b,a))
            x,y,z=(m-n for m,n in zip(c,a))
            cross=(v*z-w*y,w*x-u*z,u*y-v*x)
            length=hypot(*cross)
            if length<=EPSILON:
                raise ValueError("A face collapses.")
            sign=sum(m*n for m,n in zip(cross,normal(plane)))
            if abs(sign)<=EPSILON:
                raise ValueError("A face would turn over.")
            n=tuple(k/length*(1 if sign>0 else -1) for k in cross)
            plane=ClipPlane(a,n).equation()
        for i,point in enumerate(pts):
            offset=distance(plane,point)
            if i in face and abs(offset)>EPSILON:
                raise ValueError("Face would bend. Move the whole face instead.")
            if i not in face and offset>=-EPSILON:
                raise ValueError("Move would break convexity or change topology.")
        planes.append(plane)
    brush=Brush(planes,piece.material,list(piece.surfaces))
    result=solid.analyze(brush).metrics
    if not result or len(result.vertices)!=len(pts) or any(
            not any(dist(a,b)<=EPSILON for b in result.vertices) for a in pts):
        raise ValueError("Planes cannot reproduce the requested vertices.")
    return replace(selection,pieces=(replace(piece,planes=tuple(planes)),),vertices=result.vertices)
