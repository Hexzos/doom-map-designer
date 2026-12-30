"""Explicit vector repairs and local passage cutters for PhysicalCommit."""
from copy import deepcopy
from dataclasses import dataclass
from math import dist, hypot, atan2, degrees, isfinite

from dmd.core.footprint import Footprint2D, Point2D
from dmd.core.geometry import Brush, create_convex_prism_brush
from .boundary_connections import _edges, _shared, _sub, _cross, _point_segment
from .generative_spatial import ProjectSpatialGeometry

EPS = 1e-5
CONTRACT = 'LOCAL_PASSAGE_V1'
PRESETS = dict(Service=(48,96), Standard=(64,112), Wide=(96,112),
               Industrial=(128,128), Cargo=(192,160), Hangar=(256,192))


def shift(p, v, scale):
    return tuple(x + y*scale for x,y in zip(p,v))


@dataclass(frozen=True)
class Repair:
    edge: int
    wall: int
    points: tuple
    segment: tuple
    cost: float
    solution: str
    gap: float


def options(room, corridor, grid):
    """Intersect both side rays with a finite wall. Never move the far end."""
    if not grid or grid < 0 or len(corridor.footprint) != 4:
        raise ValueError('Choose a four-sided corridor and a positive Grid.')
    if room.deck_id != corridor.deck_id or room.base_z != corridor.base_z:
        raise ValueError('Use the same Deck and floor elevation.')
    for obj in (room,corridor):
        Footprint2D(points=[Point2D(*p) for p in obj.footprint]).validate()
    from .resolved_construction import _intersection_t
    winding = Footprint2D(points=[Point2D(*p) for p in room.footprint]).signed_area
    found = []
    pts = corridor.footprint
    for i,(a,b) in enumerate(_edges(pts)):
        x,y = pts[i-1],pts[(i+2)%4]
        if dist(a,b) > max(dist(a,x), dist(b,y)) + EPS:
            continue
        for j,(u,v) in enumerate(_edges(room.footprint)):
            wall = _sub(v,u)
            # The unchanged end must approach the outside of this wall.
            # A ray can also hit the far edge after passing through the room.
            if any(_cross(wall,_sub(q,u))*winding >= 0 for q in (x,y)):
                continue
            ends = []
            moves = []
            for p,q in ((a,x),(b,y)):
                ray = _sub(p,q)
                det = _cross(ray,wall)
                if abs(det)<EPS:
                    break
                t = _cross(_sub(u,p),wall)/det
                hit = shift(p,ray,t)
                # Preserve an existing exact contact even on a finer source grid.
                snapped = tuple(p) if dist(p,hit)<EPS else tuple(round(c/grid)*grid for c in hit)
                if t <= -1 or dist(hit,snapped)>EPS or dist(p,hit)>512:
                    break
                ends.append(snapped)
                moves.append(t*hypot(*ray))
            if len(ends)!=2 or dist(*ends)<EPS:
                continue
            shared = _shared(*ends,u,v)
            if not shared or shared[2]<dist(*ends)-EPS:
                continue
            new = list(pts)
            new[i],new[(i+1)%4] = ends
            cost = sum(map(abs,moves))
            mode = ('Direct' if cost<EPS else 'Trim' if max(moves)<=EPS else
                    'Fill gap' if min(map(abs,moves))<EPS else
                    'Extend' if min(moves)>=0 else 'Adapter')
            gap = 0.0 if _intersection_t(a,b,u,v) is not None else min(
                _point_segment(p,start,end)[0] for p,start,end in
                ((a,u,v),(b,u,v),(u,a,b),(v,a,b)))
            found.append(Repair(i,j,tuple(new),tuple(ends),cost,mode,gap))
    return sorted(found,key=lambda r:(round(r.gap,6),r.cost,r.edge,r.wall))


def passage(room,corridor,rel):
    width,height,offset = (float(rel[k]) for k in ('width','height','offset'))
    a,b = rel['segment']
    length = dist(a,b)
    if not all(map(isfinite,(width,height,offset,length))) or min(width,height)<=0:
        raise ValueError('Invalid opening dimensions.')
    if room.kind!='ROOM' or corridor.kind!='CORRIDOR' or length<EPS:
        raise ValueError('Invalid passage owners or segment.')
    for obj in (room,corridor):
        if not any(s and abs(s[2]-length)<EPS for s in
                   (_shared(a,b,u,v) for u,v in _edges(obj.footprint))):
            raise ValueError('Contact changed. Review surfaces.')
    if room.base_z != corridor.base_z or room.deck_id!=corridor.deck_id:
        raise ValueError('Different elevations or Decks.')
    depth = max(room.thickness,corridor.thickness)
    available = length-2*(depth+abs(offset))
    if width>available+EPS or height>min(room.height,corridor.height):
        raise ValueError(f'Clear span limit {available:.1f}, height {min(room.height,corridor.height):g}. Reduce size or offset.')
    vec = _sub(b,a)
    t = tuple(c/length for c in vec)
    n = (-t[1],t[0])
    center = shift(a,t,length/2+offset)
    line = [shift(center,t,s*width/2) for s in (-1,1)]
    quad = [shift(line[i],n,s*depth) for i,s in ((0,-1),(1,-1),(1,1),(0,1))]
    z = room.base_z
    brush = create_convex_prism_brush(quad,z,z+height,room.properties.get('material','textures/common/caulk'))
    geo = ProjectSpatialGeometry()
    box = geo.bounds(brush)
    record = dict(rel, type='PASSAGE', source_semantic_id=corridor.id,target_semantic_id=room.id,
                  source=corridor.name,target=room.name,candidate_id=rel['id'],
                  bounds=[box.min_x,box.min_y,z,box.max_x,box.max_y,z+height],
                  angle=degrees(atan2(*reversed(vec)))%180,opening_line=list(map(list,line)),
                  contact_axis='local',physical_csg='LOCAL_WALL')
    return brush,record


def cut_shell(shell,cutters):
    geo = ProjectSpatialGeometry()
    for cutter in cutters:
        walls = []
        for wall in shell.wall_brushes:
            parts = geo.subtract(wall,cutter) if geo.intersects(wall,cutter) else [wall]
            for part in parts:
                if part is not wall:
                    # Retain the first surface (original before coincident cut face).
                    keep = []
                    for i,plane in enumerate(part.planes):
                        if not any(max(abs(getattr(plane,k)-getattr(part.planes[j],k))
                                       for k in "abcd")<1e-8 for j in keep):
                            keep.append(i)
                    part = Brush([part.planes[i] for i in keep],part.material,
                                 [part.surfaces[i] for i in keep])
                geo.vertices(part)
                if geo.intersects(part,cutter):
                    raise ValueError('Passage remains blocked.')
                walls.append(part)
        shell.wall_brushes = walls
    return shell


def pending_dimensions(obj):
    return (all(isfinite(x) for x in (obj.height,obj.thickness))
            and not obj.properties.get('extrusion_configured') and not obj.generated_object_ids
            and min(obj.height,obj.thickness)==0)


def prepare(project, rid, cid, repair, grid, width=64, height=112, offset=0):
    from .physical_commit import PhysicalCommitService, CommitScope
    staged = deepcopy(project)
    world = staged.semantic_world
    room,corridor = world.get(rid),world.get(cid)
    if room.kind!='ROOM' or corridor.kind!='CORRIDOR' or repair not in options(room,corridor,grid):
        raise ValueError('Check the selected surfaces again.')
    if any(not isfinite(x) or x%grid for x in (width,height,offset)):
        raise ValueError(f'Use local dimensions in Grid {grid:g} steps.')
    for obj in (room,corridor):
        if obj.generated_object_ids or any(obj.properties.get(k) for k in ('locked','protected','read_only','curves','geometry_locked')):
            raise ValueError('Built or protected source. Review in Build.')
    pair = {rid,cid}
    if any(o.semantic_object_id in pair for o in project.physical_world.objects):
        raise ValueError('Built geometry protected. Use Build.')
    for r in world.relationships:
        if {r.get('source_id'),r.get('target_id')}==pair and r.get('kind')=='OPENING_BOUNDARY' and r.get('contract')!='SVG_AUTHORING_V2':
            raise ValueError('Authored opening protected.')
    from . import edited_properties, ensure_authoring_editable
    from .boundary_connections import BoundaryConnectionService
    from dmd.core.world_coordinates import require_world_points
    ensure_authoring_editable(staged,corridor)
    ensure_authoring_editable(staged,room)
    require_world_points(repair.points)
    if len(set(repair.points)) != 4:
        raise ValueError('Degenerate end.')
    for other in world.objects:
        if other.id in pair or other.deck_id!=room.deck_id:
            continue
        for edge in _edges(other.footprint):
            for old in _edges(corridor.footprint):
                contact = _shared(*old,*edge)
                if contact and not any(_shared(*new,*edge)==contact for new in _edges(repair.points)):
                    raise ValueError('Existing contact protected.')
    from .extrusion_workflow import DEFAULT_HEIGHT_PRESET, DEFAULT_WALL_THICKNESS, preset, inferred_construction
    defaults = []
    if not room.deck_id and not corridor.deck_id:
        from dmd.core.deck_region import DEFAULT_DECK
        if not staged.decks:
            staged.add_deck(deepcopy(DEFAULT_DECK))
        if len(staged.decks)!=1:
            raise ValueError('Assign both shapes to the same Deck before connecting.')
        room.deck_id = corridor.deck_id = staged.decks[0].id
        defaults.append('Assign both shapes to ' + staged.decks[0].name)
    for obj in (room,corridor):
        if pending_dimensions(obj):
            obj.height = obj.height or preset(DEFAULT_HEIGHT_PRESET).value
            obj.thickness = obj.thickness or DEFAULT_WALL_THICKNESS
            obj.construction = inferred_construction(obj)
            obj.properties = edited_properties(obj,'CONNECT_DIMENSIONS')
            defaults.append(f'{obj.name}: {obj.height:g} high, {obj.thickness:g} thick')
        elif min(obj.height,obj.thickness)<=0:
            raise ValueError(f'{obj.name}: set positive height and wall thickness in Extrude.')
    corridor.properties = edited_properties(corridor,'CONNECT')
    corridor.footprint = repair.points
    BoundaryConnectionService().refresh_project(staged)
    geo = ProjectSpatialGeometry()
    solids = geo.region_solids(repair.points,corridor.base_z,corridor.height)
    def blocked(others):
        return any(geo.intersects(s,o) for s in solids for o in others)
    if blocked(project.physical_world.brushes()):
        raise ValueError('Physical obstacle in corridor.')
    for obj in world.objects:
        if obj.id!=cid and len(obj.footprint)>=3 and obj.height>0:
            if blocked(geo.region_solids(obj.footprint,obj.base_z,obj.height)):
                raise ValueError('Proposed corridor would intersect '+obj.name+'. Try another wall or adjust the end.')
    rel = dict(id=f'passage:{cid}:{rid}',contract=CONTRACT,kind='OPENING_BOUNDARY',
               source_id=cid,target_id=rid,relationship='EXACT',segment=list(map(list,repair.segment)),
               width=width,height=height,offset=offset)
    cutter,record = passage(room,corridor,rel)
    world.relationships.append(rel)
    probe = deepcopy(staged)
    service = PhysicalCommitService()
    proposal = service.propose(probe,scope=CommitScope.READY_OBJECTS)
    if not proposal.can_commit:
        reason = next((item.message for item in proposal.diagnostics if item.severity=='ERROR'), 'Check the Deck and extrusion settings.')
        raise ValueError('Preview extrusion blocked. '+reason)
    service.commit(probe,proposal)
    if not all(any(o['id']==existing['id'] for o in probe.physical_world.openings)
               for existing in project.physical_world.openings):
        raise ValueError('Existing passage would be lost.')
    if not any(o['id']==rel['id'] for o in probe.physical_world.openings):
        raise ValueError('No physical opening. Review the contact.')
    if any(geo.intersects(cutter,b) for b in probe.physical_world.brushes()):
        raise ValueError('Blocked passage. Reduce width or change offset.')
    record["defaults"] = defaults
    return staged,record


def inspect(project, selection=None):
    """Explicit check. Never called by the extrusion path."""
    world = project.semantic_world
    result = []
    for obj in world.objects:
        if selection is not None and obj.id not in selection:
            continue
        if obj.kind not in ('ROOM','CORRIDOR'):
            continue
        pts = obj.footprint
        if len(set(map(tuple,pts)))!=len(pts) or len(pts)<3:
            result.append(('ERROR','Use at least three distinct vertices. Remove duplicates.', (obj.id,)))
            continue
        try:
            Footprint2D(points=[Point2D(*p) for p in pts]).validate()
        except ValueError as exc:
            result.append(('ERROR',str(exc),(obj.id,)))
            continue
        if pending_dimensions(obj):
            result.append(('UNCHECKED','Extrusion dimensions pending. Preview to review defaults.',(obj.id,)))
        elif min(obj.height,obj.thickness)<=0:
            for label,value in [('Height',obj.height),('Wall thickness',obj.thickness)]:
                if value<=0:
                    result.append(('ERROR',f'{label} is {value:g}. Set a positive value in Extrude.',(obj.id,)))
            continue
        links = [r for r in world.relationships if obj.id in (r.get('source_id'),r.get('target_id'))
                 and r.get('kind')=='OPENING_BOUNDARY']
        if not links or (obj.kind=='CORRIDOR' and len(links)<2):
            result.append(('WARNING','Free end' if obj.kind=='CORRIDOR' else 'Isolated room',(obj.id,)))
        if obj.kind!='CORRIDOR':
            continue
        for room in world.objects:
            if room.kind!='ROOM' or room.deck_id!=obj.deck_id:
                continue
            pair = (obj.id,room.id)
            link = next((r for r in sorted(links,key=lambda r:r.get("contract")!=CONTRACT) if room.id in (r.get('source_id'),r.get('target_id'))),None)
            opening = next((o for o in project.physical_world.openings if
                            {o.get('source_semantic_id'),o.get('target_semantic_id')}==set(pair)),None)
            if opening:
                if link and link.get('contract')==CONTRACT:
                    try:
                        cutter,_ = passage(room,obj,link)
                        if any(ProjectSpatialGeometry().intersects(cutter,b) for b in project.physical_world.brushes()):
                            result.append(('ERROR','Blocked passage',pair))
                        else:
                            result.append(('VALID','Recorded cut clear',pair))
                    except ValueError as exc:
                        result.append(('UNCHECKED',str(exc),pair))
                else:
                    result.append(('UNCHECKED','Physical opening recorded · protected',pair))
            elif link:
                result.append(('WARNING' if obj.generated_object_ids else 'UNCHECKED','No physical opening yet',pair))
            else:
                try:
                    if options(room,obj,1):
                        result.append(('SUGGESTION','Review potential contact',pair))
                except ValueError:
                    result.append(('UNCHECKED','Check elevation and profile',pair))
    for o in project.physical_world.objects:
        if not o.semantic_object_id and (selection is None or o.id in selection):
            result.append(('UNCHECKED','Physical only · protected',(o.id,)))
    return result


def diagonal_intents(world):
    """Derived cuts only for exact diagonal end contacts in the resolved copy."""
    explicit = {frozenset((r['source_id'],r['target_id'])) for r in world.relationships
                if r.get('contract') == CONTRACT}
    for rel in world.relationships:
        if rel.get('contract')!='SVG_AUTHORING_V2' or not rel.get('opening_eligible'):
            continue
        segment = rel.get('shared_segment')
        if not segment or min(map(abs,_sub(*segment)))<EPS:
            continue
        pair = frozenset((rel['source_id'],rel['target_id']))
        if pair in explicit:
            continue
        objs = [world.get(k) for k in pair]
        if {o.kind for o in objs} != {'ROOM','CORRIDOR'}:
            continue
        corridor,room = sorted(objs,key=lambda o:o.kind)
        a,b = segment
        if not any(abs(dist(x,y)-dist(a,b))<EPS and _shared(x,y,a,b)
                   for x,y in _edges(corridor.footprint)):
            continue
        yield dict(id=f'passage:{corridor.id}:{room.id}',contract=CONTRACT,
                   kind='OPENING_BOUNDARY',source_id=corridor.id,target_id=room.id,
                   relationship='EXACT',segment=list(map(list,segment)),
                   width=PRESETS['Standard'][0],height=PRESETS['Standard'][1],offset=0)
