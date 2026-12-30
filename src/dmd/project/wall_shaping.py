"""Cardinal inward projections; one selected wall piece, no opening reconstruction."""
from dataclasses import dataclass,replace
from hashlib import sha256
from math import isclose

from dmd.core.generative.contracts import GeneratedCandidate,GeneratorDiagnostic,GeneratorResult,SemanticScope,ValidationState
from dmd.core.generative.registry import GeneratorDefinition
from dmd.core.generative.parameters import ParameterSpec,normalize_parameters
from dmd.core.generative.spatial import SpatialQueries,ConstraintState
from dmd.core.geometry import create_box_brush
from dmd.project.generative_spatial import ProjectSpatialGeometry
from dmd.project.structural_replacement import selected_structural_brush,is_wall_role


@dataclass(frozen=True)
class WallFace:
    axis:int
    sign:int
    plane:float
    u_min:float
    u_max:float
    z_min:float
    z_max:float


def _opening_intents(context):
    data=context.query_data.read()
    pairs={frozenset((o.get('source_semantic_id'),o.get('target_semantic_id'))) for o in data['openings']}
    selected={s.semantic_id for s in context.sources}
    for relation in data['relationships']:
        pair=frozenset((relation.get('source_id'),relation.get('target_id')))
        if relation.get('kind')=='OPENING_BOUNDARY' and pair & selected and pair not in pairs:
            raise ValueError('WALL_OPENING_INTENT_WITHOUT_PHYSICAL_VOLUME')


def _box(face,u,z,width,height,depth):
    normal=(face.plane,face.plane+face.sign*depth)
    lo,hi=min(normal),max(normal)
    return create_box_brush(lo,u,z,hi,u+width,z+height) if face.axis==0 else create_box_brush(u,lo,z,u+width,hi,z+height)


def selected_wall(context):
    info,brush,b=selected_structural_brush(context)
    if not is_wall_role(info['role']):raise ValueError('WALL_SELECT_EXACT_WALL_COMPONENT')
    _opening_intents(context)
    normals={(p.a,p.b,p.c) for p in brush.planes}
    if len(brush.planes)!=6 or normals!={(1,0,0),(-1,0,0),(0,1,0),(0,-1,0),(0,0,1),(0,0,-1)}:
        raise ValueError('WALL_REQUIRES_ORTHOGONAL_RECTANGULAR_COMPONENT')
    dx,dy=b.max_x-b.min_x,b.max_y-b.min_y
    if isclose(dx,dy,rel_tol=0,abs_tol=1e-7):raise ValueError('WALL_ORIENTATION_AMBIGUOUS')
    axis=0 if dx<dy else 1
    lo,hi=(b.min_x,b.max_x) if axis==0 else (b.min_y,b.max_y)
    u0,u1=(b.min_y,b.max_y) if axis==0 else (b.min_x,b.max_x)
    queries=SpatialQueries(context,ProjectSpatialGeometry());faces=[]
    # Both side hypotheses are tested against the resolved scope, never labels.
    for sign,plane in ((-1,lo),(1,hi)):
        face=WallFace(axis,sign,plane,u0,u1,b.min_z,b.max_z)
        size=min(1.,(u1-u0)/4,(b.max_z-b.min_z)/4,(hi-lo)/4)
        probe=_box(face,(u0+u1-size)/2,(b.min_z+b.max_z-size)/2,size,size,size)
        candidate=GeneratedCandidate.from_brush('orientation-probe',context.sources,probe)
        if queries.within_scope(candidate).state is ConstraintState.SATISFIED:faces.append(face)
    if len(faces)!=1:raise ValueError('WALL_INTERIOR_DIRECTION_NOT_UNIQUE')
    return info,brush,faces[0]


def check_wall_patch(wall,brush):
    normals={(p.a,p.b,p.c) for p in brush.planes}
    if len(brush.planes)!=6 or normals!={(1,0,0),(-1,0,0),(0,1,0),(0,-1,0),(0,0,1),(0,0,-1)}:
        raise ValueError('WALL_PATCH_MUST_BE_ORTHOGONAL_BOX')
    _,_,face=wall;b=ProjectSpatialGeometry().bounds(brush)
    lo,hi=(b.min_x,b.max_x) if face.axis==0 else (b.min_y,b.max_y)
    u0,u1=(b.min_y,b.max_y) if face.axis==0 else (b.min_x,b.max_x)
    contact=lo if face.sign==1 else hi
    if not isclose(contact,face.plane,rel_tol=0,abs_tol=1e-7) or u0<face.u_min-1e-7 or u1>face.u_max+1e-7 or b.min_z<face.z_min-1e-7 or b.max_z>face.z_max+1e-7:
        raise ValueError('WALL_PATCH_OUTSIDE_SUPPORTED_FACE')


def wall_constraints(context,candidate):
    _opening_intents(context)
    data=context.query_data.read()
    return SpatialQueries(context,ProjectSpatialGeometry()).evaluate(candidate,
        require_reservations=data.get('connector_reservations') is not None)


class WallShaping:
    definition=GeneratorDefinition('dmd.wall_shaping','1.0.0',(
        ParameterSpec('offset_horizontal',float,32.,0,65536),
        ParameterSpec('offset_vertical',float,32.,0,65536),
        ParameterSpec('width',float,64.,0.001,65536),
        ParameterSpec('height',float,32.,0.001,65536),
        ParameterSpec('depth',float,8.,0.001,1024),
    ),(SemanticScope.SELECTED,))

    def validate_parameters(self,values):return normalize_parameters(self.definition.parameters,values)

    def prepare_context(self,context):
        diagnostics=list(context.diagnostics)
        try:selected_wall(context)
        except (ValueError,KeyError,TypeError) as exc:
            messages={
                'WALL_SELECT_EXACT_WALL_COMPONENT':'Select an existing Wall component, not Floor or Ceiling.',
                'WALL_REQUIRES_ORTHOGONAL_RECTANGULAR_COMPONENT':'This operation supports rectangular cardinal wall pieces only.',
                'WALL_ORIENTATION_AMBIGUOUS':'The wall piece has no unique thickness direction.',
                'WALL_INTERIOR_DIRECTION_NOT_UNIQUE':'Cannot determine exactly one inward direction within the selected source.',
                'WALL_OPENING_INTENT_WITHOUT_PHYSICAL_VOLUME':'An associated Opening has no evaluable physical volume. Build or resolve it before shaping this wall.',
            }
            diagnostics.append(GeneratorDiagnostic(str(exc),messages.get(str(exc),str(exc))))
        if len(context.sources)!=1:diagnostics.append(GeneratorDiagnostic('WALL_ONE_OWNER','Select one structural Wall component.'))
        return replace(context,diagnostics=tuple(diagnostics))

    def volume(self,face,p):
        return _box(face,face.u_min+p['offset_horizontal'],face.z_min+p['offset_vertical'],p['width'],p['height'],p['depth'])

    def generate(self,context,parameters,seed):
        wall=selected_wall(context);_,original,face=wall;p=parameters
        brush=self.volume(face,p)
        surfaces={(v.a,v.b,v.c):s for v,s in zip(original.planes,original.surfaces)}
        brush=brush.with_surfaces([surfaces[(v.a,v.b,v.c)] for v in brush.planes])
        identity=sha256((self.definition.id+self.definition.version+context.relevant_revision+p.values.text).encode()).hexdigest()
        candidate=GeneratedCandidate.from_brush('wall:'+identity,context.sources,brush)
        diagnostics=list(context.diagnostics)
        try:check_wall_patch(wall,brush)
        except ValueError as exc:diagnostics.append(GeneratorDiagnostic('WALL_SUPPORT_INVALID',str(exc)))
        report=wall_constraints(context,candidate)
        diagnostics.extend(d for e in report.evaluations for d in e.diagnostics)
        state=ValidationState.VALID if report.state is ConstraintState.SATISFIED else ValidationState.NOT_EVALUATED
        if report.state is ConstraintState.VIOLATED or any(d.severity=='ERROR' for d in diagnostics):state=ValidationState.INVALID
        return GeneratorResult(self.definition.id,self.definition.version,context.relevant_revision,seed,p.values,context.sources,
            (candidate,) if state is ValidationState.VALID else (),tuple(diagnostics),state)


class WallThickness(WallShaping):
    # Validate only the additional volume. Commit moves the original plane.
    definition = GeneratorDefinition('dmd.wall_thickness','1.0.0',(
        ParameterSpec('depth',float,8.,0.001,1024),
    ),(SemanticScope.SELECTED,))

    def volume(self, face, p):
        return _box(face, face.u_min, face.z_min, face.u_max-face.u_min,
                    face.z_max-face.z_min, p['depth'])


def thickened_wall(wall, generation, candidate):
    from dmd.project.physical_editing import PlaneSolidService
    _, original, face = wall
    depth = generation.result.parameters.read()['depth']
    expected = WallThickness().volume(face, {'depth':depth})
    if depth <= 0 or expected.planes != candidate.to_brush().planes:
        raise ValueError('WALL_FULL_FACE_REQUIRED')
    index = next(i for i,p in enumerate(original.planes)
                 if (p.a,p.b)[face.axis] == face.sign)
    return PlaneSolidService().moved_face(original,index,depth)
