from pathlib import Path
import pytest

from dmd.gui.commands import AcceptObjImportCommand,SetImportedMeshTransformCommand,TransformImportedMeshesCommand
from dmd.persistence import DmdProjectStore,deserialize_project,serialize_project
from dmd.project import DMDProject,ObjImportService

OBJ="""# DMD synthetic fixture
mtllib fixture.mtl
o Reactor
g Shell
v 0 0 0
v 16 0 0
v 16 8 0
v 0 8 0
vt 0 0
vt 1 0
vt 1 1
vt 0 1
vn 0 0 1
usemtl textures/dmd/test
f 1/1/1 2/2/1 3/3/1 4/4/1
"""

def fixture(tmp_path):path=tmp_path/"reactor.obj";path.write_text(OBJ,encoding="utf-8");return path

def test_obj_v1_parses_geometry_hierarchy_uv_normals_and_material(tmp_path):
    preview=ObjImportService().parse(fixture(tmp_path))
    assert preview.vertex_count==4 and preview.face_count==1
    assert preview.objects==("Reactor",) and preview.groups==("Shell",)
    assert preview.materials==("textures/dmd/test",)
    assert preview.mesh.faces[0].corners[2]==(2,2,0)

def test_obj_negative_indices_and_y_up_conversion(tmp_path):
    path=tmp_path/"negative.obj";path.write_text("v 2 3 4\nv 4 3 4\nv 2 5 4\nf -3 -2 -1\n",encoding="utf-8")
    preview=ObjImportService().parse(path,"Y_UP_TO_Z_UP",2)
    assert preview.mesh.vertices[0]==(4,-8,6) and preview.mesh.faces[0].corners[0][0]==0

@pytest.mark.parametrize("text,code",[("v 0 0 0\n","OBJ_HAS_NO_FACES"),("v 0 0 0\nv 1 0 0\nv 0 1 0\nf 1 2 9\n","OBJ_VERTEX_INDEX_OUT_OF_RANGE")])
def test_malformed_obj_is_explicit(tmp_path,text,code):
    path=tmp_path/"bad.obj";path.write_text(text,encoding="utf-8")
    with pytest.raises(ValueError,match=code):ObjImportService().parse(path)

def test_accept_is_one_reversible_mutation_and_mesh_transform_round_trips(tmp_path):
    project=DMDProject.new("M16");service=ObjImportService();source,session,mesh=service.candidate(service.parse(fixture(tmp_path)))
    command=AcceptObjImportCommand(project,source,session,mesh);command.redo();assert len(project.imported_meshes)==1 and len(project.sources)==1
    move=TransformImportedMeshesCommand(project,(mesh.id,),"MOVE",(16,32,48),gesture_id="gesture:a");move.redo();assert project.imported_meshes[0].transform.position==(16,32,48)
    restored=deserialize_project(serialize_project(project));assert restored.imported_meshes==project.imported_meshes
    move.undo();assert project.imported_meshes[0].transform.position==(0,0,0)
    command.undo();assert not project.imported_meshes and not project.sources and not project.imports

def test_missing_external_obj_is_diagnostic_but_embedded_mesh_survives_reload(tmp_path):
    project=DMDProject.new("M16");service=ObjImportService();path=fixture(tmp_path);source,session,mesh=service.candidate(service.parse(path));AcceptObjImportCommand(project,source,session,mesh).redo();payload=serialize_project(project);path.unlink();restored=deserialize_project(payload)
    assert restored.source_diagnostics()==(f"SOURCE_MISSING:{source.id}",) and restored.imported_meshes[0].mesh.vertices

def test_imported_mesh_is_source_only_and_map_view_excludes_it(tmp_path):
    project=DMDProject.new("M16");service=ObjImportService();source,session,mesh=service.candidate(service.parse(fixture(tmp_path)));AcceptObjImportCommand(project,source,session,mesh).redo()
    assert project.as_map_project().generate_brushes()==[] and mesh.metadata["map_export"]=="OMITTED_UNSUPPORTED"

def test_local_transform_uses_mesh_orientation(tmp_path):
    project=DMDProject.new("M16");service=ObjImportService();source,session,mesh=service.candidate(service.parse(fixture(tmp_path)));AcceptObjImportCommand(project,source,session,mesh).redo();current=project.imported_meshes[0];current.transform=type(current.transform)(rotation=(0,0,90))
    TransformImportedMeshesCommand(project,(current.id,),"MOVE",(16,0,0),orientation="LOCAL").redo();assert current.transform.position[0]==pytest.approx(0,abs=1e-8) and current.transform.position[1]==pytest.approx(16)

def test_save_prefers_relative_obj_path_when_asset_is_beside_project(tmp_path):
    assets=tmp_path/"assets";assets.mkdir();path=assets/"reactor.obj";path.write_text(OBJ,encoding="utf-8");project=DMDProject.new("M16");service=ObjImportService();source,session,mesh=service.candidate(service.parse(path));AcceptObjImportCommand(project,source,session,mesh).redo();saved=DmdProjectStore().save_as(project,tmp_path/"map.dmd");restored=DmdProjectStore().open(saved)
    assert restored.sources[0].path=="assets/reactor.obj" and restored.sources[0].is_available(saved)

def test_absolute_mesh_transform_rejects_zero_scale_and_resets_only_placement(tmp_path):
    from dmd.project import Transform3D
    project=DMDProject.new("M16");service=ObjImportService();source,session,mesh=service.candidate(service.parse(fixture(tmp_path)));AcceptObjImportCommand(project,source,session,mesh).redo();current=project.imported_meshes[0];original_axis,original_factor=current.axis_conversion,current.scale_factor
    with pytest.raises(ValueError,match="MESH_SCALE_MUST_BE_POSITIVE"):SetImportedMeshTransformCommand(project,current.id,Transform3D(scale=(1,0,1)))
    command=SetImportedMeshTransformCommand(project,current.id,Transform3D((4,5,6),(10,20,30),(2,2,2)));command.redo();assert current.transform.position==(4,5,6);command.undo();assert current.transform==Transform3D();assert (current.axis_conversion,current.scale_factor)==(original_axis,original_factor)

def test_mesh_visibility_and_transform_survive_save_reload(tmp_path):
    from dmd.project import Transform3D
    project=DMDProject.new("M16");service=ObjImportService();source,session,mesh=service.candidate(service.parse(fixture(tmp_path)));AcceptObjImportCommand(project,source,session,mesh).redo();current=project.imported_meshes[0];current.visible=False;current.transform=Transform3D((8,16,32),(0,90,0),(2,2,2));restored=deserialize_project(serialize_project(project)).imported_meshes[0]
    assert restored.id==current.id and restored.source_id==current.source_id and restored.visible is False and restored.transform==current.transform
