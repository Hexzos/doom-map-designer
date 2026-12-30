import copy
from pathlib import Path

import pytest
from PySide6.QtGui import QUndoStack

from dmd.gui.commands import SetComponentUnlockCommand,TransformPhysicalBrushesCommand,TransformPhysicalGroupsCommand
from dmd.persistence import DmdProjectStore
from dmd.project import CommitScope,PhysicalCommitService,PhysicalEditingService,PlaneSolidService,physical_fingerprint


REFERENCE=Path(__file__).resolve().parents[1]/"tests"/"fixtures"/"legacy"/"projects"/"dmd_m14_3_reference.dmd"


def generated_project():
    project=DmdProjectStore().open(REFERENCE);commit=PhysicalCommitService();commit.commit(project,commit.propose(project,scope=CommitScope.READY_OBJECTS));return project


def center(brush):
    bounds=PlaneSolidService().analyze(brush).metrics.bounds
    return tuple((bounds[i]+bounds[i+3])/2 for i in range(3))


def test_generated_semantic_owner_is_an_internally_locked_physical_group():
    project=generated_project();obj=project.physical_world.objects[0]
    assert obj.semantic_object_id and obj.properties["internal_edit_locked"] is True
    assert obj.properties["physical_group_state"]=="GENERATED_CURRENT"
    assert len(obj.properties["brush_roles"])==len(obj.brushes)
    assert obj.properties["component_unlocked_ids"]==[]


def test_group_move_is_one_undoable_command_and_keeps_children_locked():
    project=generated_project();obj=project.physical_world.objects[0];before=copy.deepcopy(obj.brushes);stack=QUndoStack();stack.push(TransformPhysicalGroupsCommand(project,(obj.id,),"MOVE",(16,8,4)))
    assert stack.count()==1 and obj.properties["physical_group_state"]=="GENERATED_TRANSFORMED" and obj.properties["internal_edit_locked"]
    for old,new in zip(before,obj.brushes):assert tuple(b-a for a,b in zip(center(old),center(new)))==pytest.approx((16,8,4))
    stack.undo();assert obj.brushes==before;stack.redo();assert obj.properties["physical_group_state"]=="GENERATED_TRANSFORMED"


def test_multiple_groups_rotate_about_one_common_pivot_without_changing_sources():
    project=generated_project();objects=project.physical_world.objects[:2];semantic=copy.deepcopy(project.semantic_world);fingerprints={obj.id:physical_fingerprint(obj) for obj in objects};command=TransformPhysicalGroupsCommand(project,tuple(obj.id for obj in objects),"ROTATE",(90,));QUndoStack().push(command)
    assert project.semantic_world==semantic and all(physical_fingerprint(obj)!=fingerprints[obj.id] for obj in objects)
    assert all(obj.properties["physical_group_state"]=="GENERATED_TRANSFORMED" for obj in objects)


def test_child_requires_granular_unlock_and_floor_requires_advanced_unlock():
    project=generated_project();obj=project.physical_world.objects[0];brush_id=PhysicalEditingService().brush_ids(obj)[0]
    with pytest.raises(ValueError,match="PHYSICAL_COMPONENT_LOCKED"):TransformPhysicalBrushesCommand(project,(brush_id,),"MOVE",(8,0,0))
    SetComponentUnlockCommand(project,(brush_id,),True,False).redo()
    with pytest.raises(ValueError,match="ADVANCED_UNLOCK_REQUIRED"):TransformPhysicalBrushesCommand(project,(brush_id,),"MOVE",(8,0,0))
    stack=QUndoStack();stack.push(SetComponentUnlockCommand(project,(brush_id,),True,True));stack.push(TransformPhysicalBrushesCommand(project,(brush_id,),"MOVE",(8,0,0)))
    assert obj.properties["physical_group_state"]=="MANUALLY_MODIFIED" and obj.properties["physical_manual_divergence"]


def test_group_transform_and_manual_child_edit_both_protect_regeneration():
    for manual in (False,True):
        project=generated_project();obj=project.physical_world.objects[0]
        if manual:
            brush_id=PhysicalEditingService().brush_ids(obj)[0];SetComponentUnlockCommand(project,(brush_id,),True,True).redo();TransformPhysicalBrushesCommand(project,(brush_id,),"MOVE",(8,0,0)).redo()
        else:TransformPhysicalGroupsCommand(project,(obj.id,),"MOVE",(8,0,0)).redo()
        proposal=PhysicalCommitService().propose(project,(obj.semantic_object_id,),CommitScope.AFFECTED)
        assert obj.id in proposal.conflicts and not proposal.can_commit
