from pathlib import Path
import copy

import pytest
from PySide6.QtGui import QUndoStack

from dmd.gui.commands import GeneratePhysicalGeometryCommand, ResizeVectorObjectCommand, SetAuthoringLockCommand
from dmd.persistence import DmdProjectStore, deserialize_project, serialize_project
from dmd.project import (AssemblyPreviewService, BrushSafetyService, CommitScope, DMDProject,
    DependencyAnalyzer, PhysicalCommitService, PlaneSolidService, SafetyStatus, physical_fingerprint)
from dmd.project.svg_integration import SvgProjectImportService

ROOT=Path(__file__).resolve().parents[1];SVG=ROOT/"examples"/"svg"/"dmd_m14_5_hollow_validation.svg"

def imported():
    project=DMDProject.new("M14.5 Test");session=SvgProjectImportService().import_svg(project,SVG)
    return project,session,{obj.source_object_id:obj for obj in project.semantic_world.objects}

def test_generic_svg_production_import_preview_and_hollow_opening_commit():
    project,session,objects=imported();assert {k:v.kind for k,v in objects.items()}=={"connector":"CORRIDOR","room_a":"ROOM","room_b":"ROOM"}
    assert all(obj.deck_id==project.decks[0].id and obj.construction=="HOLLOW" for obj in objects.values())
    assert len(project.semantic_world.relationships)==2
    before=copy.deepcopy(project.physical_world);scene=AssemblyPreviewService().build(project);assert len(scene.volumes)==3 and project.physical_world==before
    proposal=PhysicalCommitService().propose(project,scope=CommitScope.ENTIRE_IMPORT,import_id=session.id)
    assert proposal.can_commit and proposal.proposed_brush_count==20 and len(proposal.opening_records)==2
    stack=QUndoStack();stack.push(GeneratePhysicalGeometryCommand(project,proposal));assert len(project.physical_world.objects)==3
    assert all(item.properties["provenance"]=="GENERATED_PHYSICAL" for item in project.physical_world.objects)
    assert all(PlaneSolidService().analyze(brush).status.value=="SAFE" for item in project.physical_world.objects for brush in item.brushes)
    # Mid-height room/corridor centres are empty: hollow shells are not solid blocks.
    for semantic in project.semantic_world.objects:
        xs=[p[0] for p in semantic.footprint];ys=[p[1] for p in semantic.footprint];point=((min(xs)+max(xs))/2,(min(ys)+max(ys))/2,64)
        physical=next(item for item in project.physical_world.objects if item.semantic_object_id==semantic.id)
        assert not any(all(a-1e-6<=v<=b+1e-6 for v,a,b in zip(point,PlaneSolidService().analyze(brush).metrics.bounds[:3],PlaneSolidService().analyze(brush).metrics.bounds[3:])) for brush in physical.brushes)
    stack.undo();assert not project.physical_world.objects;stack.redo();assert len(project.physical_world.openings)==2

def test_selective_room_b_edit_rebuilds_direct_corridor_and_preserves_room_a():
    project,session,objects=imported();service=PhysicalCommitService();service.commit(project,service.propose(project,scope=CommitScope.ENTIRE_IMPORT,import_id=session.id));before={o.semantic_object_id:physical_fingerprint(o) for o in project.physical_world.objects};room_b=objects["room_b"]
    stack=QUndoStack();stack.push(SetAuthoringLockCommand(project,(room_b.id,),False));xs=[p[0] for p in room_b.footprint];ys=[p[1] for p in room_b.footprint];stack.push(ResizeVectorObjectCommand(project,room_b.id,max(xs)-min(xs)+16,max(ys)-min(ys)))
    proposal=service.propose(project,(room_b.id,),CommitScope.AFFECTED);assert set(proposal.affected_ids)=={room_b.id,objects["connector"].id};stack.push(GeneratePhysicalGeometryCommand(project,proposal));after={o.semantic_object_id:physical_fingerprint(o) for o in project.physical_world.objects}
    assert before[objects["room_a"].id]==after[objects["room_a"].id] and before[room_b.id]!=after[room_b.id] and len(project.physical_world.openings)==2

def test_native_round_trip_is_source_independent(tmp_path):
    source=tmp_path/"source.svg";source.write_bytes(SVG.read_bytes());project=DMDProject.new("Source Independence");session=SvgProjectImportService().import_svg(project,source,source_reference="source.svg");service=PhysicalCommitService();service.commit(project,service.propose(project,scope=CommitScope.ENTIRE_IMPORT,import_id=session.id));target=tmp_path/"project.dmd";DmdProjectStore().save_as(project,target);source.unlink();loaded=DmdProjectStore().open(target);assert serialize_project(loaded)==serialize_project(project) and len(loaded.physical_world.objects)==3 and not loaded.sources[0].is_available(loaded.document_path)

def test_invalid_tiny_and_regression_shapes_do_not_mutate_physical_world():
    project,_,objects=imported();snapshot=copy.deepcopy(project.physical_world);tiny=objects["room_a"];tiny.footprint=((0,0),(24,0),(24,24),(0,24));assert BrushSafetyService().evaluate(project,tiny).status is SafetyStatus.BLOCKED
    proposal=PhysicalCommitService().propose(project,(tiny.id,),CommitScope.SELECTED);assert not proposal.can_commit and project.physical_world==snapshot
    tiny.height=0;assert not PhysicalCommitService().propose(project,(tiny.id,),CommitScope.SELECTED).can_commit and project.physical_world==snapshot

def test_dependency_expansion_is_direct_not_transitive():
    project,_,objects=imported();affected=set(DependencyAnalyzer().affected_ids(project,(objects["room_b"].id,)))
    assert affected=={objects["room_b"].id,objects["connector"].id} and objects["room_a"].id not in affected
