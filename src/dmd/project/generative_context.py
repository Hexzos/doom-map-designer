"""Capture existing project services into an immutable generative context.

The caller owns synchronization with edits (currently the authoring thread).
No UI object, grid service, selection, or live project escapes this adapter.
"""

from copy import deepcopy
from dataclasses import asdict

from dmd.core.generative.contracts import (
    FrozenJSON, GeneratorContext, GeneratorDiagnostic, SemanticScope, SourceReference,
)
from dmd.project.brush_safety import BrushSafetyService
from dmd.project.model import DMDProject
from dmd.project.revisions import authoring_revision
from dmd.project.semantic_spatial import SemanticSpatialResolver
from dmd.project.generative_spatial import capture_query_data


def capture_context(project: DMDProject, *, scope: SemanticScope, deck_id: str,
                    grid_step: float, source_ids: tuple[str, ...] = (),
                    connector_reservations=None, replacement_ids=(), structural_selection=()) -> GeneratorContext:
    """Single-Deck snapshot, including neighbours relevant to spatial resolution.

    grid_step is the value captured from the existing GridService. This adapter
    deliberately neither snaps geometry nor defines another set of grid levels.
    """
    scope = SemanticScope(scope)
    staged = deepcopy(project)
    connector_reservations = deepcopy(connector_reservations)
    diagnostics = []
    decks = [deck for deck in staged.decks if deck.id == deck_id]
    deck = asdict(decks[0]) if len(decks) == 1 else None
    if len(decks) != 1:
        diagnostics.append(GeneratorDiagnostic("INVALID_DECK", f"Expected one Deck: {deck_id}"))
    objects = sorted((o for o in staged.semantic_world.objects if o.deck_id == deck_id), key=lambda o: o.id)
    requested = set(source_ids)
    if scope is SemanticScope.DECK:
        if requested:
            diagnostics.append(GeneratorDiagnostic("AMBIGUOUS_SCOPE", "DECK scope must not specify selected IDs."))
        selected = objects
    else:
        selected = [o for o in objects if o.id in requested]
        missing = requested - {o.id for o in selected}
        if missing:
            diagnostics.append(GeneratorDiagnostic("INVALID_SOURCE_SCOPE", "Sources absent from requested Deck.",
                                                   source_ids=tuple(sorted(missing))))
    if not selected:
        diagnostics.append(GeneratorDiagnostic("EMPTY_SCOPE", "No semantic source objects in scope."))
    if len({o.id for o in objects}) != len(objects):
        diagnostics.append(GeneratorDiagnostic("DUPLICATE_SOURCE_ID", "Semantic IDs must be unique."))
    safety = []
    for obj in selected:
        report = BrushSafetyService().evaluate(staged, obj)
        safety.append(asdict(report))
        diagnostics.extend(GeneratorDiagnostic(d.code, d.message, d.severity, (obj.id,)) for d in report.diagnostics)
    # Existing resolver owns relationships, openings, regions and boundaries.
    spatial = SemanticSpatialResolver().resolve(staged, deck_ids=(deck_id,))
    query_data = capture_query_data(staged, objects, connector_reservations)
    # Keep the full world in the revision, but exclude the explicitly named
    # replacement set from occupancy queries. The live world is never changed.
    full_query_data = query_data
    structural_info = None
    if structural_selection:
        if replacement_ids:
            raise ValueError("STRUCTURE_REPLACEMENT_MODES_CONFLICT")
        from dmd.project.structural_replacement import structural_target
        group, index, role = structural_target(staged, structural_selection)
        if scope is not SemanticScope.SELECTED or tuple(source_ids) != (group.semantic_object_id,) or group.properties['deck_id'] != deck_id:
            raise ValueError("STRUCTURE_SCOPE_MISMATCH")
        structural_info = {"target":tuple(structural_selection),"group":asdict(group),"index":index,"role":role}
        payload = query_data.read()
        payload['physical_brushes'] = [r for r in payload['physical_brushes'] if not (r['object_id']==group.id and r['brush_index']==index)]
        query_data = FrozenJSON.capture(payload)
    replacement_ids = tuple(sorted(set(replacement_ids)))
    if replacement_ids:
        if not set(replacement_ids).issubset({o.id for o in staged.physical_world.objects}):
            raise ValueError("REPLACEMENT_SET_MISSING")
        payload = query_data.read()
        payload["physical_brushes"] = [r for r in payload["physical_brushes"] if r["object_id"] not in replacement_ids]
        query_data = FrozenJSON.capture(payload)
    diagnostics.extend(GeneratorDiagnostic(d.code, d.message, d.severity, d.object_ids) for d in spatial.diagnostics)
    constraints = {
        "brush_safety": safety,
        "same_type_overlap_policy": staged.extensions.get("same_type_overlap_policy", "CREATE_DERIVED_REGIONS"),
        "shared_boundary_policy": staged.extensions.get("shared_boundary_policy", "AUTO_OPTIMIZED"),
        "coordinate_system": asdict(staged.coordinate_system),
        "target_engine": staged.identity.target_engine,
        "authoring_profile": staged.authoring_profile,
    }
    if structural_info:
        constraints['structural_replacement'] = structural_info
        # Include roles, surface state, manual edit markers and sibling metadata.
        constraints['structural_world'] = [asdict(o) for o in staged.physical_world.objects]
    # Include the complete Deck, not just selected sources: neighbour edits can
    # invalidate generation even when selected authoring revisions are unchanged.
    revision = FrozenJSON.capture({
        "project": asdict(staged.identity), "scope": scope.value,
        "selected": [o.id for o in selected], "objects": [asdict(o) for o in objects],
        "deck": deck, "grid_step": float(grid_step), "constraints": constraints,
        "spatial": asdict(spatial),
        "query_data": full_query_data.read(),
        **({"replacement_ids": replacement_ids} if replacement_ids else {}),
    }).fingerprint
    return GeneratorContext(
        staged.identity.id, revision, scope,
        tuple(SourceReference(o.id, authoring_revision(o), o.source_id, o.source_object_id) for o in selected),
        FrozenJSON.capture([asdict(o) for o in selected]), FrozenJSON.capture(deck), grid_step,
        FrozenJSON.capture(asdict(spatial)), FrozenJSON.capture(constraints), tuple(diagnostics),
        query_data,
    )
