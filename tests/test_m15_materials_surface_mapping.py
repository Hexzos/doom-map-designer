from dataclasses import replace
from pathlib import Path

import pytest

from dmd.core.geometry import SurfaceState,create_box_brush,create_convex_prism_brush
from dmd.exporters.doom3_map_exporter import Doom3MapExporter
from dmd.gui.commands.surface_commands import AssignMaterialCommand,AssignMaterialToBrushCommand,ResetSurfaceMappingCommand,SetSurfaceMappingCommand
from dmd.materials import MaterialRegistry,MaterialValidator,SurfaceMappingService
from dmd.persistence.dmd_v1 import deserialize_project,serialize_project
from dmd.project.model import DMDProject,PhysicalObject
from dmd.project.physical_authoring import PhysicalCSGService,VisportalValidator

def project_with_brush(brush=None):
    project=DMDProject.new("M15");brush=brush or create_box_brush(0,0,0,64,64,64)
    project.physical_world.objects.append(PhysicalObject("p","Brush","BRUSH_GROUP",(brush,),properties={"brush_ids":["b"]}))
    return project

def test_registry_discovery_precedence_cache_search_and_provenance(tmp_path):
    base=tmp_path/"base";mod=tmp_path/"mod";base.mkdir();mod.mkdir()
    (base/"base.mtr").write_text("textures/test/wall { diffusemap textures/a }\ntextures/base/only { }",encoding="utf-8")
    (mod/"override.mtr").write_text("// override\ntextures/test/wall\n{ map textures/b }",encoding="utf-8")
    registry=MaterialRegistry(({"path":str(base),"kind":"BASE","precedence":0},{"path":str(mod),"kind":"MOD","precedence":1}))
    first=registry.discover();second=registry.discover()
    assert first.materials_indexed==2 and first.duplicates_resolved==1 and second is first
    assert registry.resolve("textures/test/wall").source_kind=="MOD"
    assert [value.name for value in registry.search("ONLY")]==["textures/base/only"]

def test_face_brush_multi_assignment_undo_and_mapping_round_trip():
    project=project_with_brush();face=AssignMaterialCommand(project,(("b",2),),"textures/test/face");face.redo()
    assert project.physical_world.objects[0].brushes[0].surfaces[2].material=="textures/test/face"
    assert project.physical_world.objects[0].brushes[0].surfaces[3].material=="_emptyname"
    mapping=SetSurfaceMappingCommand(project,(("b",2),),shift_u=7,shift_v=-3,scale_u=.25,scale_v=-.5,rotation=45);mapping.redo()
    loaded=deserialize_project(serialize_project(project));surface=loaded.physical_world.objects[0].brushes[0].surfaces[2]
    assert (surface.material,surface.shift_u,surface.shift_v,surface.scale_u,surface.scale_v,surface.rotation)==("textures/test/face",7,-3,.25,-.5,45)
    mapping.undo();face.undo();assert all(value.material=="_emptyname" for value in project.physical_world.objects[0].brushes[0].surfaces)

def test_brush_assignment_is_one_transaction_and_reset_retains_material():
    project=project_with_brush();command=AssignMaterialToBrushCommand(project,("b",),"textures/test/all");command.redo()
    assert {value.material for value in project.physical_world.objects[0].brushes[0].surfaces}=={"textures/test/all"}
    changed=SetSurfaceMappingCommand(project,(("b",0),),shift_u=10,rotation=90);changed.redo();reset=ResetSurfaceMappingCommand(project,(("b",0),));reset.redo()
    assert project.physical_world.objects[0].brushes[0].surfaces[0]==SurfaceState(material="textures/test/all",provenance="RESET")

def test_fit_align_diagonal_and_export_brushdef3_are_finite():
    brush=create_convex_prism_brush([(0,0),(64,0),(96,32),(64,64),(0,64)],0,64,"textures/test/diag")
    original=list(brush.planes);brush.surfaces[2]=SurfaceMappingService.fit(brush.surfaces[2],64,64);brush.surfaces[3]=SurfaceMappingService.align(brush.surfaces[3],"CENTER",64,64)
    assert brush.planes==original and not MaterialValidator().validate_surface(brush.surfaces[2])
    text=Doom3MapExporter()._write_brush(brush,0);assert '"textures/test/diag"' in text and "nan" not in text.lower() and "inf" not in text.lower()

def test_invalid_mapping_rejected_and_unknown_material_preserved():
    with pytest.raises(ValueError,match="INVALID_SURFACE_SCALE"):SurfaceState(scale_u=0).validate()
    surface=SurfaceState(material="textures/custommod/missing");diagnostics=MaterialValidator().validate_surface(surface,MaterialRegistry())
    assert diagnostics[0]["code"]=="MATERIAL_NOT_FOUND" and surface.material=="textures/custommod/missing"

def test_csg_preserves_survivors_and_initializes_new_faces():
    target=create_box_brush(0,0,0,128,128,128,"textures/target");target.surfaces[4]=replace(target.surfaces[4],material="textures/left",shift_u=9)
    cutter=create_box_brush(32,32,32,96,96,160,"textures/cutter");result=PhysicalCSGService().subtract(target,cutter)
    assert result.can_commit and all(len(brush.surfaces)==len(brush.planes) for brush in result.brushes)
    assert any(surface.material=="textures/left" and surface.shift_u==9 for brush in result.brushes for surface in brush.surfaces)
    assert any(surface.material=="textures/cutter" for brush in result.brushes for surface in brush.surfaces)

def test_visportal_technical_material_all_faces():
    proposal=VisportalValidator().create((0,0,0,8,64,96),grid=8)
    assert proposal.can_commit and [value.material for value in proposal.brushes[0].surfaces].count(VisportalValidator.MATERIAL)==1
    assert {value.material for value in proposal.brushes[0].surfaces}=={VisportalValidator.MATERIAL,"textures/common/caulk"}
