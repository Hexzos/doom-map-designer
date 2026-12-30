"""Resolve one intentional pick. GeneratorContext owns validation and freshness."""
from dataclasses import dataclass
from enum import Enum

from dmd.core.generative.contracts import GeneratorContext, SemanticScope
from .generative_context import capture_context
from .generative_spatial import ProjectSpatialGeometry
from .generation_regeneration import regeneration_set
from .structural_replacement import structural_target, is_wall_role
from .technical_authoring import vertical_interval
from .wall_shaping import selected_wall


class Resolution(str, Enum):
    RESOLVED = "Resolved"
    AMBIGUOUS = "Ambiguous"
    UNKNOWN = "Unknown"
    UNSUPPORTED = "Unsupported"
    NOT_APPLICABLE = "Not Applicable"


class PlacementError(ValueError):
    def __init__(self, message, status=Resolution.UNSUPPORTED):
        self.status = status
        super().__init__(message)


@dataclass(frozen=True)
class WorkingPlane:
    axis: int
    coordinate: float

    @property
    def name(self):
        return ("YZ","XZ","XY")[self.axis]

    def intersect(self, ray, quantize):
        origin, direction = ray
        if abs(direction[self.axis]) < 1e-9:
            raise PlacementError("This view is parallel to the support.")
        t = (self.coordinate-origin[self.axis])/direction[self.axis]
        if t < 0:
            raise PlacementError("The support is behind the camera.")
        result = tuple(quantize(a+t*b) for a,b in zip(origin,direction))
        if abs(result[self.axis]-self.coordinate)>1e-5:
            raise PlacementError("Support is off grid. Choose a compatible grid.")
        return result


@dataclass(frozen=True)
class Placement:
    owner_id: str
    owner_type: str
    deck_id: str
    key: tuple[str,str]
    face: int
    role: str
    normal: tuple
    plane: WorkingPlane
    world: tuple
    local: tuple
    extent: tuple
    clear_height: float | None
    grid_step: float
    context: GeneratorContext | None = None
    status: Resolution = Resolution.RESOLVED


def _support(project, ref):
    key = ref.physical_object_id,ref.brush_id
    group = next((g for g in project.physical_world.objects if g.id==key[0]),None)
    if group is None:
        raise PlacementError("Support changed. Pick again.", Resolution.UNKNOWN)
    receipt = group.properties.get("generation",{})
    if (receipt.get("generator_id")=="dmd.modular" and receipt.get("generator_version")=="1.0.0"
            and receipt.get("parameters",{}).get("pattern") in ("STAIRS","L_STAIRS","ELEVATED","WALKWAY","PLATFORM")):
        regeneration_set(project,(group.id,))
        index = group.properties["brush_ids"].index(key[1])
        return group,index,"PLATFORM"
    try:
        return structural_target(project,key)
    except (ValueError,KeyError) as exc:
        raise PlacementError("Object blocks placement. Pick a built support in the active space.") from exc


def eligible_surface(project, hits, required, owner, transparent, explicit=()):
    """Input is the viewport's distance ordered hit sequence. Never skip foreign solids."""
    for i,(distance,hit) in enumerate(hits):
        ref = hit[3]
        if not ref:
            raise PlacementError("A model blocks the support.")
        group,index,role = _support(project,ref)
        source = project.semantic_world.get(group.semantic_object_id)
        if (owner and (source.id,source.deck_id)!=(owner.id,owner.deck_id)) or source.deck_id!=group.properties.get("deck_id"):
            raise PlacementError("Another space or Deck blocks the support. Select it or move inside.")
        hidden = group.properties.get("physical_hidden")
        if role=="CEILING" and required=="FLOOR" and (transparent or hidden) and owner:
            if not group.properties.get("structural_replacement"):
                # Legacy concave shells sometimes mislabeled a second floor as ceiling.
                bounds = ProjectSpatialGeometry().bounds(group.brushes[index])
                if bounds.min_z < source.base_z + source.height - 1e-5:
                    raise PlacementError("Inconsistent ceiling role. Review the original shell.")
            continue
        if hidden:
            raise PlacementError("Hidden geometry blocks placement. Show the support.")
        if role=="CEILING" and required=="FLOOR":
            raise PlacementError("Select the space and use Solid or View floor from inside.")
        if not (role==required or required=="WALL" and is_wall_role(role)
                or required=="FLOOR" and role=="PLATFORM"):
            raise PlacementError(f"{role} blocks the requested support. Pick a {required.lower()} face.")
        if i+1<len(hits) and abs(distance-hits[i+1][0])<1e-6:
            # Collapse only coincident oriented faces of distinct structural siblings.
            plane = group.brushes[index].planes[ref.topology_index]
            options = {index: (role, ref)}
            for depth, other in hits[i+1:]:
                if abs(depth-distance) >= 1e-6:
                    break
                peer = other[3]
                if not peer or peer.physical_object_id != group.id:
                    raise PlacementError("Several objects meet here. Click inside one face.", Resolution.AMBIGUOUS)
                _, j, kind = _support(project, peer)
                q = group.brushes[j].planes[peer.topology_index]
                if (j in options or role == "PLATFORM" or
                        not (kind == role or is_wall_role(kind) and is_wall_role(role)) or
                        (plane.a,plane.b,plane.c,plane.d) != (q.a,q.b,q.c,q.d)):
                    raise PlacementError("Shared edge. Click inside one face.",Resolution.AMBIGUOUS)
                options[j] = kind, peer
            index = next((j for j, (_, r) in options.items()
                          if explicit == (group.id, r.brush_id)), min(options))
            role, ref = options[index]
        if required=="CEILING" and group.brushes[index].planes[ref.topology_index].c>0:
            # Resolve the interior boundary of a composite ceiling. At a contact
            # the exiting face and the next entering face share a distance.
            for j,(depth,next_hit) in enumerate(hits[i+1:],i+1):
                next_ref = next_hit[3]
                if not next_ref or next_ref.physical_object_id!=group.id:
                    raise PlacementError("Another object covers the underside.")
                other = group.properties["brush_ids"].index(next_ref.brush_id)
                if group.properties["brush_roles"][other]!="CEILING":
                    raise PlacementError("Choose the underside from inside the space.")
                q = group.brushes[other].planes[next_ref.topology_index]
                if q.c < -.999999 and (j+1==len(hits) or hits[j+1][0]-depth>1e-6):
                    if explicit and explicit!=(group.id,next_ref.brush_id):
                        raise PlacementError("Choose the exposed ceiling.",Resolution.AMBIGUOUS)
                    return group,other,role,source,next_ref
            raise PlacementError("Cannot identify the ceiling underside.",Resolution.AMBIGUOUS)
        if explicit and explicit!=(group.id,ref.brush_id):
            raise PlacementError("Another surface covers the chosen support.",Resolution.AMBIGUOUS)
        return group,index,role,source,ref
    raise PlacementError("No support here. Click inside a built face.", Resolution.UNKNOWN)


def resolve_placement(project, surface, ray, grid, *, explicit=False):
    group,index,role,source,ref = surface
    key = group.id,ref.brush_id
    brush = group.brushes[index]
    bounds = ProjectSpatialGeometry().bounds(brush)
    lo = bounds.min_x,bounds.min_y,bounds.min_z
    hi = bounds.max_x,bounds.max_y,bounds.max_z
    face = ref.topology_index
    p = brush.planes[face]
    if is_wall_role(role):
        ctx = capture_context(project,scope=SemanticScope.SELECTED,deck_id=source.deck_id,
                              source_ids=(source.id,),grid_step=grid.value,structural_selection=key)
        wall = selected_wall(ctx)[2]
        axis,sign = wall.axis,wall.sign
    else:
        axis,sign = 2,-1 if role=="CEILING" else 1
    normal = p.a,p.b,p.c
    if abs(normal[axis]-sign)>1e-6 or any(abs(n)>1e-6 for i,n in enumerate(normal) if i!=axis):
        raise PlacementError("Pick the interior face of the support.")
    plane = WorkingPlane(axis,-p.d/normal[axis])
    world = plane.intersect(ray,grid.quantize)
    x,y,z = world
    if any(q.a*x+q.b*y+q.c*z+q.d>1e-5 for q in brush.planes):
        raise PlacementError("Grid point outside support. Move inward.")
    height = None
    if axis==2:
        # Local line measurement only. The generator still validates the full footprint.
        for other in project.physical_world.objects:
            roles = other.properties.get("brush_roles") or ()
            for j,obstacle in enumerate(other.brushes):
                if other is group and index==j:continue
                span = vertical_interval(obstacle,x,y)
                if span is None:continue
                bottom,top = span
                if bottom+1e-6 < z < top-1e-6:
                    raise PlacementError("Grid point inside another solid.")
                distance = bottom-z if sign==1 else z-top
                if distance>=-1e-6:
                    height = max(0,distance) if height is None else min(height,max(0,distance))
                if (not explicit and other.semantic_object_id==source.id and j<len(roles)
                        and roles[j]==role and role in ("FLOOR","CEILING")
                        and (top<lo[2]-1e-6 if sign==1 else bottom>hi[2]+1e-6)):
                    raise PlacementError("Several levels. Select the exact support.", Resolution.AMBIGUOUS)
    return Placement(source.id,source.kind,source.deck_id,key,face,role,normal,plane,world,
                     tuple(v-a for v,a in zip(world,lo)), tuple(b-a for a,b in zip(lo,hi)),
                     height,grid.value)
