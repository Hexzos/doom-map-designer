import copy
from pathlib import Path

import pytest
from PySide6.QtGui import QUndoStack

from dmd.gui.commands import MoveVectorObjectCommand,SetAuthoringLockCommand,SvgAuthoringPropertyCommand
from dmd.persistence import DmdProjectStore,deserialize_project,serialize_project
from dmd.project import (BrushSafetyService,DependencyAnalyzer,PhysicalStatus,RebuildAnalyzer,
    RebuildScope,SafetyStatus,SealSafetyService,authoring_revision,derive_physical_status,
    effective_authoring_locked,physical_revision)


ROOT=Path(__file__).resolve().parents[1];REFERENCE=ROOT/"tests"/"fixtures"/"legacy"/"projects"/"dmd_m14_reference.dmd"
def project():return DmdProjectStore().open(REFERENCE)


def test_selective_lock_is_persistent_undoable_and_does_not_change_physical():
    value=project();obj=value.semantic_world.get("semantic:m14-room");physical=copy.deepcopy(value.physical_world);stack=QUndoStack()
    stack.push(SetAuthoringLockCommand(value,(obj.id,),True));assert effective_authoring_locked(value,obj)
    with pytest.raises(ValueError):MoveVectorObjectCommand(value,obj.id,16,0)
    stack.undo();assert not effective_authoring_locked(value,obj)
    assert deserialize_project(serialize_project(value)).semantic_world.get(obj.id).properties.get("authoring_locked") is None
    assert value.physical_world==physical


def test_explicit_unlock_overrides_committed_default_policy():
    value=project();obj=next(item for item in value.semantic_world.objects if any(item.id in session.semantic_object_ids and session.state.value=="COMMITTED" for session in value.imports))
    assert effective_authoring_locked(value,obj)
    QUndoStack().push(SetAuthoringLockCommand(value,(obj.id,),False));assert not effective_authoring_locked(value,obj)


def test_geometry_and_semantic_changes_advance_one_authoring_revision_and_undo_exactly():
    value=project();obj=value.semantic_world.get("semantic:m14-room");stack=QUndoStack();before=copy.deepcopy(obj);revision=authoring_revision(obj)
    stack.push(MoveVectorObjectCommand(value,obj.id,16,0));assert authoring_revision(obj)==revision+1
    stack.push(SvgAuthoringPropertyCommand(value,obj.id,"height",obj.height+16));assert authoring_revision(obj)==revision+2
    stack.undo();stack.undo();assert obj.footprint==before.footprint and obj.height==before.height and obj.properties==before.properties


def test_physical_revision_status_is_derived_without_generation():
    value=project();obj=value.semantic_world.get("semantic:m14-room");obj.properties["authoring_revision"]=4
    assert physical_revision(obj) is None and derive_physical_status(obj) is PhysicalStatus.NOT_GENERATED
    obj.properties["physical_revision"]=4;assert derive_physical_status(obj) is PhysicalStatus.CURRENT
    obj.properties["authoring_revision"]=5;assert derive_physical_status(obj) is PhysicalStatus.PHYSICAL_STALE


def test_relationship_dependencies_and_affected_rebuild_are_explicit_only():
    value=project();room=value.semantic_world.get("semantic:m14-room");other=next(obj for obj in value.semantic_world.objects if obj.id!=room.id)
    value.semantic_world.relationships=[{"id":"relationship:structural","kind":"OPENING_BOUNDARY","source_id":room.id,"target_id":other.id}]
    dependencies=DependencyAnalyzer().dependencies(value);assert dependencies and dependencies[0].relationship_id=="relationship:structural"
    physical=copy.deepcopy(value.physical_world);plan=RebuildAnalyzer().plan(value,(room.id,),RebuildScope.AFFECTED)
    assert set(plan.affected_ids)=={room.id,other.id} and value.physical_world==physical


def test_unrelated_nearby_geometry_is_not_inferred_as_dependency():
    value=project();ids=tuple(obj.id for obj in value.semantic_world.objects[:2]);assert DependencyAnalyzer().affected_ids(value,(ids[0],))==(ids[0],)


def test_valid_rectangle_is_safe_and_invalid_geometry_is_blocked():
    value=project();obj=value.semantic_world.get("semantic:m14-room");assert BrushSafetyService().evaluate(value,obj).status in {SafetyStatus.SAFE,SafetyStatus.WARNING}
    obj.footprint=((0,0),(64,64),(0,64),(64,0));report=BrushSafetyService().evaluate(value,obj)
    assert report.status is SafetyStatus.BLOCKED and report.diagnostics


def test_concavity_reports_decomposition_and_thick_hollow_blocks():
    value=project();obj=value.semantic_world.get("semantic:m14-room");obj.footprint=((0,0),(128,0),(128,32),(32,32),(32,128),(0,128));obj.thickness=8
    report=BrushSafetyService().evaluate(value,obj);assert report.expected_convex_parts>1 and report.status is SafetyStatus.WARNING
    obj.thickness=80;assert BrushSafetyService().evaluate(value,obj).status is SafetyStatus.BLOCKED


def test_fine_grid_curve_and_deliberate_gap_are_conservative_warnings():
    value=project();obj=value.semantic_world.get("semantic:m14-room");obj.footprint=((1,1),(129,1),(129,129),(1,129));obj.properties["radius"]=8
    report=BrushSafetyService().evaluate(value,obj);assert report.grid.off_architectural_grid and report.curves.present and report.status is SafetyStatus.WARNING
    obj.properties["structural_gaps"]=["east wall"]
    seal=SealSafetyService().evaluate(value,obj);assert seal.status is SafetyStatus.WARNING and any(item.code=="LEAK_RISK" for item in seal.diagnostics)
