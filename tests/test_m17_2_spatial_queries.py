"""Snapshot spatial acceptance against existing domain geometry services."""

from copy import deepcopy
from dataclasses import asdict, replace
import subprocess
import sys
import json

import pytest

from dmd.core.connector_placement import ConnectorReservation, PlannedConnectorType
from dmd.core.connector_validation import Bounds3D
from dmd.core.deck import Deck
from dmd.core.deck_import import LayoutBounds2D
from dmd.core.generative.contracts import FrozenJSON, GeneratedCandidate, SemanticScope, ValidationState
from dmd.core.generative.registry import GeneratorRegistry
from dmd.core.generative.spatial import ConstraintState as C, QueryState as Q, SpatialQueries
from dmd.core.geometry import Brush, Plane, create_box_brush, create_convex_prism_brush
from dmd.project._generative_probe import InternalBoxProbe
from dmd.project.generative_context import capture_context
from dmd.project.generative_spatial import ProjectSpatialGeometry
from dmd.project.model import DMDProject, PhysicalObject, SemanticObject


def project():
    p = DMDProject.new("Spatial", project_id="project:spatial")
    p.add_deck(Deck("deck:d", "Deck", 0, 0))
    p.semantic_world.objects.append(SemanticObject(
        "room:r", "Room", "ROOM", "deck:d", footprint=((0, 0), (128, 0), (128, 128), (0, 128)),
        height=128, thickness=8, construction="HOLLOW", properties={"geometry_closed": True}))
    return p


def capture(p, **kwargs):
    options = dict(scope=SemanticScope.SELECTED, deck_id="deck:d", grid_step=16, source_ids=("room:r",))
    options.update(kwargs)
    return capture_context(p, **options)


def queries(p=None, **kwargs):
    return SpatialQueries(capture(p or project(), **kwargs), ProjectSpatialGeometry())


def box(bounds=(16, 16, 16, 32, 32, 32)):
    return GeneratedCandidate.from_brush("candidate:test", (), create_box_brush(*bounds))


def obstacle(p, brush, identifier="physical:obstacle"):
    p.physical_world.objects.append(PhysicalObject(identifier, "Obstacle", "BRUSH_GROUP", (brush,)))


def opening(p, bounds=(16, 16, 0, 32, 32, 64)):
    p.physical_world.openings.append({"id": "opening:door", "source_semantic_id": "room:r",
                                      "target_semantic_id": "corridor:c", "bounds": list(bounds)})


def probe(ctx, values=None):
    registry = GeneratorRegistry()
    generator = InternalBoxProbe()
    registry.register(generator)
    return registry.execute(generator.definition.id, generator.definition.version, ctx, values or {}, seed=17)


def test_region_and_deck_bounds_are_derived_not_authored_limits():
    q = queries()
    assert q.region_bounds("room:r").value == Bounds3D(0, 128, 0, 128, 0, 128)
    assert q.deck_bounds().value == q.region_bounds("room:r").value
    assert q.deck_bounds().diagnostics[0].code == "DERIVED_DECK_ENVELOPE"
    assert q.within_deck(box()).state is C.SATISFIED
    assert q.within_deck(box((128, 0, 0, 144, 16, 16))).state is C.VIOLATED
    assert q.region_bounds("absent").state is Q.UNAVAILABLE


def test_empty_deck_and_unknown_source_return_diagnostics():
    p = project()
    p.semantic_world.objects.clear()
    q = queries(p, scope=SemanticScope.DECK, source_ids=())
    assert q.deck_bounds().state is Q.UNAVAILABLE
    assert q.within_scope(box()).state is C.NOT_EVALUATED
    assert q.evaluate(box()).state is C.NOT_EVALUATED
    assert q.relations("missing").state is Q.UNAVAILABLE


def test_room_corridor_and_opening_relationships_keep_distinct_provenance():
    p = project()
    p.semantic_world.objects.append(SemanticObject(
        "corridor:c", "Corridor", "CORRIDOR", "deck:d",
        footprint=((128, 32), (256, 32), (256, 96), (128, 96)), height=128, thickness=8))
    p.semantic_world.relationships.append({"id": "boundary:1", "source_id": "room:r", "target_id": "corridor:c",
                                           "kind": "OPENING_BOUNDARY", "opening_eligible": True})
    opening(p, (120, 32, 0, 136, 64, 96))
    q = queries(p)
    relationships = q.relations("room:r").value.read()
    assert relationships["spatial"]
    assert relationships["authored"][0]["opening_eligible"]
    assert relationships["openings"][0]["id"] == "opening:door"
    assert q.relations("opening:door").value.read()["openings"] == relationships["openings"]
    assert q.deck_bounds().value.max_x == 256


def test_scope_rejects_concave_cutout_inside_its_bounds():
    p = project()
    p.semantic_world.objects[0].footprint = ((0, 0), (128, 0), (128, 32), (32, 32), (32, 128), (0, 128))
    q = queries(p)
    candidate = box((64, 64, 16, 80, 80, 32))
    assert q.within_deck(candidate).state is C.SATISFIED
    assert q.within_scope(candidate).state is C.VIOLATED
    assert q.within_scope(box((0, 64, 16, 16, 80, 32))).state is C.SATISFIED


def test_scope_checks_union_not_each_room_individually_and_rejects_z_escape():
    p = project()
    other = deepcopy(p.semantic_world.objects[0])
    other.id = "room:other"
    other.footprint = ((128, 0), (256, 0), (256, 128), (128, 128))
    p.semantic_world.objects.append(other)
    q = queries(p, scope=SemanticScope.DECK, source_ids=())
    assert q.within_scope(box((112, 16, 16, 144, 32, 32))).state is C.SATISFIED
    assert q.within_scope(box((16, 16, 120, 32, 32, 144))).state is C.VIOLATED


def test_disjoint_scope_does_not_fill_gaps_in_deck_envelope():
    p = project()
    other = deepcopy(p.semantic_world.objects[0])
    other.id = "room:other"
    other.footprint = ((256, 0), (384, 0), (384, 128), (256, 128))
    p.semantic_world.objects.append(other)
    q = queries(p, scope=SemanticScope.DECK, source_ids=())
    candidate = box((192, 16, 16, 208, 32, 32))
    assert q.within_deck(candidate).state is C.SATISFIED
    assert q.within_scope(candidate).state is C.VIOLATED


def test_exact_collision_uses_solids_not_aabb_overlap():
    p = project()
    obstacle(p, create_convex_prism_brush([(0, 0), (256, 0), (0, 256)], 0, 32))
    q = queries(p)
    outside = box((200, 200, 0, 216, 216, 16))
    inside = box((16, 16, 0, 32, 32, 16))
    assert q.intersections(outside).value == ()
    assert q.unoccupied(outside).state is C.SATISFIED
    assert q.intersections(inside).value == ("physical:obstacle/brush/0",)
    assert q.unoccupied(inside).state is C.VIOLATED


def test_contact_is_not_volume_collision_and_other_decks_are_not_filtered_out():
    p = project()
    obstacle(p, create_box_brush(32, 16, 16, 48, 32, 32))
    p.physical_world.objects[0].properties["deck_id"] = "other-deck"
    q = queries(p)
    assert q.unoccupied(box()).state is C.SATISFIED
    assert q.clearance(box(), 0).state is C.SATISFIED
    assert q.clearance(box(), 1).state is C.VIOLATED
    assert q.unoccupied(box((24, 16, 16, 40, 32, 32))).state is C.VIOLATED


def test_invalid_brush_inventory_is_not_empty_space():
    p = project()
    obstacle(p, Brush([Plane(1, 0, 0, 0)]))
    q = queries(p)
    assert q.physical_brushes().state is Q.UNAVAILABLE
    assert q.unoccupied(box()).state is C.NOT_EVALUATED
    assert q.clearance(box(), 0).state is C.NOT_EVALUATED


def test_clearance_of_boxes_is_euclidean_and_checks_exact_threshold():
    p = project()
    obstacle(p, create_box_brush(35, 36, 16, 51, 52, 32))
    q = queries(p)
    assert q.clearance(box(), 5).state is C.SATISFIED  # gaps 3, 4, 0
    assert q.clearance(box(), 5.01).state is C.VIOLATED
    assert q.clearance(box(), 0).state is C.SATISFIED


def test_general_convex_clearance_returns_unknown_when_bounds_are_inconclusive():
    p = project()
    obstacle(p, create_convex_prism_brush([(0, 0), (256, 0), (0, 256)], 0, 32))
    q = queries(p)
    near = box((200, 200, 0, 216, 216, 16))
    assert q.clearance(near, 8).state is C.NOT_EVALUATED
    assert q.clearance(near, 0).state is C.SATISFIED
    assert q.clearance(box((300, 300, 0, 316, 316, 16)), 16).state is C.SATISFIED


@pytest.mark.parametrize("minimum", [-1, float("inf"), float("nan"), True])
def test_bad_clearance_request_is_not_evaluated(minimum):
    result = queries().clearance(box(), minimum)
    assert result.state is C.NOT_EVALUATED and result.diagnostics[0].code == "INVALID_CLEARANCE"


def test_openings_use_actual_cut_volumes_and_contact_remains_free():
    p = project()
    opening(p)
    q = queries(p)
    assert q.respects_openings(box()).state is C.VIOLATED
    assert q.respects_openings(box((32, 16, 16, 48, 32, 32))).state is C.SATISFIED
    assert q.respects_openings(box((16, 16, 64, 32, 32, 80))).state is C.SATISFIED


@pytest.mark.parametrize("kind", ["missing_bounds", "unresolved_marker"])
def test_opening_information_gaps_cannot_pass(kind):
    p = project()
    if kind == "missing_bounds":
        p.physical_world.openings.append({"id": "opening:unknown"})
    else:
        p.semantic_world.objects.append(SemanticObject("opening:marker", "Marker", "OPENING", "deck:d"))
    assert queries(p).respects_openings(box()).state is C.NOT_EVALUATED


def test_declared_opening_boundary_requires_actual_cut_volume():
    p = project()
    p.semantic_world.relationships.append({"id": "boundary:opening", "source_id": "room:r",
                                           "target_id": "corridor:c", "kind": "OPENING_BOUNDARY",
                                           "relationship": "EXACT", "opening_eligible": True})
    assert queries(p).respects_openings(box()).state is C.NOT_EVALUATED
    opening(p)
    assert queries(p).respects_openings(box()).state is C.VIOLATED


def test_absent_and_explicitly_empty_reservation_inventories_differ():
    q = queries()
    assert q.reserved_areas().state is Q.UNAVAILABLE
    assert q.respects_reservations(box()).state is C.NOT_EVALUATED
    assert q.evaluate(box(), require_reservations=True).state is C.NOT_EVALUATED
    empty = queries(connector_reservations=())
    assert empty.reserved_areas().value.read() == []
    assert empty.respects_reservations(box()).state is C.SATISFIED


def test_existing_connector_reservation_is_captured_without_persistence_changes():
    p = project()
    before = deepcopy(p)
    reservations = [ConnectorReservation("reservation:1", PlannedConnectorType.LIFT_SHAFT,
                                         LayoutBounds2D(16, 32, 16, 32), 0, 128, "source", "target", "COMMITTED")]
    q = queries(p, connector_reservations=reservations)
    reservations.clear()
    assert q.respects_reservations(box()).state is C.VIOLATED
    assert q.respects_reservations(box((48, 48, 16, 64, 64, 32))).state is C.SATISFIED
    assert p == before


def test_grid_membership_does_not_snap_and_supports_negative_coordinates():
    q = queries()
    aligned = box((-32, -16, -16, -16, 0, 0))
    off_grid = box((-31, -16, -16, -15, 0, 0))
    before = deepcopy(off_grid)
    assert q.on_grid(aligned).state is C.SATISFIED
    assert q.on_grid(off_grid).state is C.VIOLATED
    assert off_grid == before


def test_snapshot_survives_project_and_query_output_mutation():
    p = project()
    obstacle(p, create_box_brush(16, 16, 16, 32, 32, 32))
    opening(p)
    q = queries(p)
    before = q.evaluate(box())
    revision = q.context.relevant_revision
    p.physical_world.objects[0].brushes[0].planes.clear()
    p.physical_world.openings.clear()
    p.semantic_world.objects[0].footprint = ((0, 0), (256, 0), (256, 256), (0, 256))
    q.context.query_data.read()["physical_brushes"].clear()
    q.physical_brushes().value[0].to_brush().planes.clear()
    assert q.evaluate(box()) == before
    assert capture(p).relevant_revision != revision


def test_queries_and_fingerprint_ignore_inventory_order():
    p = project()
    obstacle(p, create_box_brush(80, 80, 0, 96, 96, 16), "physical:b")
    obstacle(p, create_box_brush(16, 16, 16, 32, 32, 32), "physical:a")
    p.semantic_world.relationships.extend([{"id": "b"}, {"id": "a"}])
    first = queries(p)
    p.physical_world.objects.reverse()
    p.semantic_world.relationships.reverse()
    second = queries(p)
    assert first.context == second.context
    assert first.evaluate(box()) == second.evaluate(box())
    assert first.physical_brushes() == second.physical_brushes()


def test_legacy_context_does_not_silently_claim_physical_clearance():
    ctx = replace(capture(project()), query_data=None)
    q = SpatialQueries(ctx, ProjectSpatialGeometry())
    assert q.within_scope(box()).state is C.SATISFIED
    assert q.unoccupied(box()).state is C.NOT_EVALUATED
    assert q.clearance(box(), 0).state is C.NOT_EVALUATED
    assert q.evaluate(box()).state is C.NOT_EVALUATED
    assert probe(ctx).validation is ValidationState.NOT_EVALUATED


def test_probe_rejects_collision_instead_of_emitting_a_candidate():
    p = project()
    obstacle(p, create_box_brush(0, 0, 0, 128, 128, 128))
    result = probe(capture(p))
    assert result.validation is ValidationState.INVALID and not result.candidates
    assert "PHYSICAL_COLLISION" in {d.code for d in result.diagnostics}


def test_probe_queries_limits_and_rejects_outside_scope():
    p = project()
    result = probe(capture(p))
    assert result.valid and "DERIVED_DECK_ENVELOPE" in {d.code for d in result.diagnostics}
    p.semantic_world.objects[0].height = 8
    invalid = probe(capture(p))
    assert not invalid.candidates and invalid.validation is ValidationState.INVALID
    assert "OUTSIDE_SCOPE" in {d.code for d in invalid.diagnostics}


def test_probe_reports_requested_clearance():
    p = project()
    obstacle(p, create_box_brush(0, 32, 0, 128, 48, 128))
    result = probe(capture(p), {"minimum_clearance": 17})
    assert result.validation is ValidationState.INVALID and not result.candidates
    assert "INSUFFICIENT_CLEARANCE" in {d.code for d in result.diagnostics}


def test_spatial_core_semantic_queries_execute_without_qt():
    ctx = capture(project())
    payload = repr(json.dumps(asdict(ctx)))
    script = f'''
import sys
import json
class BlockQt:
    def find_spec(self, name, *args):
        if name.startswith("PySide6"):
            raise AssertionError(name)
sys.meta_path.insert(0, BlockQt())
from dmd.core.generative.spatial import SpatialQueries, QueryState
from dmd.core.generative.contracts import *
data = json.loads({payload})
for name in ("semantic_objects", "deck", "spatial", "constraints", "query_data"):
    data[name] = FrozenJSON(**data[name])
data["sources"] = tuple(SourceReference(**s) for s in data["sources"])
data["diagnostics"] = tuple(GeneratorDiagnostic(**d) for d in data["diagnostics"])
context = GeneratorContext(**data)
q = SpatialQueries(context, None)  # Bounds/relations do not need a solid backend.
assert q.deck_bounds().state is QueryState.RESOLVED
assert q.region_bounds("room:r").value.max_x == 128
assert q.relations("room:r").state is QueryState.RESOLVED
'''
    subprocess.run([sys.executable, "-c", script], check=True, capture_output=True, text=True)
