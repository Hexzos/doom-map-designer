"""Reference Box Array: canonical row-major boxes, existing convex validation."""

from dataclasses import replace, asdict
from hashlib import sha256

from dmd.core.generative.contracts import FrozenJSON, GeneratedCandidate, GeneratorDiagnostic, GeneratorResult, SemanticScope, ValidationState
from dmd.core.generative.parameters import ParameterSpec, normalize_parameters
from dmd.core.generative.registry import GeneratorDefinition
from dmd.core.generative.spatial import SpatialQueries, QueryState, ConstraintState
from dmd.core.geometry import create_box_brush
from dmd.project.generative_spatial import ProjectSpatialGeometry


class BoxArray:
    definition = GeneratorDefinition("dmd.box_array", "1.0.0", (
        ParameterSpec("rows", int, 2, 1, 16),
        ParameterSpec("columns", int, 2, 1, 16),
        ParameterSpec("width", float, 16., 0.001, 65536),
        ParameterSpec("depth", float, 16., 0.001, 65536),
        ParameterSpec("height", float, 16., 0.001, 65536),
        ParameterSpec("spacing_x", float, 16., 0, 65536),
        ParameterSpec("spacing_y", float, 16., 0, 65536),
        ParameterSpec("orientation", int, 0, choices=(0, 90, 180, 270)),
        ParameterSpec("offset_x", float, 0., -65536, 65536),
        ParameterSpec("offset_y", float, 0., -65536, 65536),
        ParameterSpec("offset_z", float, 0., -65536, 65536),
        ParameterSpec("jitter_steps", int, 0, 0, 8),
        ParameterSpec("minimum_clearance", float, 0., 0, 65536),
        ParameterSpec("role", str, "SOLID", choices=("SOLID",)),
        ParameterSpec("grid_alignment", str, "REQUIRE", choices=("REQUIRE",)),
    ), (SemanticScope.SELECTED,))

    def validate_parameters(self, values):
        return normalize_parameters(self.definition.parameters, values)

    def prepare_context(self, context):
        records = context.semantic_objects.read()
        diagnostics = list(context.diagnostics)
        if len(context.sources) != 1 or len(records) != 1 or records[0]["kind"].upper() not in {"ROOM", "CORRIDOR", "SOLID"}:
            diagnostics.append(GeneratorDiagnostic("ARRAY_REQUIRES_ONE_VOLUME", "Select one Room, Corridor or Solid."))
        return replace(context, diagnostics=tuple(diagnostics))

    def generate(self, context, parameters, seed):
        p = parameters
        diagnostics = list(context.diagnostics)
        candidates = []
        state = ValidationState.VALID
        queries = SpatialQueries(context, ProjectSpatialGeometry())
        bounds = queries.region_bounds(context.sources[0].semantic_id)
        if p["rows"] * p["columns"] > 64:
            diagnostics.append(GeneratorDiagnostic("ARRAY_LIMIT", "At most 64 boxes per proposal."))
            state = ValidationState.INVALID
        elif bounds.state is not QueryState.RESOLVED:
            diagnostics.extend(bounds.diagnostics)
            state = ValidationState.NOT_EVALUATED
        else:
            width, depth = p["width"], p["depth"]
            if p["orientation"] in (90, 270):
                width, depth = depth, width
            # Orientation is per box; rows and columns retain world X/Y axes.
            # Opposite orientations are geometrically equivalent for solid boxes.
            identity = "|".join((self.definition.id, self.definition.version, context.relevant_revision,
                                 p.values.text, str(seed)))
            for row in range(p["rows"]):
                for column in range(p["columns"]):
                    digest = sha256(f"{identity}|{row}|{column}".encode()).hexdigest()
                    jitter = p["jitter_steps"]
                    random_key = sha256(f"{seed}|{row}|{column}".encode()).digest()
                    dx = (int.from_bytes(random_key[:4], "big") % (2 * jitter + 1) - jitter) * context.grid_step
                    dy = (int.from_bytes(random_key[4:8], "big") % (2 * jitter + 1) - jitter) * context.grid_step
                    x = bounds.value.min_x + p["offset_x"] + column * (width + p["spacing_x"]) + dx
                    y = bounds.value.min_y + p["offset_y"] + row * (depth + p["spacing_y"]) + dy
                    z = bounds.value.min_z + p["offset_z"]
                    brush = create_box_brush(x, y, z, x + width, y + depth, z + p["height"], "textures/common/caulk")
                    candidate = GeneratedCandidate.from_brush("candidate:" + digest, context.sources, brush)
                    report = queries.evaluate(candidate, minimum_clearance=p["minimum_clearance"])
                    diagnostics.extend(d for e in report.evaluations for d in e.diagnostics)
                    if report.state is ConstraintState.VIOLATED:
                        state = ValidationState.INVALID
                    elif report.state is ConstraintState.NOT_EVALUATED and state is ValidationState.VALID:
                        state = ValidationState.NOT_EVALUATED
                    candidates.append(candidate)
            geometry = ProjectSpatialGeometry()
            for index, first in enumerate(candidates):
                for second in candidates[index + 1:]:
                    if geometry.intersects(first.to_brush(), second.to_brush()):
                        diagnostics.append(GeneratorDiagnostic("CANDIDATE_COLLISION", f"{first.id}, {second.id}"))
                        state = ValidationState.INVALID
            # Reuse the same clearance query against a detached candidate inventory.
            for index, first in enumerate(candidates):
                payload = context.query_data.read()
                payload["physical_brushes"] = [{"id": c.id, "object_id": c.id,
                    "geometry": asdict(c.to_brush())} for c in candidates[index + 1:]]
                peers = SpatialQueries(replace(context, query_data=FrozenJSON.capture(payload)), geometry)
                report = peers.clearance(first, p["minimum_clearance"])
                if report.state is not ConstraintState.SATISFIED:
                    diagnostics.extend(report.diagnostics)
                    diagnostics.append(GeneratorDiagnostic("ARRAY_PAIR_CLEARANCE", report.state.value))
                    state = ValidationState.INVALID
        return GeneratorResult(self.definition.id, self.definition.version, context.relevant_revision, seed,
                               p.values, context.sources, tuple(candidates) if state is ValidationState.VALID else (),
                               tuple(diagnostics), state)


def preset_parameters(grid_step):
    """One curated configuration, normalized by the same generator as Advanced."""
    return {"rows": 2, "columns": 2, "width": float(grid_step), "depth": float(grid_step),
            "height": float(grid_step), "spacing_x": float(grid_step), "spacing_y": float(grid_step)}
