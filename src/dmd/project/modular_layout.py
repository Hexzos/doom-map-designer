"""Bounded semantic layouts on a vacant Deck. Stage only on detached copies."""
from copy import deepcopy
from dataclasses import dataclass, asdict, replace
from math import isfinite
from dmd.core.geometry import create_box_brush
from dmd.core.generative.contracts import FrozenJSON, GeneratedCandidate
from dmd.core.generative.spatial import SpatialQueries, ConstraintState
from dmd.project.model import SemanticObject
from dmd.project.physical_commit import PhysicalCommitService, CommitScope
from dmd.project.generative_context import capture_context
from dmd.project.generative_spatial import ProjectSpatialGeometry
from dmd.project.generative_preview import PreviewFrame, PreviewWireframe
from dmd.project.physical_editing import PlaneSolidService
from dmd.core.generative.contracts import SemanticScope

ROUTES={'LINE':((1,0),),'L':((1,0),(0,1)),'U':((1,0),(0,1),(-1,0)),
        'Z':((1,0),(0,1),(1,0))}
# Additional native presets share the same identity, opening and staging contracts.
NATIVE_ROUTES = {'ROOM': (), 'WEST': ((-1, 0),), 'NORTH': ((0, 1),), 'SOUTH': ((0, -1),)}
LAYOUT_ROUTES = {**ROUTES, **NATIVE_ROUTES}


@dataclass(frozen=True)
class Layout:
    deck: str
    route: str
    seed: int
    x: int
    y: int
    size: int
    width: int
    height: int
    thickness: int
    run: int
    z: float = 0.
    rotation: int = 0
    depth: int = 0
    bevel: int = 0
    style: str = ""
    facets: int = 1

    def parameters(self):
        # Keep pre-rotation layout identities and whole-layout regeneration compatible.
        data = asdict(self)
        if not self.rotation:data.pop("rotation")
        for key in ("depth","bevel","style","facets"):
            if data[key]==getattr(Layout,key):data.pop(key)
        return data


def stage_layout(project, spec, grid, reservations=None):
    if spec.route not in LAYOUT_ROUTES or type(spec.seed)!=int or not 0<=spec.seed<2**64:
        raise ValueError('Invalid route or seed.')
    if type(spec.rotation)!=int or spec.rotation not in (0,90,180,270):
        raise ValueError("Use a cardinal rotation.")
    if not all(type(n) in (int,float) and isfinite(n) for n in (
            spec.x,spec.y,spec.z,spec.size,spec.width,spec.run,spec.height,spec.thickness,grid)) or grid<=0:
        raise ValueError("Check the dimensions, grid and origin.")
    decks=[d for d in project.decks if d.id==spec.deck]
    if not project.decks and spec.deck=='default':
        from dmd.core.deck_region import DEFAULT_DECK
        decks=[DEFAULT_DECK]
    if len(decks)!=1 or project.imported_meshes:
        raise ValueError('Choose a valid Deck without imported meshes.')
    if has_site(project):
        raise ValueError('Layout requires an empty project with a Deck. Existing geometry is protected.')
    size,width,t,run=spec.size,spec.width,spec.thickness,spec.run
    if (min(size,t)<=0 or size<=2*t or spec.height<128 or
            (spec.route!='ROOM' and (run<=0 or width-2*t<32 or size-width<2*t))):
        raise ValueError('Check room size, corridor clearance, thickness and height (minimum 128).')
    staged=deepcopy(project)
    if not staged.decks:staged.add_deck(decks[0])
    base=spec.z
    identity=FrozenJSON.capture(spec.parameters()).fingerprint
    x,y=spec.x,spec.y
    # Transform the footprint before the native shell, cut and provenance passes.
    def world(a,b):
        a,b=a-spec.x,b-spec.y
        for _ in range(spec.rotation//90):
            a,b=-b,a
        return spec.x+a,spec.y+b

    def node(kind,x,y,w,d):
        i=len(staged.semantic_world.objects)
        points=((x,y),(x+w,y),(x+w,y+d),(x,y+d))
        r=spec.bevel
        if r and kind=='ROOM':
            if 2*r+2*t>=min(w,d) or r<2*t or spec.facets not in (1,2):
                raise ValueError('Leave a longer straight wall or reduce corner size.')
            corners=[(x+r,y),(x+w-r,y),(x+w,y+r),(x+w,y+d-r),
                     (x+w-r,y+d),(x+r,y+d),(x,y+d-r),(x,y+r)]
            if spec.facets==2:
                q=r/4
                for index,pt in reversed(list(enumerate(((x+w-q,y+q),(x+w-q,y+d-q),
                                          (x+q,y+d-q),(x+q,y+q))))):
                    corners.insert(2*index+2,pt)
            points=corners
        obj=SemanticObject('layout:'+identity+str(i),f'{kind.title()} {i+1}',kind,spec.deck,
            footprint=tuple(world(a,b) for a,b in points),base_z=base,height=spec.height,
            thickness=t,construction='HOLLOW',properties={'geometry_closed':True,'material':'textures/common/caulk','layout':spec.parameters()})
        if i:
            staged.semantic_world.relationships.append(dict(kind='OPENING_BOUNDARY',source_id=obj.id,
                target_id=staged.semantic_world.objects[-1].id,relationship='EXACT'))
        staged.semantic_world.objects.append(obj)
    if spec.depth and (spec.route!='ROOM' or spec.depth<=2*t):
        raise ValueError('Invalid room depth.')
    node('ROOM',x,y,size,spec.depth or size)
    for dx,dy in LAYOUT_ROUTES[spec.route]:
        if spec.route in ROUTES and spec.seed%2:
            dy = -dy
        delta=(size-width)/2
        if dx:node('CORRIDOR',x+(size if dx>0 else -run),y+delta,run,width)
        else:node('CORRIDOR',x+delta,y+(size if dy>0 else -run),width,run)
        x+=dx*(size+run)
        y+=dy*(size+run)
        node('ROOM',x,y,size,size)
    service=PhysicalCommitService()
    proposal=service.propose(staged,scope=CommitScope.READY_OBJECTS)
    if not proposal.can_commit:
        raise ValueError('Layout blocked by semantic or physical validation.')
    if spec.bevel:
        if spec.route!='ROOM':
            raise ValueError("Use a single room for shaped corners.")
        from dmd.core.geometry import create_convex_prism_brush
        group=proposal.units[0].physical_object
        ring=staged.semantic_world.objects[0].footprint
        cx=sum(p[0] for p in ring)/len(ring)
        cy=sum(p[1] for p in ring)/len(ring)
        inside=[(a+(t if a<cx else -t),b+(t if b<cy else -t)) for a,b in ring]
        # Corresponding corners are translated on both local axes. Diagonal
        # returns are thicker than the nominal thickness of cardinal walls.
        walls=[create_convex_prism_brush([ring[i-1],ring[i],inside[i],inside[i-1]],
                                         base,base+spec.height,'textures/common/caulk')
               for i in range(len(ring))]
        if len(group.brushes)!=2+len(walls) or group.properties['brush_roles'][:2]!=['FLOOR','CEILING']:
            raise ValueError("This shell cannot use grid-aligned corner returns.")
        group.brushes=(*group.brushes[:2],*walls)
        service._validate_generated_physical(group)
        geo=ProjectSpatialGeometry()
        if any(geo.intersects(b,c) for j,b in enumerate(walls) for c in walls[:j]):
            raise ValueError("Corner returns overlap.")
    result=service.commit(staged,proposal)
    pairs={frozenset((o['source_semantic_id'],o['target_semantic_id'])) for o in staged.physical_world.openings}
    required={frozenset((r['source_id'],r['target_id'])) for r in staged.semantic_world.relationships}
    if pairs!=required or len(pairs)!=len(staged.semantic_world.objects)-1:
        raise ValueError('Incomplete Room–Corridor connections.')
    ctx=capture_context(staged,scope=SemanticScope.DECK,deck_id=spec.deck,grid_step=grid)
    geo=ProjectSpatialGeometry()
    queries=SpatialQueries(ctx,geo)
    for opening in staged.physical_world.openings:
        probe=GeneratedCandidate.from_brush('passage',ctx.sources,create_box_brush(*opening['bounds']))
        if queries.unoccupied(probe).state is not ConstraintState.SATISFIED:
            raise ValueError('Physical passage obstructed.')
    wires=[]
    for i,brush in enumerate(staged.physical_world.brushes()):
        candidate=GeneratedCandidate.from_brush(str(i),ctx.sources,brush)
        if queries.on_grid(candidate).state is not ConstraintState.SATISFIED:
            raise ValueError('Layout planes do not align with Grid. Check wall thickness and offsets.')
        metrics=PlaneSolidService().analyze(brush).metrics
        wires.append(PreviewWireframe(str(i),metrics.vertices,metrics.edges))
    if reservations:
        _validate_site(project,staged,spec,grid,reservations)
    return staged,proposal,result,PreviewFrame(identity,tuple(wires))


def has_site(project):
    return bool(project.semantic_world.objects or project.semantic_world.relationships
                or project.physical_world.objects or project.physical_world.openings
                or project.imported_meshes or any(project.physical_world.extensions.values()))


def _validate_site(project, local, spec, grid, reservations):
    """Reserve the entire new room/corridor interiors as well as their shells."""
    from .authoring import display_kind
    from .generative_spatial import capture_query_data
    from .validation import validate_project
    validate_project(project)
    if project.imported_meshes:
        raise ValueError("Mesh occupancy cannot be certified. Use a site without imported meshes.")
    if project.physical_world.extensions.get("dmd.brush-replica"):
        raise ValueError("Open a regular project to place a layout.")
    # A Deck is organizational. Its current members do not bound future additions.
    context = capture_context(local,scope=SemanticScope.DECK,deck_id=spec.deck,grid_step=grid)
    # Reject invalid geometry even at a distance. Only omit whole groups
    # strictly outside the closed envelope from this local occupancy snapshot.
    from copy import copy
    scoped=copy(project)
    scoped.physical_world=copy(project.physical_world)
    scoped.physical_world.objects=[]
    limits=[(min(pt[i] for o in local.semantic_world.objects for pt in o.footprint),
             max(pt[i] for o in local.semantic_world.objects for pt in o.footprint)) for i in (0,1)]
    geo=ProjectSpatialGeometry()
    for group in project.physical_world.objects:
        boxes=[geo.bounds(b) for b in group.brushes]
        if any(b.max_x>=limits[0][0] and b.min_x<=limits[0][1] and
               b.max_y>=limits[1][0] and b.min_y<=limits[1][1] for b in boxes):
            scoped.physical_world.objects.append(group)
    inventory = capture_query_data(scoped,project.semantic_world.objects,reservations)
    geo = ProjectSpatialGeometry()
    queries = SpatialQueries(replace(context,query_data=inventory),geo)
    occupied = []
    for obj in project.semantic_world.objects:
        kind = display_kind(obj.kind)
        if kind in ("ROOM","CORRIDOR","SOLID","VOID","VERTICAL_CONNECTOR"):
            if not obj.footprint or obj.height<=0 or not obj.properties.get("geometry_closed",True):
                raise ValueError("Unresolved space or open source. Check "+obj.name)
            occupied.extend(geo.region_solids(obj.footprint,obj.base_z,obj.height))
    for record in project.physical_world.extensions.get("org.doom-map-designer.void-reservations-v1",()):
        occupied.extend(geo.region_solids(record["footprint"],record["base_z"],record["height"]))
    from .technical_authoring import TECHNICAL_KEY, validate_player_placement
    for entity in project.physical_world.extensions.get(TECHNICAL_KEY,()):
        if validate_player_placement(local,entity):
            raise ValueError("The layout would obstruct Player Spawn.")
    for obj in local.semantic_world.objects:
        # Presets consist of axis-aligned rectangular footprints after a quarter-turn.
        # Use each actual prism, never the envelope of the complete route.
        solids = geo.region_solids(obj.footprint,obj.base_z-obj.thickness,obj.height+2*obj.thickness)
        for solid in solids:
            candidate=GeneratedCandidate.from_brush(obj.id,(),solid)
            for check,reason in ((queries.respects_openings,"Opening blocked or unresolved."),
                                 (queries.unoccupied,"Existing physical geometry or invalid obstacle."),
                                 (queries.on_grid,"Move the origin or dimensions to the active grid.")):
                if check(candidate).state is not ConstraintState.SATISFIED:
                    raise ValueError(reason)
            if reservations is not None and queries.respects_reservations(candidate).state is not ConstraintState.SATISFIED:
                raise ValueError("Connector reservation blocked or unavailable.")
            if any(geo.intersects(solid,other) for other in occupied):
                raise ValueError("Existing architectural space or Void. Move the preset.")
        # Fail closed if a future generation strategy extends beyond its site.
        for group in local.physical_world.objects:
            if group.semantic_object_id!=obj.id:continue
            for brush in group.brushes:
                if len(solids)!=1 or geo.subtract(brush,solids[0]):
                    raise ValueError("Cannot certify the full shell within this preset.")


def _identities(project):
    from .physical_editing import PhysicalEditingService
    editing = PhysicalEditingService()
    for obj in project.semantic_world.objects:
        yield obj.id
    for obj in project.physical_world.objects:
        yield obj.id
        yield from editing.brush_ids(obj)
    for record in (*project.semantic_world.relationships,*project.physical_world.openings):
        for k in ("id","candidate_id"):
            if record.get(k):yield record[k]


def place_layout(project,spec,grid,reservations=None,*,preview_only=False):
    """Append one independently sealed instance to a detached document."""
    from .model import DMDProject
    from .validation import validate_project
    if not has_site(project):
        raise ValueError("Choose New Layout for an empty project.")
    if (project.decks or spec.deck!="default") and not any(d.id==spec.deck for d in project.decks):
        raise ValueError("Create or select a destination Deck before placing this layout.")
    template = DMDProject(project.identity, decks=deepcopy(project.decks),
                          coordinate_system=project.coordinate_system,authoring_profile=deepcopy(project.authoring_profile))
    for key in ("shared_boundary_policy","same_type_overlap_policy","m14_15_coprocessor_mode"):
        if key in project.extensions:template.extensions[key]=deepcopy(project.extensions[key])
    local,proposal,result,frame = stage_layout(template,spec,grid)
    ids = list(_identities(local))
    if len(set(ids))!=len(ids) or set(ids).intersection(_identities(project)):
        raise ValueError("This layout instance already exists. Choose a new position.")
    _validate_site(project,local,spec,grid,reservations)
    if preview_only:
        from copy import copy
        staged=copy(project)
        staged.editor_state=deepcopy(project.editor_state)
        staged.decks=list(project.decks)
        staged.semantic_world=copy(project.semantic_world)
        staged.physical_world=copy(project.physical_world)
        for part,fields in ((staged.semantic_world,("objects","relationships")),
                            (staged.physical_world,("objects","openings"))):
            for field in fields:setattr(part,field,list(getattr(part,field)))
    else:
        staged=deepcopy(project)
    if not staged.decks:staged.add_deck(deepcopy(local.decks[0]))
    staged.semantic_world.objects.extend(local.semantic_world.objects)
    staged.semantic_world.relationships.extend(local.semantic_world.relationships)
    staged.physical_world.objects.extend(local.physical_world.objects)
    staged.physical_world.openings.extend(local.physical_world.openings)
    validate_project(staged)
    preserved=tuple(o.id for o in project.physical_world.objects)
    return (staged,replace(proposal,preserved_physical_ids=preserved),
            replace(result,preserved_ids=preserved),frame)


def regenerate_layout(project,spec,grid,reservations=None):
    # Only replace a pristine, complete generated site. Reproduce its previous
    # shape independently and compare the full authoritative records first.
    if not project.semantic_world.objects:
        raise ValueError('No layout to regenerate.')
    old=project.semantic_world.objects[0].properties.get('layout')
    if not old or old.get('deck')!=spec.deck:
        raise ValueError('Choose the original layout Deck.')
    clean=deepcopy(project)
    clean.semantic_world.objects.clear()
    clean.semantic_world.relationships.clear()
    clean.physical_world.objects.clear()
    clean.physical_world.openings.clear()
    expected=stage_layout(clean,Layout(**old),grid,reservations)[0]
    from dmd.persistence import serialize_project
    if serialize_project(expected)!=serialize_project(project):
        raise ValueError('Layout differs from its generated state. Preserve edits or added geometry.')
    return stage_layout(clean,spec,grid,reservations)
