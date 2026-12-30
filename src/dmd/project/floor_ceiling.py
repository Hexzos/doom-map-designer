"""One orthogonal inward shaping operation for an explicitly selected slab."""
from dataclasses import replace
from hashlib import sha256

from dmd.core.generative.contracts import GeneratedCandidate, GeneratorDiagnostic, GeneratorResult, SemanticScope, ValidationState
from dmd.core.generative.parameters import ParameterSpec, normalize_parameters
from dmd.core.generative.registry import GeneratorDefinition
from dmd.core.generative.spatial import SpatialQueries, ConstraintState
from dmd.core.geometry import Brush, Plane, SurfaceState, create_box_brush
from dmd.project.generative_spatial import ProjectSpatialGeometry


def selected_slab(context):
    info=context.constraints.read().get('structural_replacement')
    if not info:raise ValueError('SHAPING_SELECT_EXACT_FLOOR_OR_CEILING')
    if info['role'] not in ('FLOOR','CEILING'):
        raise ValueError('SHAPING_SELECT_EXACT_FLOOR_OR_CEILING')
    raw=info['group']['brushes'][info['index']]
    brush=Brush([Plane(**p) for p in raw['planes']],raw['material'],[SurfaceState(**s) for s in raw['surfaces']])
    normals={(p.a,p.b,p.c) for p in brush.planes}
    expected={(1,0,0),(-1,0,0),(0,1,0),(0,-1,0),(0,0,1),(0,0,-1)}
    if len(brush.planes)!=6 or normals!=expected:
        raise ValueError('SHAPING_REQUIRES_AXIS_ALIGNED_RECTANGULAR_SLAB')
    return info,brush,ProjectSpatialGeometry().bounds(brush)


class FloorCeilingShaping:
    definition=GeneratorDefinition('dmd.floor_ceiling','1.0.0',(
        ParameterSpec('offset_x',float,32.,0,65536),
        ParameterSpec('offset_y',float,32.,0,65536),
        ParameterSpec('width',float,64.,0.001,65536),
        ParameterSpec('depth',float,64.,0.001,65536),
        ParameterSpec('height',float,16.,0.001,1024),
    ),(SemanticScope.SELECTED,))

    def validate_parameters(self,values):return normalize_parameters(self.definition.parameters,values)

    def prepare_context(self,context):
        diagnostics=list(context.diagnostics)
        try:selected_slab(context)
        except ValueError as exc:diagnostics.append(GeneratorDiagnostic(str(exc),str(exc)))
        if len(context.sources)!=1:diagnostics.append(GeneratorDiagnostic('SHAPING_ONE_OWNER','Select one structural component.'))
        return replace(context,diagnostics=tuple(diagnostics))

    def generate(self,context,parameters,seed):
        info,slab,b=selected_slab(context);p=parameters
        x=b.min_x+p['offset_x'];y=b.min_y+p['offset_y']
        z=b.max_z if info['role']=='FLOOR' else b.min_z-p['height']
        brush=create_box_brush(x,y,z,x+p['width'],y+p['depth'],z+p['height'],slab.material)
        # Orthogonal parallel faces use the original world-aligned mapping by normal.
        surfaces={(v.a,v.b,v.c):s for v,s in zip(slab.planes,slab.surfaces)}
        brush=brush.with_surfaces([surfaces[(v.a,v.b,v.c)] for v in brush.planes])
        identity=sha256((context.relevant_revision+p.values.text+self.definition.version).encode()).hexdigest()
        candidate=GeneratedCandidate.from_brush('shaping:'+identity,context.sources,brush)
        report=SpatialQueries(context,ProjectSpatialGeometry()).evaluate(candidate)
        diagnostics=list(context.diagnostics)+[d for e in report.evaluations for d in e.diagnostics]
        if x+p['width']>b.max_x or y+p['depth']>b.max_y:
            diagnostics.append(GeneratorDiagnostic('SHAPING_OUTSIDE_SLAB','Patch must remain above/below the selected slab.'))
        state=ValidationState.VALID if report.state is ConstraintState.SATISFIED else (ValidationState.INVALID if report.state is ConstraintState.VIOLATED else ValidationState.NOT_EVALUATED)
        if any(d.severity=='ERROR' for d in diagnostics):state=ValidationState.INVALID
        return GeneratorResult(self.definition.id,self.definition.version,context.relevant_revision,seed,p.values,
                               context.sources,(candidate,) if state is ValidationState.VALID else (),tuple(diagnostics),state)
