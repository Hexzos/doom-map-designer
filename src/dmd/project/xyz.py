"""Immutable selection and rigid geometry shared by inspection and manual edits."""
from dataclasses import dataclass, replace
from math import isfinite, remainder
from hashlib import sha256
from types import SimpleNamespace

from dmd.core.generative.contracts import GeneratedCandidate, FrozenJSON
from dmd.core.generative.spatial import SpatialQueries, ConstraintState, EPSILON
from dmd.persistence import serialize_project
from dmd.project.generative_spatial import ProjectSpatialGeometry, capture_query_data
from dmd.project.physical_editing import PhysicalEditingService, PlaneSolidService

solid = PlaneSolidService()
geo = ProjectSpatialGeometry()


def grid_check(vertices, step):
    """Intersect allowable translations modulo step around the first residue."""
    if (not vertices or not isinstance(step,(int,float)) or isinstance(step,bool)
            or not isfinite(step) or step <= 4*EPSILON
            or any(len(v)!=3 for v in vertices)):
        return 'NOT_EVALUATED', None
    delta = []
    for axis in range(3):
        values = [v[axis] for v in vertices]
        if not all(map(isfinite,values)):
            return 'NOT_EVALUATED', None
        if all(abs(remainder(x,step)) <= EPSILON for x in values):
            delta.append(0.)
            continue
        offsets = [remainder(x-values[0],step) for x in values]
        if max(offsets)-min(offsets) > 2*EPSILON:
            return 'DIMENSIONALLY_INCOMPATIBLE', None
        shift = -remainder(values[0]+(max(offsets)+min(offsets))/2,step)
        if any(abs(remainder(x+shift,step)) > EPSILON for x in values):
            return 'NOT_EVALUATED', None
        delta.append(shift)
    return ('TRANSLATION_COMPATIBLE' if any(delta) else 'GRID_ALIGNED'),tuple(delta)


def revision(project):
    return sha256(serialize_project(project).encode()).hexdigest()


@dataclass(frozen=True)
class Selection:
    document: str
    version: str
    keys: tuple
    pieces: tuple
    source: FrozenJSON
    vertices: tuple

    @property
    def bounds(self):
        return tuple(fn(axis) for fn in (min,max) for axis in zip(*self.vertices))

    @property
    def size(self):
        b = self.bounds
        return tuple(b[i+3]-b[i] for i in range(3))

    def pivot(self, mode):
        b = self.bounds
        return {'Minimum':b[:3], 'Maximum':b[3:],
                'Center':tuple((b[i]+b[i+3])/2 for i in range(3))}[mode]

    def transform(self, pivot, delta=(0,0,0), axis='Z', degrees=0, size=None):
        if axis not in ('X','Y','Z') or degrees not in (0,90,180,270):
            raise ValueError('Choose a cardinal rotation.')
        if not all(isfinite(v) for v in (*pivot,*delta)):
            raise ValueError('Enter finite coordinates.')
        result = []
        for piece in self.pieces:
            b = piece.to_brush()
            if size is not None:
                normals = {(p.a,p.b,p.c) for p in b.planes}
                if len(self.pieces)!=1 or len(b.planes)!=6 or normals != {
                        tuple(sign if j==i else 0 for j in range(3))
                        for sign in (-1,1) for i in range(3)}:
                    raise ValueError('Resize needs one rectangular, axis-aligned brush.')
                if len(size)!=3 or any(not isfinite(x) or x<=0 for x in size):
                    raise ValueError('All three dimensions must be positive.')
                for i,p in enumerate(b.planes):
                    n = (p.a,p.b,p.c)
                    j = next(k for k in range(3) if n[k])
                    distance = (-p.d-n[j]*pivot[j])*(size[j]/self.size[j]-1)
                    b = solid.moved_face(b,i,distance)
            if degrees:
                b = solid.rotated(b,degrees,axis,pivot)
            if any(delta):
                b = solid.translated(b,*delta)
            result.append(GeneratedCandidate.from_brush(piece.id,(),b))
        return replace(self,pieces=tuple(result),vertices=vertices(result))

    def verify_source(self, project, path):
        ref = self.source.read()['reference']
        if not ref or self.document != project.identity.id or self.version != revision(project):
            raise ValueError('Reference document changed. Extract the selection again.')
        if sha256(path.read_bytes()).hexdigest() != ref['sha256']:
            raise ValueError('Source MAP changed. Review the reference before reuse.')

    def normalize(self, pivot):
        return self.transform(pivot,tuple(-x for x in pivot)),tuple(pivot)


def vertices(pieces):
    return tuple(v for p in pieces for v in geo.vertices(p.to_brush()))


def extract(project, ids):
    wanted = set(ids)
    if not wanted:
        raise ValueError('Select a brush or group in 3D to begin.')
    keys, pieces, records = [], [], []
    service = PhysicalEditingService()
    seen = set()
    for obj in project.physical_world.objects:
        bids = service.brush_ids(obj)
        for ident in (obj.id,*bids):
            if ident in seen:
                raise ValueError('Ambiguous component identity. Check the project.')
            seen.add(ident)
        for i,bid in enumerate(bids):
            if bid not in wanted and obj.id not in wanted:
                continue
            keys.append((obj.id,bid,i))
            pieces.append(GeneratedCandidate.from_brush(bid,(),obj.brushes[i]))
            records.append(dict(owner=obj.semantic_object_id,deck=obj.properties.get('deck_id'),
                                **{k:v for k,v in obj.properties.items() if k.startswith('map_')}))
    if not pieces or wanted-seen:
        raise ValueError('Select physical brushes only. Re-select any missing pieces.')
    ref = project.physical_world.extensions.get('dmd.brush-replica')
    return Selection(project.identity.id,revision(project),tuple(keys),tuple(pieces),
                     FrozenJSON.capture(dict(reference=ref,records=records)),vertices(pieces))


def validate_edit(project, original, proposed, grid, reservations=None):
    if original.source.read()['reference'] is not None:
        raise ValueError('Reference preview only. The source cannot be changed.')
    if original.keys != proposed.keys or original.version != revision(project):
        raise ValueError('Document changed. Select the brushes again.')
    if original.pieces == proposed.pieces:
        raise ValueError('Adjust a value to preview a change.')
    objects = {o.id:o for o in project.physical_world.objects}
    for oid,bid,i in original.keys:
        obj = objects[oid]
        PhysicalEditingService().assert_component_editable(obj,bid)
        props = obj.properties
        if (obj.semantic_object_id or obj.import_session_id or props.get('provenance')!='MANUAL_PHYSICAL'
                or props.get('map_class') or props.get('physical_manual_divergence')
                or any(props.get(k) for k in ('generation','structural_replacement','physical_locked',
                                               'affected_semantic_ids','physical_group_transform_revision'))):
            raise ValueError('Only independent manual brushes can be edited. Use Surface Shaping for built walls.')
    if grid_check(proposed.vertices,grid)[0]!='GRID_ALIGNED':
        raise ValueError('Vertices miss the grid. Adjust the size, pivot or position.')
    data = capture_query_data(project,project.semantic_world.objects,reservations).read()
    selected = {(oid,i) for oid,_,i in original.keys}
    for obj in objects.values():
        anchor = obj.properties.get('anchor_origin')
        if anchor and (obj.id in {oid for oid,_ in selected} or
                       any(oid == anchor['support'][0] and idx == anchor['support'][2] for oid,idx in selected)):
            raise ValueError("This edit would affect an anchored copy or its support.")
    # Do not separate a manual component from an existing structural contact.
    for oid,_,index in original.keys:
        brush = objects[oid].brushes[index]
        bounds = geo.bounds(brush)
        for group in objects.values():
            if not group.semantic_object_id:
                continue
            for other in group.brushes:
                ob = geo.bounds(other)
                if all(getattr(bounds,'min_'+a) <= getattr(ob,'max_'+a)+EPSILON and
                       getattr(ob,'min_'+a) <= getattr(bounds,'max_'+a)+EPSILON for a in 'xyz'):
                    raise ValueError('This brush touches built architecture. Use a structural tool.')
    data['physical_brushes'] = [r for r in data['physical_brushes']
                               if (r['object_id'],r['brush_index']) not in selected]
    validate_destination(project, proposed, grid, reservations, data, original)


def validate_destination(project, proposed, grid, reservations, data=None, original=None):
    if data is None:
        data = capture_query_data(project,project.semantic_world.objects,reservations).read()
    q = SpatialQueries(SimpleNamespace(query_data=FrozenJSON.capture(data),grid_step=grid),geo)
    spaces = [o for o in project.semantic_world.objects if o.kind in ('ROOM','CORRIDOR')]
    for i,p in enumerate(proposed.pieces):
        if spaces:
            from dmd.project.generative_context import capture_context
            from dmd.core.generative.contracts import SemanticScope
            for space in spaces:
                ctx = capture_context(project,scope=SemanticScope.SELECTED,deck_id=space.deck_id,
                                      source_ids=(space.id,),grid_step=grid)
                scope = SpatialQueries(ctx,geo)
                if all(scope.within_scope(part).state == ConstraintState.SATISFIED
                       for part in ((original.pieces[i],p) if original else (p,))):
                    break
            else:
                raise ValueError('Keep each manual brush inside its original room or corridor.')
        if original and p.surfaces != original.pieces[i].surfaces:
            raise ValueError('Surface mapping changed. Cancel and retry.')
        checks = [(q.on_grid,'Vertices miss the grid. Adjust the size, pivot or position.'),
                  (q.respects_openings,'Opening blocked or unresolved. Move away from the passage.'),
                  (q.unoccupied,'Occupied space or invalid obstacle. Move or reduce the selection.')]
        if reservations is not None:
            checks.append((q.respects_reservations,'Reserved space. Choose another position.'))
        for check,message in checks:
            if check(p).state != ConstraintState.SATISFIED:
                raise ValueError(message)
        if any(geo.intersects(p.to_brush(),prev.to_brush()) for prev in proposed.pieces[:i]):
            raise ValueError('Selected brushes overlap.')
