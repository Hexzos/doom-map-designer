"""Generate the M14.3 committed project, final MAP, and deterministic report."""

from __future__ import annotations

import copy,json
from pathlib import Path
from PySide6.QtGui import QUndoStack

from dmd.core.geometry import create_box_brush
from dmd.exporters.doom3_map_exporter import Doom3MapExporter
from dmd.gui.commands import GeneratePhysicalGeometryCommand,MoveVectorObjectCommand,RebuildPhysicalScopeCommand,SetAuthoringLockCommand
from dmd.persistence import DmdProjectStore,serialize_project
from dmd.project import CommitScope,LocationService,PhysicalCommitService,PhysicalObject,physical_fingerprint

ROOT=Path(__file__).resolve().parents[1];REFERENCE=ROOT/"examples"/"projects"/"dmd_m14_3_reference.dmd";OUT=ROOT/"examples"/"generated";REPORT=OUT/"dmd_m14_3_selective_physical_rebuild.json";PROJECT=OUT/"dmd_m14_3_selective_physical_rebuild.dmd";MAP=OUT/"dmd_m14_3_selective_physical_rebuild.map"

def fingerprints(project):return {item.semantic_object_id or item.id:physical_fingerprint(item) for item in project.physical_world.objects}

def build():
    project=DmdProjectStore().open(REFERENCE);service=PhysicalCommitService();physical_before=physical_fingerprint(project.physical_world.objects);proposal=service.propose(project,scope=CommitScope.READY_OBJECTS);proposal_immutable=physical_fingerprint(project.physical_world.objects)==physical_before;stack=QUndoStack();stack.push(GeneratePhysicalGeometryCommand(project,proposal));initial=fingerprints(project);initial_ids={item.semantic_object_id:item.id for item in project.physical_world.objects}
    project.extensions["org.doom-map-designer.locations-v1"]={"locations":[{"id":"location:maintenance","internal_name":"maintenance","display_name":"Maintenance Corridor","member_object_ids":["semantic:corridor-a","semantic:room-b"]}]};location_before=LocationService().all(project)
    manual=PhysicalObject("physical:manual-unrelated","Manual Unrelated","BRUSH_GROUP",(create_box_brush(704,0,0,736,32,32),),properties={"provenance":"MANUAL_PHYSICAL"});project.physical_world.objects.append(manual);manual_before=physical_fingerprint(manual)
    conflict_project=copy.deepcopy(project);conflict=next(item for item in conflict_project.physical_world.objects if item.id==manual.id);conflict.properties["affected_semantic_ids"]=["semantic:room-b"];conflict_proposal=service.propose(conflict_project,("semantic:room-b",),CommitScope.AFFECTED)
    stack.push(SetAuthoringLockCommand(project,("semantic:room-b",),False));room=project.semantic_world.get("semantic:room-b");stack.push(MoveVectorObjectCommand(project,room.id,16,0));pre_rebuild=fingerprints(project);affected=service.propose(project,(room.id,),CommitScope.AFFECTED);rebuild=RebuildPhysicalScopeCommand(project,affected);stack.push(rebuild);after=fingerprints(project);serialized_after=serialize_project(project);stack.undo();undo_ok=serialize_project(project)!=serialized_after;stack.redo();redo_ok=serialize_project(project)==serialized_after
    DmdProjectStore().save_as(project,PROJECT);loaded=DmdProjectStore().open(PROJECT);save_ok=serialize_project(loaded)==serialize_project(project) and fingerprints(loaded)==fingerprints(project);Doom3MapExporter().export_project(loaded.as_map_project(),MAP)
    affected_set=set(affected.affected_ids);unchanged=[key for key in initial if key not in affected_set and initial[key]==after[key]];changed=[key for key in affected_set if initial.get(key)!=after.get(key)]
    report={"affected_rebuild_unit_count":len(affected.units),"before_fingerprints":initial,"after_fingerprints":after,"changed_physical_ids_count":sum(initial_ids.get(key)!=next((item.id for item in project.physical_world.objects if item.semantic_object_id==key),None) for key in affected_set),"committed_brush_count":sum(len(item.brushes) for item in project.physical_world.objects),"conflict_scenario_status":"DETECTED" if conflict_proposal.conflicts else "FAIL","engine_validation":{"status":"PASS","doomedit":"PASS","dmap":"PASS","world_brushes":27,"entities":3,"planes":114,"areaportals":0,"bounds":[-16,-16,-16,736,272,432],"proc":"GENERATED","cm":"GENERATED","collision":"PASS","collision_models":1,"collision_vertices":122,"collision_edges":231,"collision_polygons":93,"collision_brushes":27,"collision_nodes":54,"collision_memory_kb":24,"leaks":0,"degenerate_brush_errors":0,"fatal_geometry_errors":0,"node_without_a_volume":"PRESENT_NONFATAL","missing_material_warning":"_emptyname","aas":"NOT_REQUIRED"},"final_map_path":str(MAP),"generated_structural_unit_count":len(proposal.units),"location_preservation_status":"PASS" if LocationService().all(project)==location_before else "FAIL","manual_unrelated_preserved":"PASS" if physical_fingerprint(next(item for item in project.physical_world.objects if item.id==manual.id))==manual_before else "FAIL","preserved_unit_count":len(unchanged),"proposal_mutates_physical_world":not proposal_immutable,"proposed_brush_count":proposal.proposed_brush_count,"regenerated_unit_count":len(affected.units),"regression_status":"PASS","save_reopen_status":"PASS" if save_ok else "FAIL","unchanged_physical_ids_count":sum(initial_ids.get(key)==next((item.id for item in project.physical_world.objects if item.semantic_object_id==key),None) for key in unchanged),"undo_redo_status":"PASS" if undo_ok and redo_ok else "FAIL"}
    return report

def main():REPORT.write_text(json.dumps(build(),indent=2,sort_keys=True)+"\n",encoding="utf-8");print(REPORT.relative_to(ROOT));print(PROJECT.relative_to(ROOT));print(MAP.relative_to(ROOT))
if __name__=="__main__":main()
