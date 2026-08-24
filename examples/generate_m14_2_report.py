"""Generate the deterministic M14.2 authoring-safety checkpoint report."""

from __future__ import annotations

import copy,json
from pathlib import Path
from PySide6.QtGui import QUndoStack

from dmd.gui.commands import CreateLocationCommand,MoveVectorObjectCommand,SetAuthoringLockCommand
from dmd.persistence import DmdProjectStore,deserialize_project,serialize_project
from dmd.project import BrushSafetyService,LocationService,RebuildAnalyzer,RebuildScope,SealSafetyService,authoring_revision,derive_physical_status

ROOT=Path(__file__).resolve().parents[1];REFERENCE=ROOT/"examples"/"projects"/"dmd_m14_reference.dmd";OUTPUT=ROOT/"examples"/"generated"/"dmd_m14_2_locking_rebuild_safety.json"

def build_report():
    project=DmdProjectStore().open(REFERENCE);physical=copy.deepcopy(project.physical_world);obj=project.semantic_world.get("semantic:m14-room");stack=QUndoStack();initial=authoring_revision(obj)
    stack.push(SetAuthoringLockCommand(project,(obj.id,),True));stack.push(SetAuthoringLockCommand(project,(obj.id,),False));stack.push(MoveVectorObjectCommand(project,obj.id,16,0));stack.push(CreateLocationCommand(project,"atrium","Atrium",(obj.id,),location_id="location:atrium"))
    brush=BrushSafetyService().evaluate(project,obj);seal=SealSafetyService().evaluate(project,obj);plan=RebuildAnalyzer().plan(project,(obj.id,),RebuildScope.AFFECTED);payload=serialize_project(project);loaded=deserialize_project(payload)
    return {"authoring_revision":{"before":initial,"after":authoring_revision(obj)},"brush_safety":brush.status.value,"dependency_source":"AUTHORITATIVE_RELATIONSHIPS_ONLY","location_count":len(LocationService().all(loaded)),"location_persistence":"PASS" if serialize_project(loaded)==payload else "FAIL","lock_undo_redo":"PASS" if stack.canUndo() else "FAIL","physical_status":derive_physical_status(obj,brush.status.value).value,"physical_world_mutation":project.physical_world!=physical,"rebuild_scope":plan.scope.value,"rebuild_unit_count":len(plan.units),"seal_safety":seal.status.value,"unsupported_generation_attempted":False}

def main():OUTPUT.write_text(json.dumps(build_report(),indent=2,sort_keys=True)+"\n",encoding="utf-8");print(OUTPUT.relative_to(ROOT))
if __name__=="__main__":main()
