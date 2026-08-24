import copy

import pytest

from dmd.core.deck import Deck
from dmd.core.deck_region import DeckRegion
from dmd.core.geometry import create_box_brush
from dmd.project import (
    AssemblyPreview, DMDProject, DmdValidationError, ImportState, PhysicalObject,
    SemanticObject, SourceRecord, SourceType, Transform2D, validate_project,
)


def project_with_source():
    project = DMDProject.new("Mars City", project_id="project:mars")
    project.add_deck(Deck("deck_1", "Deck One", 1, 128))
    source = SourceRecord("source:a", SourceType.SVG, "plans/a.svg", "a.svg")
    project.add_source(source)
    return project, source


def test_new_project_has_persistent_identity_and_empty_valid_worlds():
    first = DMDProject.new("First")
    second = DMDProject.new("Second")
    assert first.identity.id != second.identity.id
    assert first.format_version == 1
    assert first.identity.created_with == "0.2.0"
    assert first.identity.target_engine == "idTech4/Doom3"
    assert first.identity.units == "doom_units"
    assert first.decks == first.sources == first.imports == []
    assert first.semantic_world.objects == first.physical_world.objects == []
    validate_project(first)


def test_identity_is_independent_from_name_and_rename():
    obj = SemanticObject("semantic:1", "Lab", "ROOM", "deck_1")
    obj.rename("Security Lab")
    assert obj.id == "semantic:1"
    assert obj.name == "Security Lab"


def test_existing_deck_model_is_reused_and_z_is_not_identity():
    project = DMDProject.new("Decks", project_id="project:decks")
    project.add_deck(Deck("deck_1", "Upper", 1, 512))
    project.add_deck(DeckRegion("deck_2", "Local Group", reference_z=-128))
    assert [deck.id for deck in project.decks] == ["deck_1", "deck_2"]
    assert project.decks[0].base_z == 512
    assert project.decks[1].reference_z == -128


def test_source_dmd_id_source_object_id_and_name_are_independent():
    project, source = project_with_source()
    obj = SemanticObject("semantic:77", "Human Name", "ROOM", "deck_1",
                         source.id, "svg-room-04")
    project.semantic_world.objects.append(obj)
    assert len({obj.id, obj.source_object_id, obj.name}) == 3
    validate_project(project)


def test_import_lifecycle_is_compact_and_committed_state_is_frozen():
    project, source = project_with_source()
    session = project.start_import(source.id)
    session.advance(ImportState.RESOLVED)
    session.advance(ImportState.PREVIEW)
    session.advance(ImportState.COMMITTED)
    assert session.frozen
    with pytest.raises(ValueError, match="COMMITTED_IMPORT_FROZEN"):
        session.advance(ImportState.PREVIEW)
    with pytest.raises(ValueError, match="COMMITTED_IMPORT_FROZEN"):
        session.set_decision("height", 192)


def test_invalid_import_transition_is_rejected():
    project, source = project_with_source()
    session = project.start_import(source.id)
    with pytest.raises(ValueError, match="INVALID_IMPORT_TRANSITION"):
        session.advance(ImportState.PREVIEW)


def test_assembly_preview_is_derived_and_non_mutating():
    project, source = project_with_source()
    session = project.start_import(source.id)
    session.advance(ImportState.RESOLVED)
    before = copy.deepcopy(project.physical_world)
    preview = project.preview(session.id, lambda _project, item: AssemblyPreview(item.id, 2, 12))
    assert preview.brush_count == 12
    assert project.physical_world == before
    assert session.state is ImportState.PREVIEW


def test_transactional_commit_records_provenance_and_freezes_import():
    project, source = project_with_source()
    semantic = SemanticObject("semantic:room", "Room", "ROOM", "deck_1", source.id, "room")
    project.semantic_world.objects.append(semantic)
    session = project.start_import(source.id)
    session.semantic_object_ids.append(semantic.id)
    session.advance(ImportState.RESOLVED)
    project.preview(session.id, lambda _p, item: AssemblyPreview(item.id, 1, 1))
    generated = project.transactional_commit(session.id, lambda _p, item: (
        PhysicalObject("physical:room", "Room shell", "BRUSH_GROUP",
                       (create_box_brush(0, 0, 0, 64, 64, 64, "textures/base_wall"),),
                       semantic.id, item.id),
    ))
    assert generated[0].id == "physical:room"
    assert project.get_import(session.id).state is ImportState.COMMITTED
    assert project.semantic_world.get(semantic.id).generated_object_ids == ["physical:room"]
    validate_project(project)


def test_failed_transaction_preserves_project_and_session():
    project, source = project_with_source()
    session = project.start_import(source.id)
    session.advance(ImportState.RESOLVED)
    project.preview(session.id, lambda _p, item: AssemblyPreview(item.id, 1, 1))
    before = copy.deepcopy(project)
    def fail(_project, _session):
        raise RuntimeError("intentional")
    with pytest.raises(RuntimeError, match="intentional"):
        project.transactional_commit(session.id, fail)
    assert project == before


def test_new_import_can_coexist_with_committed_physical_world():
    project, source = project_with_source()
    committed = project.start_import(source.id, explicit_instance=True)
    committed.state = ImportState.COMMITTED
    project.physical_world.objects.append(PhysicalObject(
        "physical:existing", "Existing", "BRUSH_GROUP",
        (create_box_brush(0, 0, 0, 32, 32, 32),), import_session_id=committed.id))
    committed.generated_object_ids.append("physical:existing")
    active = project.start_import(source.id, explicit_instance=True)
    assert active.state is ImportState.IMPORTED
    assert committed.frozen
    assert len(project.physical_world.objects) == 1
    validate_project(project)


@pytest.mark.parametrize("transform", [
    Transform2D(scale_x=0),
    Transform2D(rotation_degrees=float("nan")),
    Transform2D(translate_y=float("inf")),
])
def test_invalid_transform_is_rejected(transform):
    project, source = project_with_source()
    project.start_import(source.id, transform=transform)
    with pytest.raises(DmdValidationError, match="INVALID_TRANSFORM"):
        validate_project(project)


def test_duplicate_and_broken_references_are_rejected():
    project, source = project_with_source()
    project.sources.append(SourceRecord(source.id, SourceType.SVG, "other.svg"))
    with pytest.raises(DmdValidationError, match="DUPLICATE_ID"):
        validate_project(project)
    project.sources.pop()
    project.imports.append(copy.deepcopy(project.start_import(source.id)))
    project.imports[-1].id = "import:broken"
    project.imports[-1].source_id = "source:missing"
    with pytest.raises(DmdValidationError, match="BROKEN_SOURCE_REFERENCE"):
        validate_project(project)
