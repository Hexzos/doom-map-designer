import copy
from pathlib import Path

import pytest
from PySide6.QtGui import QUndoStack

from dmd.core.geometry import create_box_brush
from dmd.gui.commands import GeneratePhysicalGeometryCommand,MoveVectorObjectCommand,RebuildPhysicalScopeCommand,SetAuthoringLockCommand
from dmd.persistence import DmdProjectStore,deserialize_project,serialize_project
from dmd.project import (CommitScope,LocationService,PhysicalCommitService,PhysicalObject,PhysicalStatus,
    ProposalState,SafetyStatus,derive_physical_status,physical_fingerprint)

ROOT=Path(__file__).resolve().parents[1];REFERENCE=ROOT/"tests"/"fixtures"/"legacy"/"projects"/"dmd_m14_3_reference.dmd"
def project():return DmdProjectStore().open(REFERENCE)


def test_brush_proposal_is_non_destructive_and_reports_metadata():
    value=project();before=copy.deepcopy(value.physical_world);proposal=PhysicalCommitService().propose(value,("semantic:room-a",),CommitScope.SELECTED)
    unit=next(item for item in proposal.units if item.semantic_object_id=="semantic:room-a");assert proposal.can_commit and proposal.proposed_brush_count>0 and unit.state is ProposalState.NEW
    assert unit.rebuild_unit_id=="rebuild:semantic:room-a" and unit.authoring_revision==1 and unit.physical_object.properties["semantic_source_id"]==unit.semantic_object_id
    assert value.physical_world==before


@pytest.mark.parametrize("object_id",("semantic:room-a","semantic:corridor-a","semantic:solid-a"))
def test_existing_backend_generates_room_corridor_and_solid(object_id):
    value=project();proposal=PhysicalCommitService().propose(value,(object_id,),CommitScope.SELECTED);assert proposal.can_commit and proposal.proposed_brush_count>0
    result=PhysicalCommitService().commit(value,proposal);obj=value.semantic_world.get(object_id);physical=next(item for item in value.physical_world.objects if item.semantic_object_id==object_id)
    assert result.brush_count>0 and derive_physical_status(obj) is PhysicalStatus.CURRENT and obj.properties["authoring_locked"]
    assert physical.semantic_object_id==object_id and physical.properties["generator"]=="M14.3_EXISTING_BACKEND"


def test_partial_then_ready_commit_does_not_freeze_entire_import():
    value=project();service=PhysicalCommitService();service.commit(value,service.propose(value,("semantic:room-a",),CommitScope.SELECTED))
    assert derive_physical_status(value.semantic_world.get("semantic:room-a")) is PhysicalStatus.CURRENT
    assert derive_physical_status(value.semantic_world.get("semantic:room-b")) is PhysicalStatus.NOT_GENERATED
    assert value.get_import("import:m14-3").state.value=="RESOLVED"
    service.commit(value,service.propose(value,scope=CommitScope.READY_OBJECTS));assert len(value.physical_world.objects)==5


def test_transaction_with_blocked_unit_commits_none():
    value=project();value.semantic_world.get("semantic:room-b").footprint=((0,0),(64,64),(0,64),(64,0));before=copy.deepcopy(value.physical_world)
    proposal=PhysicalCommitService().propose(value,scope=CommitScope.READY_OBJECTS);assert not proposal.can_commit and any(unit.state is ProposalState.BLOCKED for unit in proposal.units)
    with pytest.raises(ValueError):PhysicalCommitService().commit(value,proposal)
    assert value.physical_world==before


def test_curve_is_preserved_in_authoring_and_derived_as_grid_safe_bevels():
    value=project();obj=value.semantic_world.get("semantic:room-a")
    obj.footprint=((0,0),(128,0),(128,96),(124,104),(116,112),(104,124),(96,128),(0,128))
    obj.properties.update({"curve_representation":"PARAMETRIC_RADIUS","corner_radius_segments":6,"corner_radius_grid_size":16.0})
    authored=copy.deepcopy(obj.footprint)
    proposal=PhysicalCommitService().propose(value,(obj.id,),CommitScope.SELECTED)
    assert proposal.can_commit and obj.footprint==authored
    physical=proposal.units[0].physical_object;approximation=physical.properties["curve_approximation"]
    assert approximation["method"]=="GRID_COMPATIBLE_BEVEL_CHAIN"
    assert approximation["source_geometry_mutated"] is False
    assert approximation["derived_vertex_count"]<approximation["source_vertex_count"]


def test_curve_grid_collapse_blocks_proposal_with_structured_diagnostic():
    value=project();obj=value.semantic_world.get("semantic:room-a");obj.footprint=((1,1),(6,1),(6,6),(1,6))
    obj.properties.update({"curve_representation":"PARAMETRIC_RADIUS","corner_radius_segments":4,"corner_radius_grid_size":16.0})
    proposal=PhysicalCommitService().propose(value,(obj.id,),CommitScope.SELECTED)
    assert not proposal.can_commit and proposal.units[0].diagnostics[0].code=="CURVE_APPROXIMATION_COLLAPSED"


def test_all_commit_scopes_resolve_the_expected_authoritative_units():
    value=project();service=PhysicalCommitService();all_ids={obj.id for obj in value.semantic_world.objects}
    assert set(service.propose(value,scope=CommitScope.ALL).affected_ids)==all_ids
    assert set(service.propose(value,scope=CommitScope.READY_OBJECTS).affected_ids)==all_ids
    assert set(service.propose(value,scope=CommitScope.ENTIRE_IMPORT,import_id="import:m14-3").affected_ids)==all_ids
    assert set(service.propose(value,("semantic:room-b",),CommitScope.AFFECTED).affected_ids)=={"semantic:room-b","semantic:corridor-a"}


def test_irregular_decomposition_and_multi_deck_z_are_preserved_in_proposal():
    value=project();proposal=PhysicalCommitService().propose(value,scope=CommitScope.READY_OBJECTS);units={item.semantic_object_id:item for item in proposal.units}
    assert units["semantic:room-b"].brush_count>6
    assert units["semantic:room-a"].physical_object.properties["base_z"]==0
    assert units["semantic:room-c"].physical_object.properties["base_z"]==256


def test_generate_command_undo_redo_restores_exact_state():
    value=project();before=serialize_project(value);proposal=PhysicalCommitService().propose(value,scope=CommitScope.READY_OBJECTS);stack=QUndoStack();stack.push(GeneratePhysicalGeometryCommand(value,proposal));after=serialize_project(value)
    assert after!=before;stack.undo();assert serialize_project(value)==before;stack.redo();assert serialize_project(value)==after


def test_selective_edit_is_stale_without_automatic_rebuild_then_rebuilds_affected():
    value=project();service=PhysicalCommitService();service.commit(value,service.propose(value,scope=CommitScope.READY_OBJECTS));room=value.semantic_world.get("semantic:room-b");corridor=value.semantic_world.get("semantic:corridor-a")
    before_physical=copy.deepcopy(value.physical_world);QUndoStack().push(SetAuthoringLockCommand(value,(room.id,),False));QUndoStack().push(MoveVectorObjectCommand(value,room.id,16,0))
    assert derive_physical_status(room) is PhysicalStatus.PHYSICAL_STALE and value.physical_world==before_physical
    proposal=service.propose(value,(room.id,),CommitScope.AFFECTED);assert set(proposal.affected_ids)=={room.id,corridor.id}
    service.commit(value,proposal);assert derive_physical_status(value.semantic_world.get(room.id)) is PhysicalStatus.CURRENT


def test_selective_rebuild_preserves_unrelated_ids_fingerprints_revisions_and_deck2():
    value=project();service=PhysicalCommitService();service.commit(value,service.propose(value,scope=CommitScope.READY_OBJECTS));room=value.semantic_world.get("semantic:room-b");affected={room.id,"semantic:corridor-a"}
    unrelated={item.semantic_object_id:(item.id,physical_fingerprint(item),value.semantic_world.get(item.semantic_object_id).properties["physical_revision"]) for item in value.physical_world.objects if item.semantic_object_id not in affected}
    room.properties["authoring_locked"]=False;QUndoStack().push(MoveVectorObjectCommand(value,room.id,16,0));service.commit(value,service.propose(value,(room.id,),CommitScope.AFFECTED))
    after={item.semantic_object_id:(item.id,physical_fingerprint(item),value.semantic_world.get(item.semantic_object_id).properties["physical_revision"]) for item in value.physical_world.objects if item.semantic_object_id not in affected}
    assert after==unrelated and "semantic:room-c" in after


def test_unrelated_manual_physical_is_preserved_and_affected_manual_conflict_blocks():
    value=project();service=PhysicalCommitService();manual=PhysicalObject("physical:manual","Manual","BRUSH_GROUP",(create_box_brush(700,0,0,732,32,32),),properties={"provenance":"MANUAL_PHYSICAL"});value.physical_world.objects.append(manual);fingerprint=physical_fingerprint(manual)
    proposal=service.propose(value,("semantic:room-a",),CommitScope.SELECTED);service.commit(value,proposal);assert physical_fingerprint(next(item for item in value.physical_world.objects if item.id==manual.id))==fingerprint
    manual=next(item for item in value.physical_world.objects if item.id==manual.id);manual.properties["affected_semantic_ids"]=["semantic:room-b"];blocked=service.propose(value,("semantic:room-b",),CommitScope.SELECTED);assert blocked.conflicts==(manual.id,) and not blocked.can_commit


def test_location_membership_survives_selective_rebuild():
    value=project();value.extensions["org.doom-map-designer.locations-v1"]={"locations":[{"id":"location:maintenance","internal_name":"maintenance","display_name":"Maintenance Corridor","member_object_ids":["semantic:corridor-a","semantic:room-b"]}]};before=LocationService().all(value)
    service=PhysicalCommitService();service.commit(value,service.propose(value,scope=CommitScope.READY_OBJECTS));room=value.semantic_world.get("semantic:room-b");room.properties["authoring_locked"]=False;QUndoStack().push(MoveVectorObjectCommand(value,room.id,8,0));service.commit(value,service.propose(value,(room.id,),CommitScope.AFFECTED));assert LocationService().all(value)==before


def test_save_reopen_is_deterministic_with_physical_fingerprints():
    value=project();service=PhysicalCommitService();service.commit(value,service.propose(value,scope=CommitScope.READY_OBJECTS));payload=serialize_project(value);loaded=deserialize_project(payload)
    assert serialize_project(loaded)==payload and physical_fingerprint(loaded.physical_world.objects)==physical_fingerprint(value.physical_world.objects)


def test_rebuild_command_undo_redo_restores_selective_states():
    value=project();service=PhysicalCommitService();service.commit(value,service.propose(value,scope=CommitScope.READY_OBJECTS));room=value.semantic_world.get("semantic:room-b");room.properties["authoring_locked"]=False;QUndoStack().push(MoveVectorObjectCommand(value,room.id,8,0));before=serialize_project(value);stack=QUndoStack();stack.push(RebuildPhysicalScopeCommand(value,service.propose(value,(room.id,),CommitScope.AFFECTED)));after=serialize_project(value)
    stack.undo();assert serialize_project(value)==before;stack.redo();assert serialize_project(value)==after
