import copy
import json
from pathlib import Path

import pytest

from dmd.core.deck import Deck
from dmd.core.deck_region import DeckRegion
from dmd.core.geometry import create_box_brush
from dmd.persistence import (
    DmdFormatError, DmdPersistenceError, DmdProjectStore,
    UnsupportedDmdVersion, deserialize_project, serialize_project,
)
from dmd.project import (
    DMDProject, ImportSession, ImportState, PhysicalObject, SemanticObject,
    SourceRecord, SourceType, Transform2D,
)


def populated_project():
    project=DMDProject.new("Reference",project_id="project:reference")
    project.add_deck(Deck("deck_1","Deck One",1,0))
    project.add_deck(DeckRegion("deck_2","Deck Two",256,2))
    source=SourceRecord("source:svg-a",SourceType.SVG,"../sources/plan a.svg","plan a.svg","sha256:a",{"role":"architecture"})
    project.add_source(source)
    semantic=SemanticObject("semantic:room-a","Room A","ROOM","deck_1",source.id,"svg-room-a",((0,0),(128,0),(128,128),(0,128)),0,160,16,"HOLLOW",properties={"override":"user"})
    project.semantic_world.objects.append(semantic)
    session=ImportSession("import:001",source.id,ImportState.COMMITTED,Transform2D(32,64,0,1,1),[semantic.id],["physical:room-a"],{"base_z":0,"deck_id":"deck_1"},{"source_identity":"a"})
    project.imports.append(session)
    brush=create_box_brush(0,0,-16,128,16,176,"textures/base_wall")
    physical=PhysicalObject("physical:room-a","Room A shell","BRUSH_GROUP",(brush,),semantic.id,session.id,{"mapping":{"matrix":[[.125,0,0],[0,.125,0]]}})
    project.physical_world.objects.append(physical)
    project.physical_world.openings.append({"id":"opening:1","source":"semantic:room-a","width":64})
    semantic.generated_object_ids.append(physical.id)
    project.extensions={"org.example.plugin":{"enabled":True,"nested":{"value":7}}}
    project.materials={"libraries":[{"id":"doom3-base"}],"references":{"wall":"textures/base_wall"}}
    project.editor_state={"active_deck":"deck_1"}
    return project


def test_empty_project_round_trip_and_deterministic_serialization():
    project=DMDProject.new("Empty",project_id="project:empty")
    first=serialize_project(project)
    loaded=deserialize_project(first)
    assert serialize_project(loaded)==first
    assert loaded.identity==project.identity


def test_populated_multi_round_trip_preserves_authoritative_state():
    original=populated_project();first=serialize_project(original)
    loaded=deserialize_project(first);second=serialize_project(loaded)
    reloaded=deserialize_project(second)
    assert first==second
    assert reloaded==original
    assert reloaded.physical_world.objects[0].brushes[0].material=="textures/base_wall"
    assert reloaded.physical_world.objects[0].properties["mapping"]["matrix"][0][0]==.125
    assert reloaded.extensions==original.extensions


def test_save_open_and_save_as_keep_project_and_object_ids(tmp_path):
    project=populated_project();store=DmdProjectStore()
    first=store.save(project,tmp_path/"project with spaces.dmd")
    opened=store.open(first);old_ids=(opened.identity.id,opened.semantic_world.objects[0].id)
    second=store.save_as(opened,tmp_path/"another folder"/"copy.dmd")
    copied=store.open(second)
    assert (copied.identity.id,copied.semantic_world.objects[0].id)==old_ids
    assert not (tmp_path/"project with spaces.map").exists()


def test_successful_save_atomically_replaces_destination(tmp_path):
    path=tmp_path/"replace.dmd";path.write_text("old",encoding="utf-8")
    DmdProjectStore().save(populated_project(),path)
    assert deserialize_project(path.read_text(encoding="utf-8")).identity.id=="project:reference"
    assert list(tmp_path.glob("*.tmp"))==[]


def test_failed_atomic_replace_preserves_existing_file_and_cleans_temp(tmp_path):
    path=tmp_path/"safe.dmd";path.write_text("previous-valid-content",encoding="utf-8")
    def fail(_source,_destination): raise OSError("intentional replace failure")
    with pytest.raises(DmdPersistenceError,match="SAVE_FAILED"):
        DmdProjectStore(replace=fail).save(populated_project(),path)
    assert path.read_text(encoding="utf-8")=="previous-valid-content"
    assert list(tmp_path.glob("*.tmp"))==[]


@pytest.mark.parametrize("text,pattern",[
    ("", "EMPTY_DMD_FILE"),
    ("{", "INVALID_JSON"),
    ("[]", "DMD_ROOT_MUST_BE_OBJECT"),
    ('{"x":1,"x":2}', "DUPLICATE_JSON_KEY"),
    ('{"format":{"format_version":NaN}}', "NON_FINITE_NUMBER"),
])
def test_invalid_json_forms_are_rejected(text,pattern):
    with pytest.raises(DmdFormatError,match=pattern): deserialize_project(text)


@pytest.mark.parametrize("version,error",[(2,UnsupportedDmdVersion),(0,UnsupportedDmdVersion),("1",DmdFormatError),(True,DmdFormatError)])
def test_unsupported_or_invalid_format_versions_are_rejected(version,error):
    data=json.loads(serialize_project(DMDProject.new("X",project_id="project:x")))
    data["format"]["format_version"]=version
    with pytest.raises(error): deserialize_project(json.dumps(data))


def test_missing_required_root_is_rejected_but_editor_state_is_optional():
    data=json.loads(serialize_project(populated_project()));del data["sources"]
    with pytest.raises(DmdFormatError,match="MISSING_REQUIRED_ROOT: sources"):
        deserialize_project(json.dumps(data))
    data=json.loads(serialize_project(populated_project()));del data["editor_state"]
    assert deserialize_project(json.dumps(data)).editor_state=={}


@pytest.mark.parametrize("mutation,pattern",[
    (lambda d:d["sources"].append(copy.deepcopy(d["sources"][0])),"DUPLICATE_ID"),
    (lambda d:d["imports"][0].update(source_id="source:missing"),"BROKEN_SOURCE_REFERENCE"),
    (lambda d:d["semantic_world"]["objects"][0].update(deck_id="deck:missing"),"BROKEN_DECK_REFERENCE"),
    (lambda d:d["imports"][0].update(state="BROKEN"),"INVALID_DMD_STRUCTURE"),
    (lambda d:d["imports"][0]["transform"].update(scale=[0,1]),"INVALID_TRANSFORM"),
])
def test_corrupt_relationships_ids_enums_and_transforms_are_rejected(mutation,pattern):
    data=json.loads(serialize_project(populated_project()));mutation(data)
    with pytest.raises((DmdFormatError,ValueError),match=pattern): deserialize_project(json.dumps(data))


def test_nonfinite_project_values_are_rejected_before_save():
    project=populated_project();project.semantic_world.objects[0].base_z=float("inf")
    with pytest.raises((DmdFormatError,ValueError),match="NON_FINITE"):
        serialize_project(project)


def test_native_open_and_save_reject_interchange_extensions(tmp_path):
    store=DmdProjectStore();map_path=tmp_path/"not-a-project.map";map_path.write_text("Version 2")
    with pytest.raises(DmdPersistenceError,match="OPEN_REQUIRES_DMD_FILE"): store.open(map_path)
    with pytest.raises(DmdPersistenceError,match="SAVE_REQUIRES_DMD_FILE"): store.save(populated_project(),map_path)


def test_absolute_relative_and_missing_source_paths_do_not_block_open(tmp_path):
    project=populated_project();project.sources.append(SourceRecord("source:absolute",SourceType.SVG,str(tmp_path/"missing external.svg")))
    path=DmdProjectStore().save(project,tmp_path/"portable.dmd")
    loaded=DmdProjectStore().open(path)
    assert set(loaded.source_diagnostics())=={"SOURCE_MISSING:source:absolute","SOURCE_MISSING:source:svg-a"}
    assert len(loaded.physical_world.objects)==1


def test_representative_multi_source_multi_deck_project_round_trip():
    project=populated_project()
    second=SourceRecord("source:svg-b",SourceType.SVG,"plans/b.svg","b.svg")
    project.sources.append(second)
    semantic=SemanticObject("semantic:solid-b","Support","STRUCTURAL_SOLID","deck_2",
                            second.id,"svg-solid-b",((256,0),(320,0),(320,64),(256,64)),256,64,0,"SOLID")
    project.semantic_world.objects.append(semantic)
    session=ImportSession("import:002",second.id,ImportState.COMMITTED,
                          semantic_object_ids=[semantic.id],generated_object_ids=["physical:solid-b"])
    project.imports.append(session)
    physical=PhysicalObject("physical:solid-b","Support","BRUSH_GROUP",
                            (create_box_brush(256,0,256,320,64,320),),semantic.id,session.id)
    project.physical_world.objects.append(physical);semantic.generated_object_ids.append(physical.id)
    loaded=deserialize_project(serialize_project(project))
    assert len(loaded.decks)==2 and len(loaded.sources)==2 and len(loaded.imports)==2
    assert len(loaded.semantic_world.objects)==2 and len(loaded.physical_world.objects)==2
    assert loaded.physical_world.openings[0]["id"]=="opening:1"
    assert loaded.extensions==project.extensions
