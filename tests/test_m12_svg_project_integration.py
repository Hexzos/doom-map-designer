from pathlib import Path

import pytest

from dmd.persistence import DmdProjectStore
from dmd.project import DMDProject, ImportState, SvgProjectImportService, validate_project
from dmd.exporters.doom3_map_exporter import Doom3MapExporter


def write_svg(path: Path, objects: str):
    path.write_text(f'''<svg xmlns="http://www.w3.org/2000/svg" width="1024" height="1024" viewBox="0 0 1024 1024">
      {objects}
    </svg>''',encoding="utf-8")
    return path


def room(object_id="room-a",x=0,y=0,deck="1",base_z=None):
    z="" if base_z is None else f' data-dmd-base-z="{base_z}"'
    return f'<rect id="{object_id}" x="{x}" y="{y}" width="192" height="160" data-dmd-type="room" data-dmd-deck="{deck}" data-dmd-height="160" data-dmd-thickness="16"{z}/>'


def test_empty_project_svg_resolves_deck_preview_and_commits(tmp_path):
    source=write_svg(tmp_path/"first.svg",room())
    project=DMDProject.new("Import",project_id="project:import")
    service=SvgProjectImportService();session=service.import_svg(project,source)
    assert session.state is ImportState.RESOLVED
    assert [deck.id for deck in project.decks]==["deck_1"]
    before=list(project.physical_world.objects)
    preview=service.preview(project,session.id)
    assert preview.object_count==1 and preview.brush_count==6
    assert project.physical_world.objects==before
    generated=service.commit(project,session.id)
    assert len(generated)==1 and len(generated[0].brushes)==6
    assert project.get_import(session.id).frozen
    assert project.semantic_world.objects[0].generated_object_ids==[generated[0].id]
    validate_project(project)


def test_one_svg_can_contribute_to_multiple_decks_and_custom_z_persists(tmp_path):
    source=write_svg(tmp_path/"multi.svg",room("lower",0,0,"1",32)+room("upper",256,0,"2",512))
    project=DMDProject.new("Multi",project_id="project:multi")
    session=SvgProjectImportService().import_svg(project,source)
    assert {item.deck_id for item in project.semantic_world.objects}=={"deck_1","deck_2"}
    assert {item.base_z for item in project.semantic_world.objects}=={32,512}
    path=DmdProjectStore().save(project,tmp_path/"multi deck.dmd")
    loaded=DmdProjectStore().open(path)
    assert {item.base_z for item in loaded.semantic_world.objects}=={32,512}
    assert loaded.get_import(session.id).state is ImportState.RESOLVED


def test_multiple_svg_sources_can_contribute_to_same_deck(tmp_path):
    first=write_svg(tmp_path/"a.svg",room("a",0,0,"1"))
    second=write_svg(tmp_path/"b.svg",room("b",320,0,"1"))
    project=DMDProject.new("Shared Deck",project_id="project:shared")
    service=SvgProjectImportService();a=service.import_svg(project,first)
    service.preview(project,a.id);service.commit(project,a.id)
    b=service.import_svg(project,second)
    assert len(project.decks)==1
    assert all(item.deck_id=="deck_1" for item in project.semantic_world.objects)
    assert b.state is ImportState.RESOLVED
    assert len(project.physical_world.objects)==1


def test_committed_source_missing_still_opens_with_physical_geometry(tmp_path):
    source=write_svg(tmp_path/"temporary.svg",room())
    project=DMDProject.new("Missing Source",project_id="project:missing")
    service=SvgProjectImportService();session=service.import_svg(project,source)
    service.preview(project,session.id);service.commit(project,session.id)
    path=DmdProjectStore().save(project,tmp_path/"committed.dmd")
    source.unlink();loaded=DmdProjectStore().open(path)
    assert len(loaded.physical_world.objects)==1
    assert loaded.get_import(session.id).frozen
    assert loaded.source_diagnostics()==(f"SOURCE_MISSING:{loaded.sources[0].id}",)


def test_new_svg_is_editable_after_committed_world_exists(tmp_path):
    first=write_svg(tmp_path/"a.svg",room("a",0,0))
    second=write_svg(tmp_path/"b.svg",room("b",320,0))
    project=DMDProject.new("Incremental",project_id="project:incremental")
    service=SvgProjectImportService();a=service.import_svg(project,first)
    service.preview(project,a.id);service.commit(project,a.id)
    physical_before=list(project.physical_world.objects)
    b=service.import_svg(project,second)
    b.set_decision("name","Editable B")
    assert project.get_import(a.id).frozen and b.state is ImportState.RESOLVED
    assert project.physical_world.objects==physical_before


def test_accidental_duplicate_session_is_blocked_but_explicit_instance_is_allowed(tmp_path):
    source=write_svg(tmp_path/"repeat.svg",room())
    project=DMDProject.new("Duplicates",project_id="project:duplicates")
    service=SvgProjectImportService();first=service.import_svg(project,source)
    service.preview(project,first.id);service.commit(project,first.id)
    with pytest.raises(ValueError,match="SVG_DUPLICATE_IMPORT_SESSION"):
        service.import_svg(project,source)
    second=service.import_svg(project,source,explicit_instance=True)
    assert second.explicit_instance and second.id!=first.id


def test_preview_authoring_decisions_survive_but_preview_geometry_is_not_serialized(tmp_path):
    source=write_svg(tmp_path/"preview.svg",room(base_z=96))
    project=DMDProject.new("Preview",project_id="project:preview")
    service=SvgProjectImportService();session=service.import_svg(project,source)
    service.preview(project,session.id)
    path=DmdProjectStore().save(project,tmp_path/"preview.dmd")
    loaded=DmdProjectStore().open(path);restored=loaded.get_import(session.id)
    assert restored.state is ImportState.PREVIEW
    assert restored.decisions["objects"][0]["base_z"]==96
    assert loaded.physical_world.objects==[]
    regenerated=SvgProjectImportService().preview(loaded,session.id)
    assert regenerated.brush_count==6
    assert loaded.physical_world.objects==[]


def test_commit_failure_has_no_partial_physical_or_lifecycle_mutation(tmp_path,monkeypatch):
    source=write_svg(tmp_path/"fail.svg",room())
    project=DMDProject.new("Failure",project_id="project:failure")
    service=SvgProjectImportService();session=service.import_svg(project,source)
    service.preview(project,session.id)
    monkeypatch.setattr(service.pipeline,"commit",lambda *_args,**_kwargs: (_ for _ in ()).throw(RuntimeError("generation failed")))
    with pytest.raises(RuntimeError,match="generation failed"): service.commit(project,session.id)
    assert project.physical_world.objects==[]
    assert project.get_import(session.id).state is ImportState.PREVIEW


def test_physical_brush_material_and_geometry_survive_round_trip(tmp_path):
    source=write_svg(tmp_path/"material.svg",room())
    project=DMDProject.new("Material",project_id="project:material")
    service=SvgProjectImportService();session=service.import_svg(project,source)
    service.preview(project,session.id);service.commit(project,session.id)
    original=project.physical_world.brushes()
    loaded=DmdProjectStore().open(DmdProjectStore().save(project,tmp_path/"material.dmd"))
    restored=loaded.physical_world.brushes()
    assert restored==original
    assert restored[0].material==original[0].material


def test_loaded_native_project_exports_through_unchanged_map_backend(tmp_path):
    source=write_svg(tmp_path/"export.svg",room())
    project=DMDProject.new("Export",project_id="project:export")
    service=SvgProjectImportService();session=service.import_svg(project,source)
    service.preview(project,session.id);service.commit(project,session.id)
    loaded=DmdProjectStore().open(DmdProjectStore().save(project,tmp_path/"export.dmd"))
    first=tmp_path/"first.map";second=tmp_path/"second.map"
    exporter=Doom3MapExporter();exporter.export_project(project.as_map_project(),first)
    exporter.export_project(loaded.as_map_project(),second)
    assert first.read_bytes()==second.read_bytes()
    assert first.read_text(encoding="utf-8").count("brushDef3")==6
