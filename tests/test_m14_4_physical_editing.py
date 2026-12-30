import copy
from pathlib import Path

import pytest
from PySide6.QtGui import QUndoStack

from dmd.gui.commands import (CreateManualBrushCommand,DeletePhysicalBrushCommand,DuplicatePhysicalBrushCommand,
    MovePhysicalEdgeCommand,MovePhysicalFaceCommand,MovePhysicalVertexCommand,SetPhysicalStateCommand,TransformPhysicalBrushesCommand)
from dmd.persistence import DmdProjectStore,deserialize_project,serialize_project
from dmd.project import (CommitScope,LocationService,PhysicalCommitService,PhysicalEditingService,PhysicalProvenance,
    PhysicalSafetyStatus,PlaneSolidService,physical_fingerprint,physical_provenance)

ROOT=Path(__file__).resolve().parents[1];REFERENCE=ROOT/"tests"/"fixtures"/"legacy"/"projects"/"dmd_m14_3_reference.dmd"
def project():
    value=DmdProjectStore().open(REFERENCE);service=PhysicalCommitService();service.commit(value,service.propose(value,scope=CommitScope.READY_OBJECTS))
    editing=PhysicalEditingService()
    for obj in value.physical_world.objects:
        ids=list(editing.brush_ids(obj));obj.properties["component_unlocked_ids"]=ids;obj.properties["advanced_unlocked_ids"]=ids
    return value
def first_brush(value,semantic_id="semantic:room-a"):
    obj=next(item for item in value.physical_world.objects if item.semantic_object_id==semantic_id);return obj,PhysicalEditingService().brush_ids(obj)[0]


def test_plane_solid_adapter_exposes_actual_vertices_edges_bounds_and_safety():
    value=project();obj,brush_id=first_brush(value);report=PlaneSolidService().analyze(obj.brushes[0]);assert report.status is PhysicalSafetyStatus.SAFE and len(report.metrics.vertices)==8 and len(report.metrics.edges)==12 and report.metrics.approximate_volume>0
    ref=next(item for item in PhysicalEditingService().refs(value) if item.id==brush_id);assert ref.provenance is PhysicalProvenance.GENERATED_PHYSICAL


@pytest.mark.parametrize("operation,values",(("MOVE",(16,8,4)),("ROTATE",(45,)),("SCALE",(1.25,.75,1.5))))
def test_object_transforms_are_safe_undoable_and_preserve_unrelated(operation,values):
    value=project();obj,brush_id=first_brush(value);unrelated=next(item for item in value.physical_world.objects if item.semantic_object_id=="semantic:room-c");fingerprint=physical_fingerprint(unrelated);revision=value.semantic_world.get(obj.semantic_object_id).properties["physical_revision"];stack=QUndoStack();before=copy.deepcopy(obj.brushes[0]);stack.push(TransformPhysicalBrushesCommand(value,(brush_id,),operation,values));obj,_=PhysicalEditingService().find(value,brush_id)
    assert obj.brushes[0]!=before and physical_provenance(obj) is PhysicalProvenance.GENERATED_MODIFIED and obj.properties["physical_manual_divergence"] and obj.semantic_object_id=="semantic:room-a"
    assert value.semantic_world.get(obj.semantic_object_id).properties["physical_revision"]==revision and physical_fingerprint(unrelated)==fingerprint
    stack.undo();assert PhysicalEditingService().find(value,brush_id)[0].brushes[0]==before;stack.redo();assert physical_provenance(PhysicalEditingService().find(value,brush_id)[0]) is PhysicalProvenance.GENERATED_MODIFIED


def test_multi_brush_transform_is_transactional_and_one_history_entry():
    value=project();ids=tuple(ref.id for ref in PhysicalEditingService().refs(value)[:2]);stack=QUndoStack();stack.push(TransformPhysicalBrushesCommand(value,ids,"MOVE",(8,0,0),gesture_id="drag"));stack.push(TransformPhysicalBrushesCommand(value,ids,"MOVE",(8,0,0),gesture_id="drag"));assert stack.count()==1
    locked,_=PhysicalEditingService().find(value,ids[1]);locked.properties["physical_locked"]=True
    with pytest.raises(ValueError):TransformPhysicalBrushesCommand(value,ids,"MOVE",(16,0,0))


def test_face_push_pull_valid_and_zero_volume_blocked_without_mutation():
    value=project();obj,brush_id=first_brush(value);stack=QUndoStack();before=copy.deepcopy(obj.brushes[0]);stack.push(MovePhysicalFaceCommand(value,brush_id,0,8));assert PlaneSolidService().analyze(PhysicalEditingService().find(value,brush_id)[0].brushes[0]).status is PhysicalSafetyStatus.SAFE
    stack.undo();assert PhysicalEditingService().find(value,brush_id)[0].brushes[0]==before
    with pytest.raises(ValueError):MovePhysicalFaceCommand(value,brush_id,0,-16)
    assert PhysicalEditingService().find(value,brush_id)[0].brushes[0]==before


def test_limited_plane_coordinated_edge_edit_and_invalid_collapse():
    value=project();obj,brush_id=first_brush(value);before=copy.deepcopy(obj.brushes[0]);stack=QUndoStack();stack.push(MovePhysicalEdgeCommand(value,brush_id,0,(4,4,0)));assert PlaneSolidService().analyze(PhysicalEditingService().find(value,brush_id)[0].brushes[0]).status is PhysicalSafetyStatus.SAFE;stack.undo();assert PhysicalEditingService().find(value,brush_id)[0].brushes[0]==before
    with pytest.raises(ValueError):MovePhysicalEdgeCommand(value,brush_id,0,(16,192,0))


def test_plane_coordinated_vertex_edit_and_degenerate_collapse():
    value=project();obj,brush_id=first_brush(value);before=copy.deepcopy(obj.brushes[0]);stack=QUndoStack();stack.push(MovePhysicalVertexCommand(value,brush_id,0,(4,4,4)));assert PlaneSolidService().analyze(PhysicalEditingService().find(value,brush_id)[0].brushes[0]).status is PhysicalSafetyStatus.SAFE;stack.undo();assert PhysicalEditingService().find(value,brush_id)[0].brushes[0]==before
    metrics=PlaneSolidService().analyze(before).metrics;dx=metrics.bounds[3]-metrics.bounds[0];dy=metrics.bounds[4]-metrics.bounds[1];dz=metrics.bounds[5]-metrics.bounds[2]
    with pytest.raises(ValueError):MovePhysicalVertexCommand(value,brush_id,0,(dx,dy,dz))


def test_manual_block_create_duplicate_delete_and_invalid_bounds():
    value=project();stack=QUndoStack();create=CreateManualBrushCommand(value,"Block",(640,320,0,704,384,64),physical_id="physical:manual-block");stack.push(create);brush_id=create.created.properties["brush_ids"][0];assert physical_provenance(value.physical_world.objects[-1]) is PhysicalProvenance.MANUAL_PHYSICAL
    duplicate=DuplicatePhysicalBrushCommand(value,brush_id,physical_id="physical:manual-copy");stack.push(duplicate);assert duplicate.created.semantic_object_id is None and duplicate.created.properties["duplicated_from"]==brush_id
    copy_id=duplicate.created.properties["brush_ids"][0];stack.push(DeletePhysicalBrushCommand(value,copy_id));assert all(item.id!="physical:manual-copy" for item in value.physical_world.objects);stack.undo();assert any(item.id=="physical:manual-copy" for item in value.physical_world.objects)
    with pytest.raises(ValueError):CreateManualBrushCommand(value,"Bad",(0,0,0,0,64,64))


def test_generated_delete_marks_divergence_warning_and_undo_restores():
    value=project();obj,brush_id=first_brush(value);before=copy.deepcopy(obj);stack=QUndoStack();stack.push(DeletePhysicalBrushCommand(value,brush_id));current=next(item for item in value.physical_world.objects if item.id==obj.id);assert current.properties["structural_status"]=="WARNING" and current.properties["physical_manual_divergence"]
    stack.undo();assert next(item for item in value.physical_world.objects if item.id==obj.id)==before


def test_physical_lock_hide_and_persistence_are_separate_from_authoring_lock():
    value=project();obj,brush_id=first_brush(value);authoring=value.semantic_world.get(obj.semantic_object_id).properties["authoring_locked"];stack=QUndoStack();stack.push(SetPhysicalStateCommand(value,(obj.id,),"physical_locked",True));stack.push(SetPhysicalStateCommand(value,(obj.id,),"physical_hidden",True));assert obj.properties["physical_locked"] and obj.properties["physical_hidden"] and value.semantic_world.get(obj.semantic_object_id).properties["authoring_locked"]==authoring
    with pytest.raises(ValueError):TransformPhysicalBrushesCommand(value,(brush_id,),"MOVE",(8,0,0))
    loaded=deserialize_project(serialize_project(value));loaded_obj=next(item for item in loaded.physical_world.objects if item.id==obj.id);assert loaded_obj.properties["physical_locked"] and loaded_obj.properties["physical_hidden"]


def test_generated_modified_causes_m14_3_rebuild_conflict_without_silent_overwrite():
    value=project();obj,brush_id=first_brush(value);QUndoStack().push(TransformPhysicalBrushesCommand(value,(brush_id,),"MOVE",(8,0,0)));before=physical_fingerprint(obj);proposal=PhysicalCommitService().propose(value,(obj.semantic_object_id,),CommitScope.AFFECTED);assert proposal.conflicts==(obj.id,) and not proposal.can_commit
    with pytest.raises(ValueError):PhysicalCommitService().commit(value,proposal)
    assert physical_fingerprint(obj)==before


def test_location_membership_and_deck2_survive_physical_edit_and_round_trip():
    value=project();value.extensions["org.doom-map-designer.locations-v1"]={"locations":[{"id":"location:a","internal_name":"a","display_name":"A","member_object_ids":["semantic:room-a"]}]};locations=LocationService().all(value);deck2=next(item for item in value.physical_world.objects if item.semantic_object_id=="semantic:room-c");fingerprint=physical_fingerprint(deck2);obj,brush_id=first_brush(value);QUndoStack().push(TransformPhysicalBrushesCommand(value,(brush_id,),"MOVE",(8,0,0)));loaded=deserialize_project(serialize_project(value));assert LocationService().all(loaded)==locations and physical_fingerprint(next(item for item in loaded.physical_world.objects if item.id==deck2.id))==fingerprint
