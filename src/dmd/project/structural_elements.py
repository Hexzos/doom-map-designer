"""Small additive structural compositions over the existing M17 pipeline.

Support is geometric contact, not a claim of engineering strength. Coordinates
are world coordinates; no shell components are replaced or reclassified.
"""
from dataclasses import replace
from hashlib import sha256

from dmd.core.generative.contracts import GeneratedCandidate, GeneratorDiagnostic, GeneratorResult, SemanticScope, ValidationState
from dmd.core.generative.parameters import ParameterSpec, normalize_parameters
from dmd.core.generative.registry import GeneratorDefinition
from dmd.core.generative.spatial import SpatialQueries, QueryState, ConstraintState
from dmd.core.geometry import create_box_brush, SurfaceState
from dmd.project.generative_spatial import ProjectSpatialGeometry


def component_boxes(p):
    """Stable component order; boxes share the established primitive builder."""
    x, y, z = p['x'], p['y'], p['z']
    width, depth, height = p['width'], p['depth'], p['height']
    if p['element'] == 'PILLAR':
        extents = [(0, 0, 0, width, depth, height)]
    elif p['element'] == 'BEAM':
        extents = [(0, 0, 0, width, depth, height)]
    else:
        t = p['thickness']
        if width <= 2*t or height <= t:
            raise ValueError('ASSEMBLY_DIMENSIONS: span must exceed two posts and height must exceed beam thickness.')
        if p['anchor'] != 'FLOOR':
            raise ValueError('ASSEMBLY_ANCHOR: two-post assembly requires Floor contact.')
        extents = [(0, 0, 0, t, depth, height-t),
                   (width-t, 0, 0, width, depth, height-t),
                   (0, 0, height-t, width, depth, height)]
    brushes = []
    for a,b,c,d,e,f in extents:
        if p['element'] != 'PILLAR' and p['axis'] == 'Y':
            a,b,d,e = b,a,e,d
        brush = create_box_brush(x+a, y+b, z+c, x+d, y+e, z+f, p['material'])
        surface = SurfaceState(material=p['material'])
        surface.validate()
        brush.surfaces = [surface for _ in brush.planes]
        brushes.append(brush)
    return tuple(brushes)


def require_support(brush, anchor, inventory, geometry):
    """Prove full face contact via a thin external slab and existing CSG union.

256 inventory brushes, 256 fragments, 2048 subtraction operations bound work.
The slab is validation-only and never becomes authoring geometry.
"""
    if anchor == 'FREE':
        return
    if len(inventory) > 256:
        raise ValueError('SUPPORT_BUDGET: at most 256 captured brushes for support evaluation.')
    b = geometry.bounds(brush)
    lo = [b.min_x, b.min_y, b.min_z]
    hi = [b.max_x, b.max_y, b.max_z]
    axis, positive = {'FLOOR': (2,False), 'CEILING': (2,True),
                      'WALL_X_MIN': (0,False), 'WALL_X_MAX': (0,True),
                      'WALL_Y_MIN': (1,False), 'WALL_Y_MAX': (1,True)}[anchor]
    if positive:
        lo[axis] = hi[axis]; hi[axis] += .01
    else:
        hi[axis] = lo[axis]; lo[axis] -= .01
    fragments = (create_box_brush(*lo, *hi),)
    operations = 0
    for item in inventory:
        remaining = []
        for fragment in fragments:
            operations += 1
            if operations > 2048:
                raise ValueError('SUPPORT_BUDGET: support coverage not evaluated within operation budget.')
            remaining.extend(geometry.subtract(fragment, item.to_brush()))
            if len(remaining) > 256:
                raise ValueError('SUPPORT_BUDGET: support coverage fragmentation limit.')
        fragments = tuple(remaining)
        if not fragments:
            return
    raise ValueError('SUPPORT_INSUFFICIENT: the complete selected contact face needs physical support.')


class StructuralElements:
    definition = GeneratorDefinition('dmd.structural_elements', '1.0.0', (
        ParameterSpec('element', str, 'PILLAR', choices=('PILLAR','BEAM','FRAME')),
        ParameterSpec('x', float, 64., -65536, 65536),
        ParameterSpec('y', float, 64., -65536, 65536),
        ParameterSpec('z', float, 0., -65536, 65536),
        ParameterSpec('width', float, 16., .001, 4096),
        ParameterSpec('depth', float, 16., .001, 4096),
        ParameterSpec('height', float, 64., .001, 4096),
        ParameterSpec('axis', str, 'X', choices=('X','Y')),
        ParameterSpec('thickness', float, 16., .001, 1024),
        ParameterSpec('anchor', str, 'FLOOR', choices=('FREE','FLOOR','CEILING','WALL_X_MIN','WALL_X_MAX','WALL_Y_MIN','WALL_Y_MAX')),
        ParameterSpec('material', str, 'textures/common/caulk'),
    ), (SemanticScope.SELECTED,))

    def validate_parameters(self, values):
        return normalize_parameters(self.definition.parameters, values)

    def prepare_context(self, context):
        diagnostics = list(context.diagnostics)
        records = context.semantic_objects.read()
        if len(context.sources)!=1 or len(records)!=1 or records[0]['kind'].upper() not in {'ROOM','CORRIDOR','SOLID'}:
            diagnostics.append(GeneratorDiagnostic('STRUCTURAL_OWNER', 'Select exactly one Room, Corridor or Solid owner.'))
        if context.query_data is None:
            diagnostics.append(GeneratorDiagnostic('STRUCTURAL_SNAPSHOT', 'Captured physical inventory is required.'))
        else:
            data = context.query_data.read()
            pairs = {frozenset((o.get('source_semantic_id'),o.get('target_semantic_id'))) for o in data['openings']}
            selected = {s.semantic_id for s in context.sources}
            for relation in data['relationships']:
                pair = frozenset((relation.get('source_id'),relation.get('target_id')))
                if relation.get('kind')=='OPENING_BOUNDARY' and pair & selected and pair not in pairs:
                    diagnostics.append(GeneratorDiagnostic('STRUCTURAL_OPENING_UNRESOLVED', 'Materialize the declared Opening before placing structural elements.'))
        return replace(context, diagnostics=tuple(diagnostics))

    def validate_candidates(self, context, parameters, candidates):
        """Independent lifecycle recheck, including shape and support at Accept."""
        try:
            expected = component_boxes(parameters)
            if tuple(c.to_brush() for c in candidates) != expected:
                raise ValueError('STRUCTURAL_COMPONENT_MISMATCH: incomplete or altered composition.')
            geometry = ProjectSpatialGeometry()
            inventory = SpatialQueries(context, geometry).physical_brushes()
            if inventory.state is not QueryState.RESOLVED:
                raise ValueError('STRUCTURAL_INVENTORY_UNAVAILABLE: cannot certify support or occupancy.')
            # For a frame, both posts contact the world; the beam contacts both
            # exact post tops by construction and cannot intersect their volume.
            supported = expected[:2] if parameters['element']=='FRAME' else expected
            for brush in supported:
                require_support(brush, parameters['anchor'], inventory.value, geometry)
            # M17's generic optional reservation requirement defaults to false.
            # This generator must protect every inventory actually supplied,
            # including when a caller hands the lifecycle a forged VALID result.
            if context.query_data.read().get('connector_reservations') is not None:
                queries = SpatialQueries(context, geometry)
                for candidate in candidates:
                    evaluation = queries.respects_reservations(candidate)
                    if evaluation.state is not ConstraintState.SATISFIED:
                        return evaluation.diagnostics or (GeneratorDiagnostic('STRUCTURAL_RESERVATION_UNRESOLVED', 'Reservation protection could not be certified.'),)
            return ()
        except (ValueError, KeyError, TypeError) as exc:
            return (GeneratorDiagnostic('STRUCTURAL_PLACEMENT', str(exc)),)

    @staticmethod
    def plan(context, parameters):
        return component_boxes(parameters)

    def generate(self, context, parameters, seed):
        diagnostics = list(context.diagnostics)
        candidates = ()
        state = ValidationState.VALID
        try:
            brushes = self.plan(context, parameters)
            identity = '|'.join((self.definition.id,self.definition.version,context.relevant_revision,parameters.values.text))
            candidates = tuple(GeneratedCandidate.from_brush('candidate:'+sha256(f'{identity}|{i}'.encode()).hexdigest(),context.sources,brush)
                               for i,brush in enumerate(brushes))
            diagnostics.extend(self.validate_candidates(context, parameters, candidates))
            queries = SpatialQueries(context, ProjectSpatialGeometry())
            data = context.query_data.read()
            for candidate in candidates:
                report = queries.evaluate(candidate, minimum_clearance=0,
                    require_reservations=data.get('connector_reservations') is not None)
                diagnostics.extend(d for e in report.evaluations for d in e.diagnostics)
                if report.state is ConstraintState.VIOLATED:
                    state = ValidationState.INVALID
                elif report.state is ConstraintState.NOT_EVALUATED and state is ValidationState.VALID:
                    state = ValidationState.NOT_EVALUATED
            for i, first in enumerate(brushes):
                for second in brushes[i+1:]:
                    if queries.geometry.intersects(first,second):
                        raise ValueError('STRUCTURAL_INTERNAL_COLLISION')
        except (ValueError, KeyError, TypeError) as exc:
            diagnostics.append(GeneratorDiagnostic('STRUCTURAL_GENERATION', str(exc)))
        if any(d.severity=='ERROR' for d in diagnostics):
            state = ValidationState.INVALID
        return GeneratorResult(self.definition.id,self.definition.version,context.relevant_revision,seed,
            parameters.values,context.sources,candidates if state is ValidationState.VALID else (),tuple(diagnostics),state)
