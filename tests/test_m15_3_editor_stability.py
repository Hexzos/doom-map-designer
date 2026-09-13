import os
os.environ.setdefault("QT_QPA_PLATFORM","offscreen")
from PySide6.QtCore import QSettings
from PySide6.QtGui import QUndoStack
from PySide6.QtWidgets import QApplication
import pytest

from dmd.core.deck import Deck
from dmd.gui.commands import DeleteDeckCommand,DeleteTechnicalEntitiesCommand,RenameDeckCommand
from dmd.gui.main_window import MainWindow
from dmd.gui.viewports.first_person_noclip import FreeCameraState,project_point
from dmd.project import AutoLightBlocked,AutoLightSetService,DMDProject,SemanticObject,TechnicalEntityService

def inside(point,polygon):
    x,y=point;result=False
    for a,b in zip(polygon,polygon[1:]+polygon[:1]):
        if (a[1]>y)!=(b[1]>y) and x<(b[0]-a[0])*(y-a[1])/(b[1]-a[1])+a[0]:result=not result
    return result

@pytest.fixture(scope="module")
def app():return QApplication.instance() or QApplication([])

def test_new_replaces_project_state_ten_times_and_undo_cannot_resurrect(app,tmp_path):
    window=MainWindow(QSettings(str(tmp_path/"lifecycle.ini"),QSettings.Format.IniFormat));old=[]
    for index in range(10):
        window.document.project.add_deck(Deck(f"old:{index}",f"Old {index}",index,index*128));old.append(window.document.project);window.new_project();assert window.document.project is not old[-1] and window.document.project.decks==[] and window.document.undo_stack.count()==0
    window.document.undo_stack.undo();assert window.document.project is not old[-1] and window.document.project.decks==[];window.close()

def test_deck_rename_delete_contents_and_undo_restore_coherent_ownership():
    value=DMDProject.new("Deck lifecycle");value.add_deck(Deck("deck","Ground",1,0));obj=SemanticObject("room","Room","ROOM","deck",footprint=((0,0),(64,0),(64,64),(0,64)));value.semantic_world.objects.append(obj);light=TechnicalEntityService().point_light(value,(32,32,32));light.update({"deck_id":"deck","region_id":"room"});value.physical_world.extensions.setdefault("org.doom-map-designer.technical-entities-v1",[]).append(light);stack=QUndoStack();stack.push(RenameDeckCommand(value,"deck","Main"));assert value.decks[0].name=="Main";stack.undo();assert value.decks[0].name=="Ground";stack.redo()
    with pytest.raises(ValueError,match="DECK_CONTAINS_CONTENTS"):DeleteDeckCommand(value,"deck")
    stack.push(DeleteDeckCommand(value,"deck",True));assert not value.decks and not value.semantic_world.objects and not value.physical_world.extensions["org.doom-map-designer.technical-entities-v1"]
    stack.undo();assert value.decks[0].id=="deck" and value.semantic_world.get("room").deck_id=="deck" and value.physical_world.extensions["org.doom-map-designer.technical-entities-v1"][0]["region_id"]=="room";stack.redo();assert not value.decks

def test_free_view_camera_basis_preserves_positive_z_up():
    camera=FreeCameraState(position=(0,-10,0),yaw=0,pitch=0);low=project_point((0,10,0),camera,800,600);high=project_point((0,10,10),camera,800,600)
    assert high[1]<low[1] and camera.world_up==(0,0,1)

def test_auto_light_rejects_null_owner_and_places_concave_room_candidates_inside():
    with pytest.raises(AutoLightBlocked,match="AUTO_LIGHT_NO_VALID_REGION"):AutoLightSetService().propose(None)
    footprint=((0,0),(320,0),(320,96),(96,96),(96,320),(0,320));room=SemanticObject("room","L Room","ROOM","deck",footprint=footprint,base_z=0,height=192,thickness=16);proposal=AutoLightSetService().propose(room)
    assert proposal.can_commit and all(inside(candidate.origin[:2],footprint) and 16<candidate.origin[2]<176 for candidate in proposal.candidates)

def test_technical_entity_delete_is_undoable_and_persistent_model_state():
    value=DMDProject.new("Lights");light=TechnicalEntityService().point_light(value,(0,0,64));value.physical_world.extensions.setdefault("org.doom-map-designer.technical-entities-v1",[]).append(light);stack=QUndoStack();stack.push(DeleteTechnicalEntitiesCommand(value,(light["id"],)));assert not value.physical_world.extensions["org.doom-map-designer.technical-entities-v1"];stack.undo();assert value.physical_world.extensions["org.doom-map-designer.technical-entities-v1"][0]["id"]==light["id"];stack.redo();assert not value.physical_world.extensions["org.doom-map-designer.technical-entities-v1"]

def test_material_browser_visibility_is_independent_of_workspace(app,tmp_path):
    window=MainWindow(QSettings(str(tmp_path/"materials.ini"),QSettings.Format.IniFormat));window.show();app.processEvents();materials=window.docks["Materials"];window.workspace.set_workspace("SVG");assert not materials.isHidden();window.workspace.set_workspace("ASSEMBLY");assert not materials.isHidden();window.workspace.set_workspace("BRUSH");assert not materials.isHidden();materials.hide();window.workspace.set_workspace("SVG");assert materials.isHidden();window.close()

def test_deck_lifecycle_is_available_from_2_5d_panel(app,tmp_path):
    window=MainWindow(QSettings(str(tmp_path/"deck-ui.ini"),QSettings.Format.IniFormat));panel=window.workspace.extrusion_panel;deck=panel.create_empty_deck();assert panel.deck.currentData()==deck.id;panel.deck_name.setText("Gameplay");panel.rename_deck();assert window.document.project.decks[0].name=="Gameplay";panel.delete_deck();assert not window.document.project.decks;window.document.undo_stack.undo();assert window.document.project.decks[0].id==deck.id;window.close()

def test_open_project_b_replaces_all_project_a_state(app,tmp_path):
    window=MainWindow(QSettings(str(tmp_path/"open-isolation.ini"),QSettings.Format.IniFormat));window.document.project.add_deck(Deck("a","A",1,0));path=tmp_path/"b.dmd";window.document.replace_project(DMDProject.new("B"));window.save_as(path);window.document.project.add_deck(Deck("transient","Transient",2,64));window.open_project(path);assert window.document.project.identity.name=="B" and not window.document.project.decks and window.document.undo_stack.count()==0;window.close()
