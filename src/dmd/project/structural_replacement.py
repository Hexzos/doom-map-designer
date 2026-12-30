"""Explicit component identity adapter for the existing generative transaction."""
from copy import deepcopy
from dataclasses import asdict
import re

from dmd.core.generative.contracts import FrozenJSON
from dmd.core.generative.spatial import SpatialQueries, ConstraintState
from dmd.project.generative_spatial import ProjectSpatialGeometry
from dmd.project.physical_editing import PlaneSolidService, PhysicalSafetyStatus


def is_wall_role(role):
    return isinstance(role,str) and re.fullmatch(r'WALL(?:_[0-9]+)?',role) is not None


def selected_structural_brush(context):
    from dmd.core.geometry import Brush,Plane,SurfaceState
    info=context.constraints.read().get('structural_replacement')
    if not info:raise ValueError('SHAPING_SELECT_EXACT_COMPONENT')
    raw=info['group']['brushes'][info['index']]
    brush=Brush([Plane(**p) for p in raw['planes']],raw['material'],[SurfaceState(**s) for s in raw['surfaces']])
    return info,brush,ProjectSpatialGeometry().bounds(brush)


def structural_target(project, target):
    """Resolve (PhysicalObject ID, Brush ID); never guess from a group or bounds."""
    if len(target) != 2:
        raise ValueError('STRUCTURE_SELECT_EXACT_COMPONENT')
    group_id, brush_id = target
    groups = [o for o in project.physical_world.objects if o.id == group_id]
    if len(groups) != 1:
        raise ValueError('STRUCTURE_GROUP_MISSING')
    group = groups[0]; props = group.properties
    if len(group.brushes) >= 128:
        raise ValueError('STRUCTURE_GROUP_COMPLEXITY_LIMIT')
    if (props.get('provenance') != 'GENERATED_PHYSICAL' or props.get('generation') or
            props.get('physical_manual_divergence') or props.get('physical_group_transform_revision',0) or
            props.get('physical_locked') or props.get('physical_group_state') in ('GENERATED_MODIFIED','MANUALLY_MODIFIED','GENERATED_TRANSFORMED')):
        raise ValueError('STRUCTURE_MANUAL_OR_GENERATED_SET_CONFLICT')
    ids = props.get('brush_ids',[]); roles = props.get('brush_roles',[])
    if len(ids) != len(group.brushes) or len(roles) != len(ids) or len(set(ids)) != len(ids) or ids.count(brush_id) != 1:
        raise ValueError('STRUCTURE_COMPONENT_ID_INVALID')
    index = ids.index(brush_id); role = roles[index]
    if role not in ('FLOOR','CEILING') and not is_wall_role(role):
        raise ValueError('STRUCTURE_REQUIRES_FLOOR_CEILING_OR_WALL')
    owner = project.semantic_world.get(group.semantic_object_id)
    if owner.kind not in ('ROOM','CORRIDOR') or owner.deck_id != props.get('deck_id'):
        raise ValueError('STRUCTURE_OWNER_OR_DECK_INVALID')
    brush = group.brushes[index]
    report = PlaneSolidService().analyze(brush)
    if report.status is PhysicalSafetyStatus.BLOCKED:
        raise ValueError('STRUCTURE_ORIGINAL_UNSAFE')
    if props.get('structural_replacement'):
        from dmd.project.generation_regeneration import installed_fingerprint
        detached = deepcopy(group); expected = detached.properties['structural_replacement'].pop('installed_fingerprint',None)
        if expected != installed_fingerprint(detached):
            raise ValueError('STRUCTURE_CONTENT_CONFLICT')
    return group, index, role


def prepare_structural_unit(project, generation, context):
    """Assemble the same group, preserving every unselected brush and property."""
    from dmd.project.physical_commit import ProposedPhysicalUnit, ProposalState
    from dmd.project.revisions import authoring_revision
    from dmd.project.model import new_id
    from dmd.project.generation_regeneration import installed_fingerprint
    info = context.constraints.read()['structural_replacement']
    group,index,role = structural_target(project, tuple(info['target']))
    if asdict(group) != info['group']:
        # JSON snapshots normalize tuples to lists.
        if FrozenJSON.capture(asdict(group)).read() != info['group']:
            raise ValueError('STRUCTURE_CONTENT_STALE')
    if generation.origin.relevant_revision != context.relevant_revision:
        raise ValueError('STRUCTURE_CONTEXT_STALE')
    candidates = generation.result.candidates
    if is_wall_role(role):
        from dmd.project.wall_shaping import selected_wall,check_wall_patch,wall_constraints
        wall=selected_wall(context)
    else:
        from dmd.project.floor_ceiling import selected_slab
        _,slab,slab_bounds=selected_slab(context)
    if not candidates or len(candidates) > 8:
        raise ValueError('STRUCTURE_COMPLEXITY_LIMIT')
    geometry = ProjectSpatialGeometry(); queries = SpatialQueries(context,geometry)
    for candidate in candidates:
        if tuple(s.semantic_id for s in candidate.sources) != (group.semantic_object_id,):
            raise ValueError('STRUCTURE_OWNER_INVALID')
        report=wall_constraints(context,candidate) if is_wall_role(role) else queries.evaluate(candidate)
        if report.state is not ConstraintState.SATISFIED:
            raise ValueError('STRUCTURE_CONSTRAINT_FAILED')
        if is_wall_role(role):
            check_wall_patch(wall,candidate.to_brush())
            continue
        bounds=geometry.bounds(candidate.to_brush())
        touching=abs(bounds.min_z-slab_bounds.max_z)<1e-7 if role=='FLOOR' else abs(bounds.max_z-slab_bounds.min_z)<1e-7
        if not touching or bounds.min_x<slab_bounds.min_x or bounds.max_x>slab_bounds.max_x or bounds.min_y<slab_bounds.min_y or bounds.max_y>slab_bounds.max_y:
            raise ValueError('STRUCTURE_REQUIRES_SUPPORTED_INWARD_PATCH')
    # Existing slab is retained byte-for-value, not reclassified as new geometry.
    # Only added interior volume is subject to current scope/grid requirements.
    brushes = (deepcopy(group.brushes[index]),) + tuple(c.to_brush() for c in candidates)
    for i,brush in enumerate(brushes):
        if any(geometry.intersects(brush,other) for other in brushes[i+1:]):
            raise ValueError('STRUCTURE_CANDIDATE_COLLISION')
    resize = generation.result.generator_id == 'dmd.wall_thickness'
    if resize:
        from dmd.project.wall_shaping import thickened_wall
        if not is_wall_role(role) or len(candidates) != 1:
            raise ValueError('WALL_SINGLE_COMPONENT_REQUIRED')
        brushes = (thickened_wall(wall, generation, candidates[0]),)
    updated = deepcopy(group)
    updated.brushes = deepcopy(group.brushes[:index] + brushes + group.brushes[index+1:])
    new_ids = [info['target'][1]] if resize else [new_id('brush') for _ in brushes]
    updated.properties['brush_ids'][index:index+1] = new_ids
    updated.properties['brush_roles'][index:index+1] = [role]*len(brushes)
    updated.properties['structural_replacement'] = {
        'proposal_id':generation.id,'generator_id':generation.result.generator_id,
        'generator_version':generation.result.generator_version,'parameters':generation.result.parameters.read(),
        'context_revision':context.relevant_revision,'replaced_brush_id':info['target'][1],
        'installed_brush_ids':new_ids,'role':role,'owner':group.semantic_object_id,
        'surface_policy':'PRESERVE_ORIGINAL; NEW_PARALLEL_FACES_INHERIT_BY_NORMAL',
    }
    if resize:
        updated.properties['structural_replacement']['surface_policy'] = 'MOVE_INTERIOR_PLANE_KEEP_FACES'
    updated.properties['structural_replacement']['installed_fingerprint'] = installed_fingerprint(updated)
    owner = project.semantic_world.get(group.semantic_object_id)
    return ProposedPhysicalUnit(owner.id,'rebuild:'+owner.id,ProposalState.REPLACED,updated,
                                authoring_revision(owner),owner.construction,owner.deck_id)
