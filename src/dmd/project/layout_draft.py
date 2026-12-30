"""Single-floor native drafts. Physical validation runs only on an isolated copy."""
from copy import deepcopy
from dataclasses import dataclass, asdict
from dmd.core.generative.architecture_patterns import PATTERNS, STYLES, compose

from dmd.core.deck_region import DEFAULT_DECK
from dmd.core.world_coordinates import require_world_points
from dmd.project import dmd_created_properties
from dmd.project.model import SemanticObject
from dmd.project.modular_layout import has_site
from dmd.project.physical_commit import PhysicalCommitService, CommitScope

@dataclass(frozen=True)
class Draft:
    pattern: str = 'Linear'
    seed: int = 17
    size: int = 320
    width: int = 96
    x: int = 0
    y: int = 0
    turn: int = 0
    style: str = 'Mixed'


def generate(project, spec, grid):
    if has_site(project):
        raise ValueError('Start on a blank canvas. Existing work is protected.')
    if grid <= 0 or 16 % grid or any(v % grid for v in (spec.x, spec.y)):
        raise ValueError('Use a Grid dividing 16 and align the pivot to it.')
    if (spec.size not in (256, 320, 448) or spec.width not in (96, 128)
            or spec.turn not in range(4) or not 0 <= spec.seed < 2**31
            or spec.pattern not in PATTERNS or spec.style not in STYLES):
        raise ValueError('Unsupported layout parameters.')
    p = deepcopy(project)
    if not p.decks:
        p.add_deck(DEFAULT_DECK)
    deck = next((d for d in p.decks if d.id == p.editor_state.get('active_deck_id')), p.decks[0])
    if (deck.reference_z or 0) % grid: raise ValueError("Align Deck elevation to Grid.")
    composition = compose(spec.pattern,spec.style,spec.size,spec.width,spec.seed)
    rooms = []
    world = p.semantic_world

    def rotate(x, y):
        for _ in range(spec.turn):
            x, y = -y, x
        return x + spec.x, y + spec.y

    def add(kind, bounds):
        x, y, u, v = bounds
        points = tuple(rotate(a,b) for a,b in ((x,y),(u,y),(u,v),(x,v)))
        require_world_points(points)
        if any(abs(k)>32768 for pt in points for k in pt):
            raise ValueError('Move the whole plan closer to the origin.')
        index = len(world.objects)+1
        props = dmd_created_properties()
        props.update(geometry_closed=True, semantic_resolved=True,
                     material='textures/common/caulk', draft_origin=asdict(spec))
        obj = SemanticObject(f'draft:{spec.seed}:{index}', f'{kind.title()} {index}',
                             kind, deck.id, footprint=points, height=192,
                             base_z=deck.reference_z or 0, thickness=16, construction='HOLLOW', properties=props)
        world.objects.append(obj)
        return obj

    for room in composition.rooms:
        x,y = room.center
        a,b = room.half_size
        node = add('ROOM',(x-a,y-b,x+a,y+b))
        node.properties.update(draft_role=room.role,draft_composition=composition.name)
        rooms.append(node)
    for i,j,width in composition.passages:
        first,second = composition.rooms[i],composition.rooms[j]
        x,y = first.center
        u,v = second.center
        a,b = first.half_size
        c,e = second.half_size
        w = width//2
        bounds = (x+a,y-w,u-c,y+w) if y==v else (x-w,y+b,x+w,v-e)
        if bounds[2]<=bounds[0] or bounds[3]<=bounds[1]:
            raise ValueError('No viable run. Increase spacing.')
        passage = add('CORRIDOR',bounds)
        for room in (rooms[i],rooms[j]):
            world.relationships.append(dict(kind='OPENING_BOUNDARY', source_id=passage.id,
                                            target_id=room.id, relationship='EXACT'))
    probe = deepcopy(p)
    service = PhysicalCommitService()
    proposal = service.propose(probe, scope=CommitScope.READY_OBJECTS)
    if not proposal.can_commit or len(proposal.units)!=len(world.objects):
        raise ValueError('Extrusion check failed. Change size or seed.')
    service.commit(probe,proposal)
    pairs = {frozenset((o['source_semantic_id'],o['target_semantic_id'])) for o in probe.physical_world.openings}
    if pairs != {frozenset((o['source_id'],o['target_id'])) for o in world.relationships}:
        raise ValueError('A passage is incomplete. Change the layout.')
    return p
