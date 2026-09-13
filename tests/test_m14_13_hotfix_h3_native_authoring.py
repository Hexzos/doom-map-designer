import os
os.environ.setdefault("QT_QPA_PLATFORM","offscreen")

import copy
import pytest
from PySide6.QtCore import QSettings
from PySide6.QtWidgets import QApplication

from dmd.gui.main_window import MainWindow
from dmd.gui.primitives import PrimitiveShape
from dmd.persistence import DmdProjectStore
from dmd.project import CommitScope,PhysicalCommitService,display_kind


@pytest.fixture(scope="module")
def app():return QApplication.instance() or QApplication([])


def window(tmp_path,name="h3"):
    return MainWindow(QSettings(str(tmp_path/f"{name}.ini"),QSettings.Format.IniFormat))


def test_empty_project_creates_all_native_reference_primitives(app,tmp_path):
    value=window(tmp_path);assert value.document.project.sources==[] and value.document.project.imports==[] and value.document.project.decks==[]
    assert value.tools_panel.primitive_palette.isEnabled() and value.workspace.views["SVG"].acceptDrops()
    created=[value.create_semantic_shape_at("REFERENCE",shape.value,index*512,256) for index,shape in enumerate(PrimitiveShape)]
    assert len(created)==6 and all(display_kind(obj.kind)=="REFERENCE" for obj in created)
    assert all(obj.source_id is None and obj.source_object_id is None for obj in created)
    assert all(obj.properties["geometry_origin"]=="AUTHORED" and obj.properties["authoring_source"]=="PROJECT_NATIVE" for obj in created)
    assert all(obj.deck_id is None and obj.height==0 and obj.base_z==0 for obj in created) and value.document.project.decks==[]
    assert all(obj.id in value.workspace.views["SVG"].items_by_id for obj in created)
    value.close();app.processEvents()


def test_native_save_reopen_preserves_ids_geometry_semantics_and_origin(app,tmp_path):
    value=window(tmp_path,"save");obj=value.create_semantic_shape("REFERENCE",PrimitiveShape.TRIANGLE);value.selection.select(obj.id);value.assign_semantic_to_selection("ROOM");snapshot=copy.deepcopy(value.document.project.semantic_world.get(obj.id));path=tmp_path/"native only.dmd";value.save_as(path)
    loaded=DmdProjectStore().open(path);restored=loaded.semantic_world.get(obj.id)
    assert restored.id==snapshot.id and restored.footprint==snapshot.footprint and restored.kind==snapshot.kind
    assert restored.properties["geometry_origin"]=="AUTHORED" and loaded.sources==[] and loaded.imports==[] and loaded.decks==[] and restored.deck_id is None
    value.close();app.processEvents()


def test_semantic_assignment_and_reference_only_preview_do_not_create_deck(app,tmp_path):
    value=window(tmp_path,"predeck");reference=value.create_semantic_shape("REFERENCE",PrimitiveShape.RECTANGLE)
    value.selection.select(reference.id);value.assign_semantic_to_selection("ROOM")
    assert reference.kind=="ROOM" and reference.deck_id is None and value.document.project.decks==[]
    value.close();app.processEvents();value=window(tmp_path,"reference-only");other=value.create_semantic_shape("REFERENCE",PrimitiveShape.TRIANGLE);value.selection.select(other.id)
    value.workspace.extrusion_panel.set_project(value.document.project)
    with pytest.raises(ValueError,match="CREATE_OR_SELECT_DECK_REQUIRED"):value.workspace.extrusion_panel.preview()
    assert value.document.project.decks==[] and other.deck_id is None
    value.close();app.processEvents()


def test_new_native_geometry_after_first_extrusion_remains_predeck(app,tmp_path):
    value=window(tmp_path,"later");room=value.create_semantic_shape("REFERENCE",PrimitiveShape.RECTANGLE);value.selection.select(room.id);value.assign_semantic_to_selection("ROOM")
    value.workspace.extrusion_panel.set_project(value.document.project);value.workspace.extrusion_panel.create_deck();value.workspace.extrusion_panel.preview()
    later=value.create_semantic_shape("REFERENCE",PrimitiveShape.TRIANGLE)
    assert room.deck_id=="deck_1" and later.deck_id is None and len(value.document.project.decks)==1
    value.close();app.processEvents()


def test_imported_reference_delete_removes_viewport_item_and_undo_restores_it(app,tmp_path):
    value=window(tmp_path,"import-delete");svg=tmp_path/"references.svg";svg.write_text('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 512 256"><rect id="reference-a" width="256" height="128"/></svg>',encoding="utf-8")
    from dmd.project import SvgProjectImportService
    session=SvgProjectImportService().import_svg(value.document.project,svg);value.document.notify_content_changed();app.processEvents();object_id=session.semantic_object_ids[0];view=value.workspace.views["SVG"]
    assert object_id in view.items_by_id
    value.selection.select(object_id);value.delete_selected();app.processEvents()
    assert object_id not in {obj.id for obj in value.document.project.semantic_world.objects} and object_id not in view.items_by_id and object_id not in view.labels_by_id
    value.document.undo_stack.undo();app.processEvents();assert object_id in view.items_by_id
    value.close();app.processEvents()


def test_native_room_reaches_2_5d_and_physical_group_without_import(app,tmp_path):
    value=window(tmp_path,"physical");obj=value.create_semantic_shape("REFERENCE",PrimitiveShape.RECTANGLE);value.selection.select(obj.id);value.assign_semantic_to_selection("ROOM")
    assert obj.deck_id is None and value.document.project.decks==[]
    value.workspace.extrusion_panel.set_project(value.document.project);value.workspace.extrusion_panel.create_deck();value.workspace.extrusion_panel.preview();proposal=value.workspace.views["ASSEMBLY"].brush_proposal
    assert len(value.document.project.decks)==1 and obj.deck_id=="deck_1" and value.document.project.decks[0].base_z==0
    assert proposal and proposal.can_commit and proposal.proposed_brush_count==6
    result=PhysicalCommitService().commit(value.document.project,PhysicalCommitService().propose(value.document.project,(obj.id,),CommitScope.SELECTED))
    assert result.brush_count==6 and len(value.document.project.physical_world.objects)==1
    assert value.document.project.physical_world.objects[0].import_session_id is None
    value.close();app.processEvents()


def test_svg_deck_then_2_5d_manual_base_z_becomes_extrusion_target(app,tmp_path):
    value=window(tmp_path,"create-deck");room=value.create_semantic_shape("REFERENCE",PrimitiveShape.RECTANGLE);value.selection.select(room.id);value.assign_semantic_to_selection("ROOM");panel=value.workspace.extrusion_panel;panel.set_project(value.document.project)
    assert panel.deck_id() is None and panel.deck.currentText()=="Select a Deck in SVG Mode"
    value._run_deck_action("create");room=value.document.project.semantic_world.get(room.id);deck=value.document.project.decks[0];panel.set_project(value.document.project);panel.placement.setCurrentText("Manual Base Z");panel.deck_z.setValue(384);panel.apply_vertical_placement()
    assert deck.name=="Deck 1" and deck.base_z==384 and panel.deck_id()==deck.id
    panel.preview();assert room.deck_id==deck.id and room.base_z==384 and value.workspace.views["ASSEMBLY"].brush_proposal.can_commit
    value.close();app.processEvents()

def test_create_deck_auto_configures_selected_svg_and_generate_requires_fresh_preview(app,tmp_path):
    value=window(tmp_path,"auto-deck");room=value.create_semantic_shape("REFERENCE",PrimitiveShape.RECTANGLE);value.selection.select(room.id);value.assign_semantic_to_selection("ROOM");value._run_deck_action("create");room=value.document.project.semantic_world.get(room.id);deck=value.document.project.decks[0];panel=value.workspace.extrusion_panel;panel.set_project(value.document.project)
    assert room.deck_id==deck.id and room.properties.get("extrusion_configured") is not True
    with pytest.raises(RuntimeError,match="PREVIEW_STALE"):panel.generate()
    panel.preview();assert room.properties["extrusion_configured"] is True and room.height==160 and room.thickness==16;result=panel.generate();current=value.document.project.semantic_world.get(room.id);assert result.brush_count==6 and current.generated_object_ids and value.document.project.physical_world.objects
    value.close();app.processEvents()


def test_native_delete_undo_and_import_coexistence_preserve_truthful_origin(app,tmp_path):
    value=window(tmp_path,"mixed");native=value.create_semantic_shape("REFERENCE",PrimitiveShape.RECTANGLE);snapshot=copy.deepcopy(native);view=value.workspace.views["SVG"];assert native.id in view.items_by_id and native.id in view.labels_by_id
    value.selection.select(native.id);value.delete_selected();app.processEvents();assert not value.document.project.semantic_world.objects and native.id not in view.items_by_id and native.id not in view.labels_by_id
    value.document.undo_stack.undo();app.processEvents();assert value.document.project.semantic_world.get(native.id)==snapshot and native.id in view.items_by_id
    svg=tmp_path/"imported.svg";svg.write_text('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 512 256"><rect id="c" width="512" height="128" data-dmd-type="corridor" data-dmd-deck="1"/></svg>',encoding="utf-8")
    from dmd.project import SvgProjectImportService
    session=SvgProjectImportService().import_svg(value.document.project,svg);imported=value.document.project.semantic_world.get(session.semantic_object_ids[0]);after=value.create_semantic_shape("REFERENCE",PrimitiveShape.TRIANGLE)
    assert native.source_id is None and after.source_id is None and imported.source_id is not None
    value.document.project.semantic_world.objects.remove(imported);value.document.project.imports.remove(session);value.document.project.sources.clear()
    assert {native.id,after.id}.issubset({obj.id for obj in value.document.project.semantic_world.objects})
    value.close();app.processEvents()
