from copy import deepcopy

from PySide6.QtWidgets import QApplication

from dmd.core.deck import Deck
from dmd.gui.main_window import MainWindow
from dmd.persistence.dmd_v1 import deserialize_project,serialize_project
from dmd.project import DeckAuthoringService,DeckLifecycle,assign_deck_command,create_deck_command,remove_from_deck_command,reorder_deck_command
from dmd.project.model import DMDProject,PhysicalObject,SemanticObject


def app(): return QApplication.instance() or QApplication([])


def object_(name="A",deck_id=None,kind="ROOM"):
    return SemanticObject(f"semantic:{name}",name,kind,deck_id,footprint=((0,0),(64,0),(64,64),(0,64)),properties={"geometry_closed":True,"deck_resolved":deck_id is not None})


def test_deck_membership_has_one_authority_and_commands_are_undoable():
    project=DMDProject.new("Decks");obj=object_();project.semantic_world.objects.append(obj)
    command=create_deck_command(project,(obj.id,));command.redo();current=project.semantic_world.get(obj.id);deck_id=current.deck_id
    assert deck_id and DeckAuthoringService().members(project,deck_id)==(current,)
    command.undo();assert project.decks==[] and project.semantic_world.get(obj.id).deck_id is None
    command.redo();remove=remove_from_deck_command(project,(obj.id,));remove.redo();assert project.semantic_world.get(obj.id).deck_id is None
    remove.undo();assert project.semantic_world.get(obj.id).deck_id==deck_id


def test_deck_order_is_independent_from_physical_z_and_persists():
    project=DMDProject.new("Order");project.decks=[Deck("a","A",1,900),Deck("b","B",2,-300)]
    command=reorder_deck_command(project,"b",-1);command.redo()
    assert [(deck.id,deck.index,deck.base_z) for deck in project.decks]==[("a",2,900),("b",1,-300)]
    restored=deserialize_project(serialize_project(project));assert sorted((deck.id,deck.index,deck.base_z) for deck in restored.decks)==[("a",2,900),("b",1,-300)]


def test_generated_authority_locks_deck_and_rejects_reassignment():
    project=DMDProject.new("Lock");project.decks=[Deck("a","A",1),Deck("b","B",2)];obj=object_(deck_id="a");obj.generated_object_ids=["physical:a"];obj.properties["authoring_locked"]=True;project.semantic_world.objects=[obj];project.physical_world.objects=[PhysicalObject("physical:a","A","BRUSH_GROUP",(),obj.id)]
    service=DeckAuthoringService();assert service.state(project,"a") is DeckLifecycle.LOCKED
    try:assign_deck_command(project,(obj.id,),"b")
    except ValueError as error:assert str(error)=="AUTHORING_LOCKED"
    else:raise AssertionError("locked generated authoring was reassigned")


def test_real_svg_deck_tab_auto_assignment_focus_and_vertical_connector(tmp_path):
    app();window=MainWindow();window.preferences.settings.setValue("workspace/root",str(tmp_path));window.document.new_project("M15.8.3")
    assert window.tools_panel.svg_tabs.count()==4 and window.tools_panel.svg_tabs.tabText(3)=="Deck"
    first=window.create_semantic_shape("REFERENCE");window.selection.select(first.id);window._run_deck_action("create");first=window.document.project.semantic_world.get(first.id);deck_id=first.deck_id;footprint=first.footprint
    second=window.create_semantic_shape("REFERENCE");assert deck_id and second.deck_id==deck_id
    window.selection.select(first.id);window.assign_semantic_to_selection("VERTICAL_CONNECTOR");assert first.kind=="VERTICAL_CONNECTOR" and first.footprint==footprint
    window._run_deck_action("focus");window.document.notify_content_changed();assert window.document.project.editor_state["svg_focus_deck_id"]==deck_id
    assert window.project_panel.item_for_id(deck_id) is not None


def test_locked_active_deck_rolls_new_authoring_into_next_editable_deck():
    project=DMDProject.new("Happy path");project.decks=[Deck("deck_1","Deck 1",1)];obj=object_(deck_id="deck_1");obj.properties["authoring_locked"]=True;project.semantic_world.objects=[obj];project.editor_state["active_deck_id"]="deck_1"
    assert DeckAuthoringService().ensure_active_editable(project)=="deck_2"
    assert project.decks[-1].base_z==0 and project.decks[-1].index==2
