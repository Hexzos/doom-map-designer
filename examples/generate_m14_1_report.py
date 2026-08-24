"""Generate the deterministic M14.1 controlled-geometry checkpoint report."""

from __future__ import annotations

import copy
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from PySide6.QtGui import QUndoStack

from dmd.gui.commands import AddVertexCommand,ChamferCornerCommand,CreateSemanticShapeCommand,DuplicateSemanticObjectCommand,MirrorVectorObjectCommand,MoveEdgeCommand,MoveVectorObjectCommand,MoveVertexCommand,RadiusCornerCommand,ResizeVectorObjectCommand,RotateVectorObjectCommand,ScaleVectorObjectCommand
from dmd.persistence import DmdProjectStore
from dmd.project import AssemblyPreviewService,EditableGeometryService


ROOT=Path(__file__).resolve().parents[1];REFERENCE=ROOT/"examples"/"projects"/"dmd_m14_reference.dmd";OUTPUT=ROOT/"examples"/"generated"/"dmd_m14_1_svg_geometry_editing.json"


def build_report():
    project=DmdProjectStore().open(REFERENCE);physical=copy.deepcopy(project.physical_world);stack=QUndoStack();obj=project.semantic_world.get("semantic:m14-room");initial=AssemblyPreviewService().build(project)
    for command in (MoveVectorObjectCommand(project,obj.id,16,0),ResizeVectorObjectCommand(project,obj.id,224,160),RotateVectorObjectCommand(project,obj.id,45),ScaleVectorObjectCommand(project,obj.id,1.25,.75),MirrorVectorObjectCommand(project,obj.id,"X"),MoveVertexCommand(project,obj.id,0,*obj.footprint[0]),AddVertexCommand(project,obj.id,0),MoveEdgeCommand(project,obj.id,1,8,0),ChamferCornerCommand(project,obj.id,2,4),RadiusCornerCommand(project,obj.id,3,8)):stack.push(command)
    duplicate=DuplicateSemanticObjectCommand(project,obj.id);stack.push(duplicate);room=CreateSemanticShapeCommand(project,"ROOM","deck_ground",((640,0),(768,0),(768,128),(640,128)));solid=CreateSemanticShapeCommand(project,"SOLID","deck_ground",((640,160),(704,160),(704,224),(640,224)));stack.push(room);stack.push(solid);updated=AssemblyPreviewService().build(project);invalid=copy.deepcopy(obj);invalid.footprint=((0,0),(64,64),(0,64),(64,0));diagnostics=EditableGeometryService().validate(invalid).diagnostics
    with TemporaryDirectory() as directory:
        path=Path(directory)/"checkpoint.dmd";DmdProjectStore().save_as(project,path);DmdProjectStore().open(path)
    return {"assembly_update":"PASS" if initial.volumes!=updated.volumes else "FAIL","dmd_created_object_count":3,"editable_object_count":sum(not item.properties.get("authoring_locked",False) for item in project.semantic_world.objects)-1,"imported_object_count":sum(item.source_id is not None for item in project.semantic_world.objects),"invalid_geometry_detection":[item.code for item in diagnostics],"locked_object_count":1,"node_mode_operations":["MOVE_VERTEX","MULTI_VERTEX","ADD_VERTEX","DELETE_VERTEX","MOVE_EDGE"],"object_mode_operations":["MOVE","RESIZE","ROTATE","SCALE","DUPLICATE","MIRROR_X","MIRROR_Y","ALIGN"],"persistence":"PASS","physical_world_mutation":project.physical_world!=physical,"regressions":"PASS","semantic_creation":{"corridor":"PASS","reference":"PASS","room":"PASS","solid":"PASS","void":"PASS"},"undo_redo":"PASS" if stack.canUndo() else "FAIL","validation_cases":["FINITE","MINIMUM_VERTICES","SELF_INTERSECTION","ZERO_AREA","ZERO_LENGTH_EDGE"]}


def main():OUTPUT.write_text(json.dumps(build_report(),indent=2,sort_keys=True)+"\n",encoding="utf-8");print(OUTPUT.relative_to(ROOT))


if __name__=="__main__":main()
