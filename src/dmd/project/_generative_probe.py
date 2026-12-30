"""Internal contract demonstration only; not registered in any public UI."""

from dataclasses import replace
from hashlib import sha256
from typing import Mapping

from dmd.core.generative.contracts import (
    GeneratedCandidate, GeneratorContext, GeneratorDiagnostic, GeneratorResult,
    SemanticScope, ValidationState,
)
from dmd.core.generative.parameters import (
    GeneratorParameters, ParameterSpec, ParameterValidation, Scalar, normalize_parameters,
)
from dmd.core.generative.registry import GeneratorDefinition
from dmd.core.generative.spatial import ConstraintState, QueryState, SpatialQueries
from dmd.core.geometry import create_box_brush
from dmd.project.physical_editing import PlaneSolidService, PhysicalSafetyStatus
from dmd.project.generative_spatial import ProjectSpatialGeometry


class InternalBoxProbe:
    """One diagnostic box, with existing Brush geometry and validation."""

    definition = GeneratorDefinition(
        "dmd.internal.box_probe", "1.1.0",
        (ParameterSpec("size_steps", int, 1, 1, 4),
         ParameterSpec("height_scale", float, 1.0, 0.25, 4.0),
         ParameterSpec("material", str, "textures/common/caulk",
                       choices=("textures/common/caulk", "textures/common/nodraw")),
         ParameterSpec("minimum_clearance", float, 0.0, 0, 65536)),
        (SemanticScope.SELECTED,),
    )

    def validate_parameters(self, values: Mapping[str, Scalar]) -> ParameterValidation:
        return normalize_parameters(self.definition.parameters, values)

    def prepare_context(self, context: GeneratorContext) -> GeneratorContext:
        diagnostics = list(context.diagnostics)
        objects = context.semantic_objects.read()
        if len(objects) != 1 or len(context.sources) != 1:
            diagnostics.append(GeneratorDiagnostic("PROBE_REQUIRES_ONE_SOURCE", "Select one Room, Corridor or Solid."))
        elif objects[0]["kind"].upper() not in {"ROOM", "CORRIDOR", "SOLID"} or not objects[0]["footprint"]:
            diagnostics.append(GeneratorDiagnostic("UNSUPPORTED_SOURCE", "Probe requires a volume footprint."))
        return replace(context, diagnostics=tuple(diagnostics))

    def generate(self, context: GeneratorContext, parameters: GeneratorParameters, seed: int) -> GeneratorResult:
        key = "|".join((self.definition.id, self.definition.version, context.relevant_revision,
                        str(seed), parameters.values.text))
        digest = sha256(key.encode("utf-8")).hexdigest()
        queries = SpatialQueries(context, ProjectSpatialGeometry())
        bounds = queries.region_bounds(context.sources[0].semantic_id)
        if bounds.state is QueryState.UNAVAILABLE:
            return GeneratorResult(self.definition.id, self.definition.version, context.relevant_revision,
                                   seed, parameters.values, context.sources, diagnostics=bounds.diagnostics,
                                   validation=ValidationState.NOT_EVALUATED)
        x, y = bounds.value.min_x, bounds.value.min_y
        # Whole grid increments, not a new quantizer. Seed affects this tiny probe.
        x += (int(digest[:8], 16) % 4) * context.grid_step
        size = parameters["size_steps"] * context.grid_step
        z = bounds.value.min_z
        brush = create_box_brush(x, y, z, x + size, y + size,
                                 z + size * parameters["height_scale"], parameters["material"])
        safety = PlaneSolidService().analyze(brush)
        diagnostics = list(context.diagnostics)
        if safety.status is PhysicalSafetyStatus.BLOCKED:
            diagnostics.append(GeneratorDiagnostic(safety.code, safety.message))
        candidate = GeneratedCandidate.from_brush("candidate:" + digest, context.sources, brush)
        report = queries.evaluate(candidate, minimum_clearance=parameters["minimum_clearance"])
        for item in report.evaluations:
            diagnostics.extend(item.diagnostics)
            diagnostics.append(GeneratorDiagnostic("CONSTRAINT_" + item.name.upper(), item.state.value,
                               "INFO" if item.state is ConstraintState.SATISFIED else "WARNING"))
        state = ValidationState.VALID
        if report.state is ConstraintState.NOT_EVALUATED:
            state = ValidationState.NOT_EVALUATED
        if report.state is ConstraintState.VIOLATED or any(d.severity == "ERROR" for d in diagnostics):
            state = ValidationState.INVALID
        return GeneratorResult(
            self.definition.id, self.definition.version, context.relevant_revision,
            seed, parameters.values, context.sources,
            (candidate,) if state is ValidationState.VALID else (), tuple(diagnostics), state,
        )
