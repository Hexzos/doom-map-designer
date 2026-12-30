"""Bounded foundation acceptance; no QApplication, export, or commit."""

from copy import deepcopy
from dataclasses import FrozenInstanceError, asdict, replace
import json
import os
from pathlib import Path
import subprocess
import sys

import pytest

from dmd.core.deck import Deck
from dmd.core.generative.contracts import FrozenJSON, GeneratedCandidate, GeneratorDiagnostic, SemanticScope, ValidationState
from dmd.core.generative.parameters import ParameterSpec, normalize_parameters
from dmd.core.generative.registry import GeneratorRegistry, RegistryError
from dmd.core.geometry import Plane, create_box_brush
from dmd.project._generative_probe import InternalBoxProbe
from dmd.project.generative_context import capture_context
from dmd.project.model import DMDProject, SemanticObject
from dmd.project.semantic_spatial import SemanticSpatialResolver


def project():
    value = DMDProject.new("Foundation", project_id="project:m17-test")
    value.add_deck(Deck("deck:test", "Test", 0, 0))
    value.semantic_world.objects.append(SemanticObject(
        "room:test", "Room", "ROOM", "deck:test", source_id="source:test",
        source_object_id="svg:room", footprint=((0, 0), (128, 0), (128, 128), (0, 128)),
        height=128, thickness=8, construction="HOLLOW",
        properties={"authoring_revision": 3, "geometry_closed": True}))
    return value


def context(value=None, **kwargs):
    options = dict(scope=SemanticScope.SELECTED, deck_id="deck:test", grid_step=16, source_ids=("room:test",))
    options.update(kwargs)
    return capture_context(value or project(), **options)


def execute(ctx=None, values=None, seed=17):
    registry = GeneratorRegistry()
    registry.register(InternalBoxProbe())
    return registry.execute("dmd.internal.box_probe", "1.1.0", ctx or context(), values or {}, seed=seed)


def test_registry_is_explicit_and_exact_versioned():
    registry = GeneratorRegistry()
    generator = InternalBoxProbe()
    registry.register(generator)
    assert registry.get(generator.definition.id, "1.1.0") is generator
    assert registry.definitions() == (generator.definition,)
    assert GeneratorRegistry().definitions() == ()
    with pytest.raises(RegistryError, match="DUPLICATE"):
        registry.register(InternalBoxProbe())
    different = InternalBoxProbe()
    different.definition = replace(different.definition, version="2.0.0")
    with pytest.raises(RegistryError, match="DUPLICATE"):
        registry.register(different)
    with pytest.raises(RegistryError, match="INCOMPATIBLE_GENERATOR_VERSION"):
        registry.get(generator.definition.id, "2.0.0")
    with pytest.raises(RegistryError, match="UNKNOWN_GENERATOR"):
        registry.get("missing", "1.1.0")
    different.definition = replace(different.definition, contract_version=2)
    with pytest.raises(RegistryError, match="INCOMPATIBLE_CONTRACT_VERSION"):
        GeneratorRegistry().register(different)


def test_registered_definition_cannot_silently_change():
    generator = InternalBoxProbe()
    registry = GeneratorRegistry()
    registry.register(generator)
    generator.definition = replace(generator.definition, version="1.2.0")
    with pytest.raises(RegistryError, match="REGISTERED_DEFINITION_CHANGED"):
        registry.get("dmd.internal.box_probe", "1.1.0")


def test_parameter_defaults_normalize_to_identical_values():
    generator = InternalBoxProbe()
    default = generator.validate_parameters({})
    explicit = generator.validate_parameters({"height_scale": 1, "size_steps": 1, "material": "textures/common/caulk"})
    assert default == explicit
    assert type(default.parameters["height_scale"]) is float
    assert default.parameters.values.text == explicit.parameters.values.text
    assert normalize_parameters((ParameterSpec("flag", bool, False),), {"flag": True}).parameters["flag"] is True


@pytest.mark.parametrize("values,code", [
    ({"size_steps": True}, "INVALID_PARAMETER"),
    ({"size_steps": 1.0}, "INVALID_PARAMETER"),
    ({"size_steps": "1"}, "INVALID_PARAMETER"),
    ({"size_steps": 0}, "INVALID_PARAMETER"),
    ({"size_steps": 5}, "INVALID_PARAMETER"),
    ({"height_scale": float("nan")}, "INVALID_PARAMETER"),
    ({"height_scale": float("inf")}, "INVALID_PARAMETER"),
    ({"height_scale": False}, "INVALID_PARAMETER"),
    ({"material": "unsupported"}, "INVALID_PARAMETER"),
    ({"unexpected": 1}, "UNKNOWN_PARAMETER"),
])
def test_bad_parameters_produce_diagnostics_not_geometry(values, code):
    result = execute(values=values)
    assert result.validation is ValidationState.INVALID and not result.candidates
    assert code in {d.code for d in result.diagnostics}


@pytest.mark.parametrize("seed", [-1, 2**64, True, 1.5])
def test_invalid_seed_is_diagnosed(seed):
    result = execute(seed=seed)
    assert not result.valid and not result.candidates
    assert result.diagnostics[0].code == "INVALID_SEED"
    assert result.seed is None


def test_invalid_declarations_are_rejected_at_registration_boundary():
    with pytest.raises(ValueError, match="INVALID_PARAMETER_BOUNDS"):
        ParameterSpec("size", int, 1, 3, 2)
    with pytest.raises(ValueError, match="NON_NUMERIC"):
        ParameterSpec("label", str, "x", minimum=0)
    with pytest.raises(ValueError, match="INVALID_GENERATOR_VERSION"):
        replace(InternalBoxProbe.definition, version="latest")
    with pytest.raises(ValueError, match="DUPLICATE_PARAMETER_NAME"):
        replace(InternalBoxProbe.definition, parameters=(ParameterSpec("x", int, 1), ParameterSpec("x", int, 2)))


def test_invalid_request_never_reaches_generation_and_warnings_remain_visible():
    class ObservedProbe(InternalBoxProbe):
        calls = 0

        def generate(self, context, parameters, seed):
            self.calls += 1
            return super().generate(context, parameters, seed)

    probe = ObservedProbe()
    registry = GeneratorRegistry()
    registry.register(probe)
    ctx = context()
    registry.execute(probe.definition.id, "1.1.0", ctx, {"size_steps": 0})
    registry.execute(probe.definition.id, "1.1.0", replace(ctx, scope=SemanticScope.DECK), {})
    assert probe.calls == 0
    warning = GeneratorDiagnostic("ADVISORY", "Review precision", "WARNING")
    result = registry.execute(probe.definition.id, "1.1.0", replace(ctx, diagnostics=(warning,)), {})
    assert probe.calls == 1 and result.valid and warning in result.diagnostics


def test_result_collections_are_captured_and_version_is_part_of_identity():
    first = execute()
    candidates = list(first.candidates)
    sources = list(first.sources)
    diagnostics = list(first.diagnostics)
    captured = replace(first, candidates=candidates, sources=sources, diagnostics=diagnostics)
    candidates.clear()
    sources.clear()
    diagnostics.append(GeneratorDiagnostic("EXTERNAL", "External mutation"))
    assert captured == first
    probe = InternalBoxProbe()
    probe.definition = replace(probe.definition, version="1.2.0")
    registry = GeneratorRegistry()
    registry.register(probe)
    newer = registry.execute(probe.definition.id, "1.2.0", context(), {}, seed=17)
    assert newer.valid and newer.candidates[0].id != first.candidates[0].id


def test_execution_is_deterministic_non_destructive_and_source_traceable():
    value = project()
    before = deepcopy(value)
    ctx = context(value)
    first, second = execute(ctx), execute(context(value))
    assert first == second and first.valid
    assert len(first.candidates) == 1 and len(first.candidates[0].planes) == 6
    assert first.sources[0].semantic_id == "room:test"
    assert first.sources[0].revision == 3
    assert first.sources[0].source_object_id == "svg:room"
    assert first.candidates[0].sources == first.sources
    assert value == before
    assert first != execute(ctx, seed=18)
    assert first != execute(ctx, values={"size_steps": 2})


def test_captured_context_and_result_do_not_alias_mutable_inputs():
    value = project()
    ctx = context(value)
    result = execute(ctx)
    before = deepcopy(result)
    value.semantic_world.objects[0].properties["nested"] = [1, 2]
    value.semantic_world.objects[0].footprint = ((99, 99),)
    value.decks[0].base_z = 500
    ctx.semantic_objects.read()[0]["properties"]["authoring_revision"] = 99
    ctx.constraints.read()["brush_safety"].clear()
    result.parameters.read()["size_steps"] = 4
    brush = result.candidates[0].to_brush()
    brush.planes.clear()
    brush.surfaces.clear()
    assert result == before and execute(ctx) == result
    with pytest.raises(FrozenInstanceError):
        result.seed = 0
    assert ctx.deck.read()["base_z"] == 0


def test_candidate_captures_mutable_brush_lists():
    brush = create_box_brush(0, 0, 0, 16, 16, 16)
    sources = []
    candidate = GeneratedCandidate.from_brush("candidate:test", sources, brush)
    brush.planes[0] = Plane(1, 0, 0, -99)
    brush.surfaces.clear()
    assert len(candidate.surfaces) == 6 and candidate.planes[0] != brush.planes[0]
    assert candidate.to_brush().planes == list(candidate.planes)


def test_scope_errors_are_explicit():
    deck_context = context(scope=SemanticScope.DECK, source_ids=())
    assert any(d.code == "UNSUPPORTED_SCOPE" for d in execute(deck_context).diagnostics)
    for ctx, expected in (
        (context(source_ids=("absent",)), "INVALID_SOURCE_SCOPE"),
        (context(source_ids=()), "EMPTY_SCOPE"),
        (context(deck_id="missing"), "INVALID_DECK"),
        (context(scope=SemanticScope.DECK), "AMBIGUOUS_SCOPE"),
    ):
        result = execute(ctx)
        assert not result.valid and not result.candidates
        assert expected in {d.code for d in result.diagnostics}


def test_spatial_snapshot_reuses_resolver_and_relevant_revision_covers_neighbours():
    value = project()
    neighbour = deepcopy(value.semantic_world.objects[0])
    neighbour.id = "room:neighbour"
    neighbour.footprint = ((128, 0), (256, 0), (256, 128), (128, 128))
    value.semantic_world.objects.append(neighbour)
    first = context(value)
    assert first.spatial == FrozenJSON.capture(asdict(SemanticSpatialResolver().resolve(value, ("deck:test",))))
    value.semantic_world.objects.reverse()
    assert context(value) == first
    neighbour.height = 160
    assert context(value).relevant_revision != first.relevant_revision
    assert context(value, grid_step=8).relevant_revision != context(value).relevant_revision
    value.authoring_profile["test_constraint"] = 1
    assert context(value).constraints != first.constraints


def test_existing_brush_safety_blocks_invalid_source():
    value = project()
    value.semantic_world.objects[0].footprint = ((0, 0), (128, 128), (0, 128), (128, 0))
    result = execute(context(value))
    assert not result.valid and not result.candidates
    assert any(d.severity == "ERROR" for d in result.diagnostics)


def test_context_captures_existing_grid_value_without_snap_changes():
    from dmd.gui.snapping.service import GridService
    grid = GridService(8)
    ctx = context(grid_step=grid.value)
    grid.set_value(16)
    assert ctx.grid_step == 8
    assert execute(ctx).valid


def test_core_contracts_and_protocol_run_without_pyside_imports():
    script = '''
import sys
class BlockQt:
    def find_spec(self, fullname, *args):
        if fullname.startswith("PySide6"):
            raise AssertionError("Core imported Qt: " + fullname)
sys.meta_path.insert(0, BlockQt())
from dmd.core.generative.contracts import *
from dmd.core.generative.parameters import normalize_parameters
from dmd.core.generative.registry import GeneratorDefinition, GeneratorRegistry
class PureGenerator:
    definition = GeneratorDefinition("test.pure", "1.1.0", (), (SemanticScope.SELECTED,))
    def validate_parameters(self, values): return normalize_parameters((), values)
    def prepare_context(self, context): return context
    def generate(self, context, parameters, seed):
        return GeneratorResult(self.definition.id, self.definition.version, context.relevant_revision,
                               seed, parameters.values, (), validation=ValidationState.VALID)
empty = FrozenJSON.capture({})
context = GeneratorContext("p", "revision", SemanticScope.SELECTED, (), FrozenJSON.capture([]),
                           empty, 16, empty, empty)
registry = GeneratorRegistry()
registry.register(PureGenerator())
assert registry.execute("test.pure", "1.1.0", context, {}).valid
'''
    subprocess.run([sys.executable, "-c", script], check=True, capture_output=True, text=True)


def test_determinism_across_process_hash_seeds():
    script = '''
from dataclasses import asdict
import json
from dmd.persistence import DmdProjectStore
from dmd.project.generative_context import capture_context
from dmd.project._generative_probe import InternalBoxProbe
from dmd.core.generative.contracts import SemanticScope
from dmd.core.generative.registry import GeneratorRegistry
p = DmdProjectStore().open("tests/fixtures/legacy/projects/dmd_m14_3_reference.dmd")
o = p.semantic_world.get("semantic:room-a")
# Isolated source fixture: multi-room opening intentions require cut volumes in M17.2.
p.semantic_world.objects = [o]
p.semantic_world.relationships = []
c = capture_context(p, scope=SemanticScope.SELECTED, deck_id=o.deck_id,
                    grid_step=16, source_ids=(o.id,))
r = GeneratorRegistry(); r.register(InternalBoxProbe())
result = r.execute("dmd.internal.box_probe", "1.1.0", c, {}, seed=123)
assert result.valid, result.diagnostics
print(json.dumps(asdict(result), sort_keys=True))
'''
    outputs = []
    for seed in ("1", "987654"):
        result = subprocess.run([sys.executable, "-c", script], check=True, capture_output=True,
                                text=True, env={**os.environ, "PYTHONHASHSEED": seed},
                                cwd=Path(__file__).resolve().parents[1])
        outputs.append(json.loads(result.stdout))
    assert outputs[0] == outputs[1]
