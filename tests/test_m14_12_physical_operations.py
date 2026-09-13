import copy
import pytest
from PySide6.QtGui import QUndoStack

from dmd.core.geometry import create_box_brush
from dmd.gui.commands import CleanupWallJunctionsCommand,DeletePhysicalBrushCommand,MergePhysicalBrushesCommand,TransformPhysicalBrushesCommand,TransformPhysicalGroupsCommand,UngroupPhysicalBrushesCommand
from dmd.project import DMDProject,PhysicalEditingService,PhysicalObject,PhysicalOperationsService,ProjectIdentity,SemanticObject


def project_with(brushes,roles=None,materials=None):
    brushes=tuple(create_box_brush(*bounds,(materials or ["textures/common/caulk"]*len(brushes))[index]) for index,bounds in enumerate(brushes));obj=PhysicalObject("physical:test","Test Walls","BRUSH_GROUP",brushes,"semantic:test",properties={"provenance":"GENERATED_PHYSICAL","physical_group_state":"GENERATED_CURRENT","internal_edit_locked":True,"brush_ids":[f"brush:test:{i}" for i in range(len(brushes))],"brush_roles":roles or ["WALL"]*len(brushes),"component_unlocked_ids":[f"brush:test:{i}" for i in range(len(brushes))],"advanced_unlocked_ids":[]});project=DMDProject(ProjectIdentity("project:test","Test"));project.physical_world.objects.append(obj);return project


def test_safe_merge_is_atomic_undoable_and_records_provenance():
    project=project_with([(0,0,0,16,16,16),(16,0,0,32,16,16)]);before=copy.deepcopy(project.physical_world.objects);stack=QUndoStack();stack.push(MergePhysicalBrushesCommand(project,("brush:test:0","brush:test:1")))
    obj=project.physical_world.objects[0];assert len(obj.brushes)==1 and obj.properties["merge_provenance"]["method"]=="SAFE_CONVEX_UNION" and obj.properties["physical_group_state"]=="MANUALLY_MODIFIED"
    stack.undo();assert project.physical_world.objects==before
    stack.redo();assert len(project.physical_world.objects[0].brushes)==1


@pytest.mark.parametrize("bounds,code",[([(0,0,0,16,16,16),(16,16,0,32,32,16)],"MERGE_NON_CONVEX_UNION"), ([(0,0,0,16,16,16),(32,0,0,48,16,16)],"MERGE_NON_CONVEX_UNION")])
def test_merge_rejects_nonconvex_or_disconnected(bounds,code):
    project=project_with(bounds)
    with pytest.raises(ValueError,match=code):MergePhysicalBrushesCommand(project,("brush:test:0","brush:test:1"))


def test_merge_rejects_material_floor_and_opening():
    project=project_with([(0,0,0,16,16,16),(16,0,0,32,16,16)],materials=["a","b"])
    with pytest.raises(ValueError,match="MERGE_MATERIAL_MISMATCH"):MergePhysicalBrushesCommand(project,("brush:test:0","brush:test:1"))
    project=project_with([(0,0,0,16,16,16),(16,0,0,32,16,16)],roles=["FLOOR","WALL"])
    with pytest.raises(ValueError,match="MERGE_WALL_ONLY"):MergePhysicalBrushesCommand(project,("brush:test:0","brush:test:1"))
    project=project_with([(0,0,0,16,16,16),(16,0,0,32,16,16)]);project.physical_world.openings.append({"source_semantic_id":"semantic:test","target_semantic_id":"semantic:other"})
    with pytest.raises(ValueError,match="MERGE_PROTECTED_OPENING"):MergePhysicalBrushesCommand(project,("brush:test:0","brush:test:1"))


def test_cleanup_removes_only_proven_redundant_wall_and_is_idempotent():
    project=project_with([(0,0,0,32,16,16),(8,0,0,16,16,16),(0,0,-8,32,16,0)],roles=["WALL_01","WALL_02","FLOOR"]);floor=copy.deepcopy(project.physical_world.objects[0].brushes[2]);stack=QUndoStack();command=CleanupWallJunctionsCommand(project);stack.push(command)
    obj=project.physical_world.objects[0];assert len(obj.brushes)==2 and obj.brushes[1]==floor and command.plan.changed
    assert not PhysicalOperationsService().cleanup_wall_junctions(project).changed
    stack.undo();assert len(project.physical_world.objects[0].brushes)==3


def test_cleanup_preserves_opening_owners_and_reports_safe_limitation():
    project=project_with([(0,0,0,32,16,16),(8,0,0,16,16,16)]);project.physical_world.openings.append({"source_semantic_id":"semantic:test","target_semantic_id":"semantic:other"});plan=PhysicalOperationsService().cleanup_wall_junctions(project)
    assert not plan.changed and any(record.code=="PROTECTED_OPENING" for record in plan.records)


def test_delete_generated_child_requires_explicit_unlock():
    project=project_with([(0,0,0,16,16,16)]);obj=project.physical_world.objects[0];obj.properties["component_unlocked_ids"]=[]
    with pytest.raises(ValueError,match="PHYSICAL_COMPONENT_LOCKED"):DeletePhysicalBrushCommand(project,"brush:test:0")
    obj.properties["component_unlocked_ids"]=["brush:test:0"];DeletePhysicalBrushCommand(project,"brush:test:0").redo();assert not project.physical_world.objects


def test_opening_network_auto_includes_connected_pair_in_one_group_transform():
    project=project_with([(0,0,0,16,16,16)]);first=project.physical_world.objects[0];second=copy.deepcopy(first);second.id="physical:other";second.semantic_object_id="semantic:other";second.properties["brush_ids"]=["brush:other:0"];second.brushes=(create_box_brush(16,0,0,32,16,16,"textures/common/caulk"),);project.physical_world.objects.append(second);project.physical_world.openings.append({"source_semantic_id":"semantic:test","target_semantic_id":"semantic:other"})
    command=TransformPhysicalGroupsCommand(project,(first.id,),"MOVE",(16,0,0));assert command.requested_ids==(first.id,) and command.auto_included_ids==(second.id,);command.redo();assert plane_bounds(project.physical_world.objects[0].brushes[0])[0]==16 and plane_bounds(project.physical_world.objects[1].brushes[0])[0]==32


def test_opening_owner_wall_cannot_be_scaled_or_deleted_individually():
    project=project_with([(0,0,0,16,16,16)]);project.physical_world.openings.append({"source_semantic_id":"semantic:test","target_semantic_id":"semantic:other"})
    with pytest.raises(ValueError,match="PHYSICAL_OPENING_WALL_PROTECTED"):TransformPhysicalBrushesCommand(project,("brush:test:0",),"SCALE",(1.1,1,1))
    with pytest.raises(ValueError,match="PHYSICAL_OPENING_WALL_PROTECTED"):DeletePhysicalBrushCommand(project,"brush:test:0")


def plane_bounds(brush):
    from dmd.project import PlaneSolidService
    return PlaneSolidService().analyze(brush).metrics.bounds


def test_group_corner_resize_uses_common_pivot_and_keeps_internal_lock():
    project=project_with([(0,0,0,32,32,8),(0,0,8,8,32,64),(24,0,8,32,32,64)],roles=["FLOOR","WALL_01","WALL_02"]);obj=project.physical_world.objects[0];before=[plane_bounds(brush) for brush in obj.brushes];command=TransformPhysicalGroupsCommand(project,(obj.id,),"SCALE",(2,1.5,1));command.redo();after=[plane_bounds(brush) for brush in obj.brushes]
    assert command.pivot==(16,16,32) and obj.properties["internal_edit_locked"] and obj.properties["physical_group_state"]=="GENERATED_TRANSFORMED"
    assert after[0][3]-after[0][0]==2*(before[0][3]-before[0][0]) and after[0][4]-after[0][1]==1.5*(before[0][4]-before[0][1])
    assert all(plane_bounds(brush) for brush in obj.brushes)


def test_ungroup_generated_brushes_creates_independent_objects_and_undo_restores_group():
    project=project_with([(0,0,0,32,32,8),(0,0,8,8,32,64),(24,0,8,32,32,64)],roles=["FLOOR","WALL_01","WALL_02"]);group=project.physical_world.objects[0];project.semantic_world.objects.append(SemanticObject("semantic:test","Source","ROOM","deck:test",generated_object_ids=[group.id]));before=copy.deepcopy(group)
    command=UngroupPhysicalBrushesCommand(project,(group.id,));command.redo();assert len(project.physical_world.objects)==3 and all(len(obj.brushes)==1 and obj.properties["physical_group_state"]=="UNGROUPED" and not obj.properties["internal_edit_locked"] for obj in project.physical_world.objects);assert len(project.semantic_world.objects[0].generated_object_ids)==3
    untouched=copy.deepcopy(project.physical_world.objects[1].brushes[0]);TransformPhysicalBrushesCommand(project,(command.brush_ids[0],),"MOVE",(16,0,0)).redo();assert project.physical_world.objects[0].brushes[0]!=before.brushes[0] and project.physical_world.objects[1].brushes[0]==untouched
    command.undo();assert project.physical_world.objects==[before] and project.semantic_world.objects[0].generated_object_ids==[before.id]


def test_group_rotation_45_auto_includes_opening_network_and_preserves_record():
    project=project_with([(0,0,0,16,16,16)]);first=project.physical_world.objects[0];second=copy.deepcopy(first);second.id="physical:other";second.semantic_object_id="semantic:other";second.properties["brush_ids"]=["brush:other:0"];second.brushes=(create_box_brush(16,0,0,32,16,16,"textures/common/caulk"),);project.physical_world.objects.append(second);opening={"id":"opening:test","source_semantic_id":"semantic:test","target_semantic_id":"semantic:other","physical_csg":"BOTH_BOUNDARIES"};project.physical_world.openings.append(copy.deepcopy(opening));command=TransformPhysicalGroupsCommand(project,(first.id,),"ROTATE",(45,));command.redo()
    assert command.values==(45,) and command.auto_included_ids==(second.id,) and project.physical_world.openings==[opening] and all(plane_bounds(brush) for obj in project.physical_world.objects for brush in obj.brushes)


def test_unlocked_individual_handle_equivalent_changes_only_selected_wall():
    project=project_with([(0,0,0,32,32,8),(0,0,8,8,32,64),(24,0,8,32,32,64)],roles=["FLOOR","WALL_01","WALL_02"]);obj=project.physical_world.objects[0];before=copy.deepcopy(obj.brushes);command=TransformPhysicalBrushesCommand(project,("brush:test:1",),"SCALE",(1.25,1,1));command.redo()
    assert obj.brushes[0]==before[0] and obj.brushes[1]!=before[1] and obj.brushes[2]==before[2] and obj.properties["physical_group_state"]=="MANUALLY_MODIFIED" and plane_bounds(obj.brushes[1])


def test_invalid_handle_equivalent_resize_preserves_original():
    project=project_with([(0,0,0,16,16,16)]);before=copy.deepcopy(project.physical_world.objects[0].brushes)
    with pytest.raises(ValueError,match="PHYSICAL_SCALE_INVALID"):TransformPhysicalBrushesCommand(project,("brush:test:0",),"SCALE",(0,1,1))
    assert project.physical_world.objects[0].brushes==before
