import os
os.environ.setdefault("QT_QPA_PLATFORM","offscreen")
from copy import deepcopy
import pytest
from PySide6.QtCore import QSettings
from PySide6.QtWidgets import QApplication
from PySide6.QtGui import QUndoStack
from dmd.core.geometry import create_box_brush
from dmd.gui.main_window import MainWindow
from dmd.persistence.dmd_v1 import deserialize_project,serialize_project
from dmd.project import CreateDeckFromSelectionCommand,CreateDeckFromSelectionService,DMDProject,DeckPlacementPolicy,PhysicalObject,SemanticObject

def source(identifier,z=0,height=208):return SemanticObject(identifier,identifier,"ROOM",None,None,None,((0,0),(128,0),(128,128),(0,128)),z,height,16,"HOLLOW",properties={"geometry_closed":True,"semantic_resolved":True})
def project():
    value=DMDProject.new("Gate J");first=source("semantic:first");second=source("semantic:second");value.semantic_world.objects.extend((first,second));value.physical_world.objects.append(PhysicalObject("physical:first","Generated First","BRUSH_GROUP",(create_box_brush(0,0,-8,128,128,208),),semantic_object_id=first.id,properties={"brush_ids":["brush:first"],"provenance":"GENERATED_PHYSICAL"}));return value

def test_service_is_nondestructive_and_all_policies():
    value=project();before=deepcopy(value);service=CreateDeckFromSelectionService();first=service.propose(value,("semantic:first",));assert value==before and first.base_z==0 and first.top_z==208
    CreateDeckFromSelectionCommand(value,first).redo();safe=service.propose(value,("semantic:second",),DeckPlacementPolicy.AUTOMATIC_SAFE,16);assert safe.base_z==224
    above=service.propose(value,("semantic:second",),DeckPlacementPolicy.ABOVE_PREVIOUS_DECK,8);assert above.base_z==216
    manual=service.propose(value,("semantic:second",),DeckPlacementPolicy.MANUAL,16,500);assert manual.base_z==500

def test_diagnostics_and_atomic_undo_redo():
    value=project();service=CreateDeckFromSelectionService()
    with pytest.raises(ValueError,match="DECK_SELECTION_EMPTY"):service.propose(value,())
    proposal=service.propose(value,("semantic:first",));stack=QUndoStack();before=deepcopy(value);stack.push(CreateDeckFromSelectionCommand(value,proposal));assert stack.count()==1 and value.semantic_world.get("semantic:first").deck_id==proposal.proposed_deck_id;stack.undo();assert value==before;stack.redo();assert value.semantic_world.get("semantic:first").deck_id==proposal.proposed_deck_id
    with pytest.raises(ValueError,match="DECK_OBJECT_ALREADY_ASSIGNED"):service.propose(value,("semantic:first",))

def test_physical_assignment_and_persistence_two_decks():
    value=project();service=CreateDeckFromSelectionService();CreateDeckFromSelectionCommand(value,service.propose(value,("semantic:first",))).redo()
    with pytest.raises(ValueError,match="DECK_OBJECT_ALREADY_ASSIGNED"):service.propose(value,("physical:first",),DeckPlacementPolicy.MANUAL,16,500)
    value.physical_world.objects[0].semantic_object_id=None;second=service.propose(value,("physical:first",),DeckPlacementPolicy.MANUAL,16,500);command=CreateDeckFromSelectionCommand(value,second);command.redo();loaded=deserialize_project(serialize_project(value));assert len(loaded.decks)==2 and loaded.physical_world.objects[0].properties["deck_id"]==command.deck.id;assert loaded.extensions["org.doom-map-designer.deck-workflow-v1"]["decks"][command.deck.id]["top_z"]==708

@pytest.fixture(scope="module")
def app():return QApplication.instance() or QApplication([])
@pytest.fixture
def window(app,tmp_path):
    value=MainWindow(QSettings(str(tmp_path/"gate_j.ini"),QSettings.Format.IniFormat));value.show();app.processEvents();yield value;value.close();app.processEvents()

def test_svg_and_brush_use_same_real_ui_command(window,app):
    svg=window.create_semantic_shape("REFERENCE");window.selection.select(svg.id);before=window.document.undo_stack.count();command=window.create_deck_from_selection();app.processEvents();assert command and window.document.project.semantic_world.get(svg.id).deck_id==command.deck.id and window.document.undo_stack.count()==before+1;assert window.project_panel.item_for_id(command.deck.id) is not None
    window.workspace.set_workspace("BRUSH");from dmd.gui.commands import CreateManualBrushCommand
    brush=CreateManualBrushCommand(window.document.project,"Deck J Brush",(0,0,300,64,64,364),window.document.notify_content_changed,"physical:gate-j");window.document.push(brush);window.selection.select(brush.created.id);physical_command=window.create_deck_from_selection(DeckPlacementPolicy.MANUAL,16,500);app.processEvents();assigned=next(value for value in window.document.project.physical_world.objects if value.id==brush.created.id);assert physical_command and assigned.properties["deck_id"]==physical_command.deck.id

def test_required_second_deck_uses_real_highest_physical_z():
    value=project();service=CreateDeckFromSelectionService();CreateDeckFromSelectionCommand(value,service.propose(value,("semantic:first",))).redo();proposal=service.propose(value,("semantic:second",),DeckPlacementPolicy.AUTOMATIC_SAFE,16);assert proposal.base_z==224 and proposal.source_bounds==(0.0,208.0)
