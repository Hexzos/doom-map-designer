import copy
from pathlib import Path

import pytest
from PySide6.QtGui import QUndoStack

from dmd.gui.commands import AddVertexCommand,ChamferCornerCommand,CreateSemanticShapeCommand,DeleteSemanticShapeCommand,DeleteVertexCommand,DuplicateSemanticObjectCommand,MirrorVectorObjectCommand,MoveEdgeCommand,MoveVectorObjectCommand,MoveVertexCommand,MoveVerticesCommand,PositionVectorObjectCommand,RadiusCornerCommand,ResizeVectorObjectCommand,RotateVectorObjectCommand,ScaleVectorObjectCommand,align_objects
from dmd.persistence import DmdProjectStore
from dmd.project import AssemblyPreviewService,AuthoringReadinessService,EditableGeometryService,display_kind,validate_project


ROOT=Path(__file__).resolve().parents[1];REFERENCE=ROOT/"tests"/"fixtures"/"legacy"/"projects"/"dmd_m14_reference.dmd"


def project():return DmdProjectStore().open(REFERENCE)


class Document:
    def __init__(self):self.undo_stack=QUndoStack();self.changes=0
    def push(self,command):self.undo_stack.push(command)
    def begin_macro(self,text):self.undo_stack.beginMacro(text)
    def end_macro(self):self.undo_stack.endMacro()
    def changed(self):self.changes+=1


def test_object_move_resize_rotate_scale_preserve_authoring_identity():
    value=project();obj=value.semantic_world.get("semantic:m14-room");identity=(obj.id,obj.kind,obj.deck_id,obj.construction,obj.height,obj.thickness,obj.base_z);stack=QUndoStack()
    stack.push(MoveVectorObjectCommand(value,obj.id,16,-8));stack.push(ResizeVectorObjectCommand(value,obj.id,256,192));stack.push(RotateVectorObjectCommand(value,obj.id,45));stack.push(ScaleVectorObjectCommand(value,obj.id,.5,2))
    assert (obj.id,obj.kind,obj.deck_id,obj.construction,obj.height,obj.thickness,obj.base_z)==identity
    assert obj.properties["geometry_revision"]==4 and obj.properties["brush_safe"]=="NOT_EVALUATED"
    for _ in range(4):stack.undo()
    assert obj.footprint==((192,0),(384,0),(384,128),(192,128))
    for _ in range(4):stack.redo()
    assert obj.properties["geometry_revision"]==4


def test_exact_position_and_size_are_numeric_and_finite():
    value=project();obj=value.semantic_world.get("semantic:m14-room");stack=QUndoStack();stack.push(PositionVectorObjectCommand(value,obj.id,32,48));stack.push(ResizeVectorObjectCommand(value,obj.id,512,384));metrics=EditableGeometryService().validate(obj).metrics
    assert metrics.bounds[:2]==(32,48) and (metrics.width,metrics.height)==(512,384)
    with pytest.raises(ValueError):PositionVectorObjectCommand(value,obj.id,float("nan"),0)
    with pytest.raises(ValueError):ResizeVectorObjectCommand(value,obj.id,0,128)


def test_drag_commands_compress_by_gesture():
    value=project();obj=value.semantic_world.get("semantic:m14-room");stack=QUndoStack()
    for dx in (1,4,8,16):stack.push(MoveVectorObjectCommand(value,obj.id,dx,0,gesture_id="drag:room"))
    assert stack.count()==1 and obj.footprint[0]==(208,0)
    stack.undo();assert obj.footprint[0]==(192,0)


def test_duplicate_has_new_id_and_dmd_provenance():
    value=project();source=value.semantic_world.get("semantic:m14-room");stack=QUndoStack();command=DuplicateSemanticObjectCommand(value,source.id);stack.push(command);duplicate=command.duplicate
    assert duplicate.id!=source.id and duplicate.source_id is None and duplicate.source_object_id is None
    assert duplicate.kind==source.kind and duplicate.deck_id==source.deck_id and duplicate.construction==source.construction
    assert duplicate.properties["geometry_origin"]=="AUTHORED"
    stack.undo();assert all(obj.id!=duplicate.id for obj in value.semantic_world.objects)
    stack.redo();assert value.semantic_world.get(duplicate.id).id==duplicate.id


@pytest.mark.parametrize("axis",("X","Y"))
def test_mirror_preserves_winding_and_validity(axis):
    value=project();obj=value.semantic_world.get("semantic:m14-room");before=EditableGeometryService().validate(obj);QUndoStack().push(MirrorVectorObjectCommand(value,obj.id,axis));after=EditableGeometryService().validate(obj)
    assert before.valid and after.valid and after.metrics.area==before.metrics.area


def test_node_vertex_move_multi_move_and_invalid_state_diagnostic():
    value=project();obj=value.semantic_world.get("semantic:m14-room");physical=copy.deepcopy(value.physical_world);stack=QUndoStack();stack.push(MoveVertexCommand(value,obj.id,0,176,0));stack.push(MoveVerticesCommand(value,obj.id,(0,1),0,16))
    assert obj.id=="semantic:m14-room" and obj.footprint[:2]==((176,16),(384,16))
    stack.push(MoveVertexCommand(value,obj.id,0,*obj.footprint[2]));result=EditableGeometryService().validate(obj)
    assert not result.valid and result.diagnostics[0].code in {"ZERO_LENGTH_EDGE","SELF_INTERSECTION","ZERO_AREA"}
    assert not AuthoringReadinessService().evaluate(value,obj).ready and value.physical_world==physical
    stack.undo();assert EditableGeometryService().validate(obj).valid


def test_add_delete_vertex_and_minimum_polygon_protection():
    value=project();obj=value.semantic_world.get("semantic:m14-room");stack=QUndoStack();stack.push(AddVertexCommand(value,obj.id,0));assert len(obj.footprint)==5;stack.undo();assert len(obj.footprint)==4;stack.redo();stack.push(DeleteVertexCommand(value,obj.id,1));assert len(obj.footprint)==4
    triangle=value.semantic_world.get("semantic:m14-solid");triangle.footprint=triangle.footprint[:3]
    with pytest.raises(ValueError,match="MINIMUM_VERTEX_COUNT"):DeleteVertexCommand(value,triangle.id,0)


def test_edge_move_changes_both_endpoints_once_and_remains_valid():
    value=project();obj=value.semantic_world.get("semantic:m14-room");stack=QUndoStack();before=obj.footprint;stack.push(MoveEdgeCommand(value,obj.id,1,16,0,gesture_id="edge"))
    assert obj.footprint[1]==(400,0) and obj.footprint[2]==(400,128) and stack.count()==1
    assert EditableGeometryService().validate(obj).valid
    stack.undo();assert obj.footprint==before


def test_self_intersection_zero_edge_and_zero_area_are_detected():
    value=project();obj=value.semantic_world.get("semantic:m14-room");service=EditableGeometryService()
    for points,code in [(((0,0),(64,64),(0,64),(64,0)),"SELF_INTERSECTION"),(((0,0),(64,0),(64,0),(0,64)),"ZERO_LENGTH_EDGE"),(((0,0),(64,0),(128,0)),"ZERO_AREA")]:
        candidate=copy.deepcopy(obj);candidate.footprint=points;result=service.validate(candidate);assert not result.valid and code in {item.code for item in result.diagnostics}


def test_chamfer_is_grid_compatible_and_radius_is_parametric():
    value=project();obj=value.semantic_world.get("semantic:m14-room");stack=QUndoStack();stack.push(ChamferCornerCommand(value,obj.id,0,16));assert len(obj.footprint)==5 and obj.footprint[:2]==((192,16),(208,0));assert EditableGeometryService().validate(obj).valid
    stack.push(RadiusCornerCommand(value,obj.id,2,32));assert obj.properties["corner_radii"]["2"]==32 and obj.properties["curve_representation"]=="PARAMETRIC_RADIUS" and obj.properties["brush_safe"]=="NOT_EVALUATED"
    excessive=RadiusCornerCommand(value,obj.id,2,1000);assert excessive.new_properties["corner_radius_requested"]==1000
    assert 0<excessive.new_properties["corner_radius_effective"]<1000


@pytest.mark.parametrize("kind",("ROOM","CORRIDOR","SOLID","VOID","REFERENCE"))
def test_geometry_creation_is_reference_and_inherits_active_deck(kind):
    value=project();stack=QUndoStack();command=CreateSemanticShapeCommand(value,kind,"deck_upper",((0,0),(64,0),(64,64),(0,64)));stack.push(command);obj=command.created
    assert display_kind(obj.kind)=="REFERENCE" and obj.deck_id=="deck_upper" and obj.construction=="AUTO" and obj.id.startswith("semantic:")
    assert obj.source_id is None and obj.source_object_id is None and obj.properties["geometry_origin"]=="AUTHORED"
    assert obj.base_z==192 and not any(volume.object_id==obj.id for volume in AssemblyPreviewService().build(value).volumes)


def test_delete_editable_updates_import_membership_and_undo_restores():
    value=project();obj=value.semantic_world.get("semantic:m14-room");session=next(item for item in value.imports if obj.id in item.semantic_object_ids);stack=QUndoStack();stack.push(DeleteSemanticShapeCommand(value,obj.id));assert obj.id not in session.semantic_object_ids
    validate_project(value);stack.undo();assert value.semantic_world.get(obj.id) and obj.id in session.semantic_object_ids;validate_project(value)


def test_committed_and_granular_locks_block_all_geometry_mutation_and_delete():
    value=project();committed=value.semantic_world.get("semantic:m14-committed")
    for factory in (lambda:MoveVectorObjectCommand(value,committed.id,16,0),lambda:MoveVertexCommand(value,committed.id,0,0,0),lambda:DeleteSemanticShapeCommand(value,committed.id)):
        with pytest.raises(ValueError,match="COMMITTED_IMPORT_FROZEN"):factory()
    editable=value.semantic_world.get("semantic:m14-room");editable.properties["authoring_locked"]=True
    with pytest.raises(ValueError,match="COMMITTED_IMPORT_FROZEN"):MoveVectorObjectCommand(value,editable.id,16,0)


def test_alignment_is_one_compound_history_entry():
    value=project();document=Document();ids=("semantic:m14-room","semantic:m14-solid");align_objects(document,value,ids,"LEFT",document.changed);bounds=[EditableGeometryService().bounds(value.semantic_world.get(item).footprint) for item in ids]
    assert bounds[0][0]==bounds[1][0] and document.undo_stack.count()==1
    document.undo_stack.undo();assert EditableGeometryService().bounds(value.semantic_world.get(ids[0]).footprint)[0]!=EditableGeometryService().bounds(value.semantic_world.get(ids[1]).footprint)[0]
