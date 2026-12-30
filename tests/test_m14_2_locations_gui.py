from pathlib import Path

import pytest
from PySide6.QtGui import QUndoStack

from dmd.gui.commands import CreateLocationCommand,DeleteLocationCommand,EditLocationCommand
from dmd.persistence import DmdProjectStore,deserialize_project,serialize_project
from dmd.project import LocationService


ROOT=Path(__file__).resolve().parents[1];REFERENCE=ROOT/"tests"/"fixtures"/"legacy"/"projects"/"dmd_m14_reference.dmd"
def project():return DmdProjectStore().open(REFERENCE)


def test_location_crud_membership_undo_redo_and_deterministic_persistence():
    value=project();ids=tuple(obj.id for obj in value.semantic_world.objects[:2]);stack=QUndoStack();create=CreateLocationCommand(value,"atrium","Main Atrium",ids[:1],location_id="location:atrium");stack.push(create)
    stack.push(EditLocationCommand(value,create.location_id,display_name="Atrium",add_members=ids[1:]));zone=LocationService().all(value)[0]
    assert zone.display_name=="Atrium" and set(zone.member_object_ids)==set(ids)
    payload=serialize_project(value);loaded=deserialize_project(payload);assert serialize_project(loaded)==payload and LocationService().all(loaded)==LocationService().all(value)
    stack.undo();assert LocationService().all(value)[0].member_object_ids==ids[:1]
    stack.redo();assert set(LocationService().all(value)[0].member_object_ids)==set(ids)


def test_duplicate_location_names_and_unknown_members_are_rejected():
    value=project();stack=QUndoStack();stack.push(CreateLocationCommand(value,"atrium",location_id="location:a"))
    with pytest.raises(ValueError):CreateLocationCommand(value,"atrium",location_id="location:b")
    with pytest.raises(ValueError):CreateLocationCommand(value,"bad",member_object_ids=("semantic:missing",))


def test_deleted_member_is_retained_as_a_clean_validation_diagnostic():
    value=project();member=value.semantic_world.objects[0].id;QUndoStack().push(CreateLocationCommand(value,"atrium",member_object_ids=(member,),location_id="location:a"));value.semantic_world.objects[:]=[obj for obj in value.semantic_world.objects if obj.id!=member]
    diagnostics=LocationService().validate(value);assert len(diagnostics)==1 and diagnostics[0].code=="MISSING_LOCATION_MEMBER"


def test_delete_location_is_undoable():
    value=project();stack=QUndoStack();stack.push(CreateLocationCommand(value,"atrium",location_id="location:a"));stack.push(DeleteLocationCommand(value,"location:a"));assert not LocationService().all(value)
    stack.undo();assert LocationService().all(value)[0].id=="location:a"
