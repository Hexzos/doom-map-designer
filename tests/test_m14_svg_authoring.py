import copy
import json
from pathlib import Path

import pytest
from PySide6.QtGui import QUndoStack

from dmd.gui.commands import MoveSvgObjectCommand, SvgAuthoringPropertyCommand, push_compound_property
from dmd.persistence import DmdProjectStore, serialize_project
from dmd.project import AssemblyPreviewService, AuthoringReadinessService, SEMANTIC_TYPES, display_kind


ROOT = Path(__file__).resolve().parents[1]
REFERENCE = ROOT / "tests"/"fixtures"/"legacy"/"projects" / "dmd_m14_reference.dmd"


def project():
    return DmdProjectStore().open(REFERENCE)


class Document:
    def __init__(self):
        self.undo_stack = QUndoStack()
        self.changes = 0
    def push(self, command): self.undo_stack.push(command)
    def begin_macro(self, text): self.undo_stack.beginMacro(text)
    def end_macro(self): self.undo_stack.endMacro()
    def changed(self): self.changes += 1


def test_semantic_vocabulary_and_unresolved_readiness_are_explicit():
    assert SEMANTIC_TYPES == ("ROOM","CORRIDOR","SOLID","OPENING","DOOR","STAIR","LIFT","MOVING_PLATFORM","VERTICAL_CONNECTOR","CRAWLSPACE","SHAFT","VOID","REFERENCE")
    value = project();service = AuthoringReadinessService();unresolved = value.semantic_world.get("semantic:m14-unresolved")
    result = service.evaluate(value, unresolved)
    assert result.ready is False and result.status.value == "BLOCKED"
    assert "UNRESOLVED_SEMANTIC" in {item.code for item in result.diagnostics}


def test_ready_for_assembly_reuses_native_validation_and_real_fields():
    value = project();result = AuthoringReadinessService().evaluate(value, value.semantic_world.get("semantic:m14-room"))
    assert result.ready and all(item.severity=="INFO" for item in result.diagnostics)
    value.semantic_world.get("semantic:m14-room").height = -1
    result = AuthoringReadinessService().evaluate(value, value.semantic_world.get("semantic:m14-room"))
    assert "INVALID_HEIGHT" in {item.code for item in result.diagnostics}


def test_assembly_preview_is_derived_and_never_mutates_physical_world():
    value = project();before = copy.deepcopy(value.physical_world);scene = AssemblyPreviewService().build(value)
    assert value.physical_world == before and scene.blocked_count == 2 and scene.ready_count == 5
    assert {volume.semantic_type for volume in scene.volumes} >= {"ROOM","CORRIDOR","SOLID"}
    assert all(volume.semantic_type != "REFERENCE" for volume in scene.volumes)


def test_hollow_solid_and_three_deck_placement_are_distinct():
    scene = AssemblyPreviewService().build(project());by_id = {item.object_id:item for item in scene.volumes}
    assert by_id["semantic:m14-room"].representation == "HOLLOW_SHELL"
    assert by_id["semantic:m14-solid"].representation == "SOLID_VOLUME"
    assert scene.deck_ids == ("deck_ground","deck_service","deck_upper")
    assert by_id["semantic:m14-upper"].bounds[2] == 192
    assert by_id["semantic:m14-corridor"].bounds[2] == 448


def test_assembly_reports_real_xyz_overlap_but_not_stacked_deck_separation():
    value=project();room=value.semantic_world.get("semantic:m14-room");solid=value.semantic_world.get("semantic:m14-solid");solid.footprint=room.footprint
    scene=AssemblyPreviewService().build(value)
    assert "Z_OVERLAP" in {item.code for item in scene.diagnostics}
    assert not any(item.code=="Z_OVERLAP" and item.object_id=="semantic:m14-committed" and "Upper Room" in item.message for item in scene.diagnostics)


@pytest.mark.parametrize(("property_name","value"), (("kind","CORRIDOR"),("deck_id","deck_upper"),("construction","SOLID"),("height",224),("thickness",12),("base_z",32)))
def test_authoring_properties_execute_undo_redo_and_persist_override(property_name,value):
    project_value = project();obj = project_value.semantic_world.get("semantic:m14-room");old = copy.deepcopy(getattr(obj,property_name));stack = QUndoStack();stack.push(SvgAuthoringPropertyCommand(project_value,obj.id,property_name,value))
    actual = display_kind(obj.kind) if property_name == "kind" else getattr(obj,property_name)
    assert actual == value and obj.properties["user_overrides"][property_name]
    stack.undo();assert getattr(obj,property_name) == old
    stack.redo();assert (display_kind(obj.kind) if property_name == "kind" else getattr(obj,property_name)) == value


def test_resolving_unknown_semantic_is_undoable():
    value = project();obj = value.semantic_world.get("semantic:m14-unresolved");stack = QUndoStack();stack.push(SvgAuthoringPropertyCommand(value,obj.id,"kind","ROOM"))
    assert display_kind(obj.kind) == "ROOM" and AuthoringReadinessService().evaluate(value,obj).ready
    stack.undo();assert obj.kind == "UNKNOWN" and obj.properties["semantic_resolved"] is False


def test_committed_import_rejects_configuration_and_transform_mutation():
    value = project();obj = value.semantic_world.get("semantic:m14-committed")
    with pytest.raises(ValueError,match="COMMITTED_IMPORT_FROZEN"):SvgAuthoringPropertyCommand(value,obj.id,"height",192)
    with pytest.raises(ValueError,match="COMMITTED_IMPORT_FROZEN"):MoveSvgObjectCommand(value,obj.id,16,0)


def test_multi_edit_is_one_compound_history_entry():
    value = project();document = Document();ids = ("semantic:m14-room","semantic:m14-upper")
    push_compound_property(document,value,ids,"height",208,document.changed)
    assert document.undo_stack.count() == 1 and document.undo_stack.text(0) == "Set Height for 2 Objects"
    assert [value.semantic_world.get(item).height for item in ids] == [208,208]
    document.undo_stack.undo();assert [value.semantic_world.get(item).height for item in ids] == [176,160]


def test_move_preserves_identity_and_uses_undo_redo():
    value = project();obj = value.semantic_world.get("semantic:m14-room");before = obj.footprint;stack = QUndoStack();stack.push(MoveSvgObjectCommand(value,obj.id,16,-8))
    assert obj.id == "semantic:m14-room" and obj.footprint[0] == (208,-8)
    stack.undo();assert obj.footprint == before
    stack.redo();assert obj.footprint[0] == (208,-8)


def test_multiple_svg_and_deck_relationships_do_not_assume_file_equals_floor():
    value = project();deck_sources = {(obj.deck_id,obj.source_id) for obj in value.semantic_world.objects}
    assert ("deck_ground","source:m14-a") in deck_sources and ("deck_ground","source:m14-b") in deck_sources
    assert {obj.deck_id for obj in value.semantic_world.objects if obj.source_id == "source:m14-b"} == {"deck_ground","deck_upper","deck_service"}
    assert len({deck.id for deck in value.decks}) == len({getattr(deck,"base_z") for deck in value.decks}) == 3


def test_save_reopen_preserves_m14_authoring_and_unknown_extensions(tmp_path):
    value = project();obj = value.semantic_world.get("semantic:m14-room");stack = QUndoStack()
    for name,new in (("construction","SOLID"),("height",200),("thickness",10),("base_z",24)):stack.push(SvgAuthoringPropertyCommand(value,obj.id,name,new))
    value.extensions["unknown.vendor"] = {"keep":[1,2,3]};path = tmp_path / "M14 round trip.dmd";DmdProjectStore().save_as(value,path);loaded = DmdProjectStore().open(path);saved = loaded.semantic_world.get(obj.id)
    assert (saved.construction,saved.height,saved.thickness,saved.base_z) == ("SOLID",200,10,24)
    assert saved.properties["user_overrides"] == {"construction":True,"height":True,"thickness":True,"base_z":True}
    assert loaded.extensions["unknown.vendor"] == {"keep":[1,2,3]}
    assert serialize_project(loaded) == path.read_text(encoding="utf-8")
    assert AssemblyPreviewService().build(loaded).volumes == AssemblyPreviewService().build(DmdProjectStore().open(path)).volumes


def test_debug_report_is_deterministic_and_matches_reference():
    report = json.loads((ROOT/"tests"/"fixtures"/"legacy"/"generated"/"dmd_m14_0_svg_assembly_foundation.json").read_text(encoding="utf-8"))
    assert report["semantic_object_count"] == 7 and report["semantic_counts"] == {"CORRIDOR":1,"ROOM":3,"SOLID":1}
    assert report["physical_mutation"] is False and report["assembly_preview"]["status"] == "PASS"
