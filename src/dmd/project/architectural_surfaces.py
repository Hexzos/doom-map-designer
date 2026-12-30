"""Read-only support within one verified structural group. No inferred ownership."""
from dataclasses import dataclass, replace

from dmd.core.generative.contracts import FrozenJSON, GeneratedCandidate, GeneratorContext
from dmd.core.generative.spatial import SpatialQueries
from .generative_spatial import ProjectSpatialGeometry
from .structural_elements import require_support
from .structural_replacement import is_wall_role, selected_structural_brush
from .wall_shaping import selected_wall


def _intervals(b):
    return ((b.min_x, b.max_x), (b.min_y, b.max_y), (b.min_z, b.max_z))


def _plane(context):
    info, brush, bounds = selected_structural_brush(context)
    if is_wall_role(info['role']):
        face = selected_wall(context)[2]
        return 'WALL', face.axis, face.sign, face.plane
    if info['role'] in ('FLOOR', 'CEILING'):
        sign = 1 if info['role'] == 'FLOOR' else -1
        if any((p.a, p.b, p.c) == (0, 0, sign) for p in brush.planes):
            return info['role'], 2, sign, bounds.max_z if sign == 1 else bounds.min_z
    raise ValueError('UNRESOLVED_SUPPORT_PLANE')


@dataclass(frozen=True)
class SupportSurface:
    context: GeneratorContext
    owner: str
    deck: str
    role: str
    axis: int
    sign: int
    coordinate: float
    pieces: tuple[GeneratedCandidate, ...]  # selected piece first
    unresolved: tuple[str, ...]

    @property
    def queries(self):
        # Structural snapshots omit the selected brush for replacement.
        # Additive occupancy must include it, including its original identity.
        context = self.context
        if context.query_data is not None:
            data = context.query_data.read()
            info = context.constraints.read()['structural_replacement']
            group, index = info['group'], info['index']
            data['physical_brushes'].append(dict(
                id=f"{group['id']}/brush/{index}", object_id=group['id'], brush_index=index,
                geometry=group['brushes'][index], owner=self.owner,
                brush_roles=info['role'], brush_ids=info['target'][1]))
            data['physical_brushes'].sort(key=lambda r: (r['object_id'], r['brush_index']))
            context = replace(context, query_data=FrozenJSON.capture(data))
        return SpatialQueries(context, ProjectSpatialGeometry())

    @property
    def openings(self):
        if self.context.query_data is None:
            return None
        return tuple(FrozenJSON.capture(o) for o in self.context.query_data.read()['openings']
                     if self.owner in (o.get('source_semantic_id'), o.get('target_semantic_id')))

    def check_contact(self, box):
        """Only rectangular decorations. Full placement still requires generator validation."""
        geo = ProjectSpatialGeometry()
        if len(box.planes) != 6 or len({(p.a,p.b,p.c) for p in box.planes
                                       if sorted(map(abs,(p.a,p.b,p.c))) == [0,0,1]}) != 6:
            raise ValueError('RECTANGULAR_CONTACT_REQUIRED')
        spans = _intervals(geo.bounds(box))
        selected = _intervals(geo.bounds(self.pieces[0].to_brush()))
        if abs(spans[self.axis][int(self.sign < 0)] - self.coordinate) > 1e-7 or any(
                min(a[1], b[1]) <= max(a[0], b[0])
                for i, (a, b) in enumerate(zip(selected, spans)) if i != self.axis):
            raise ValueError('WALL_PATCH_OUTSIDE_SUPPORTED_FACE')
        anchor = self.role if self.axis == 2 else (
            f"WALL_{'XY'[self.axis]}_{'MIN' if self.sign > 0 else 'MAX'}")
        require_support(box, anchor, self.pieces, geo)


def resolve_surface(context):
    info, brush, _ = selected_structural_brush(context)
    group = info['group']
    props = group['properties']
    plane = _plane(context)
    pieces = [GeneratedCandidate.from_brush(info['target'][1], context.sources, brush)]
    unresolved = []
    for i, (bid, role) in enumerate(zip(props['brush_ids'], props['brush_roles'])):
        if i == info['index'] or ('WALL' if is_wall_role(role) else role) != plane[0]:
            continue
        # Necessary condition only. Skip off-plane siblings before orientation CSG.
        _, axis, sign, coordinate = plane
        normal = tuple(sign if k == axis else 0 for k in range(3))
        if not any((p['a'], p['b'], p['c']) == normal and p['d'] == -sign * coordinate
                   for p in group['brushes'][i]['planes']):
            continue
        # Orientation reads only this brush, the source scope and opening intents.
        # Keep original references in the result, never publish the temporary view.
        part = dict(info, index=0, target=[group['id'], bid], role=role,
                    group={'brushes': [group['brushes'][i]]})
        sibling = replace(context, constraints=FrozenJSON.capture({'structural_replacement': part}))
        try:
            if _plane(sibling) == plane:
                other = selected_structural_brush(sibling)[1]
                pieces.append(GeneratedCandidate.from_brush(bid, context.sources, other))
        except ValueError:
            unresolved.append(bid)
    return SupportSurface(context, group['semantic_object_id'], props['deck_id'],
                          *plane, tuple(pieces), tuple(unresolved))
