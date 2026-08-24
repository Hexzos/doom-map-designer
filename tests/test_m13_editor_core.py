import copy
import os
os.environ.setdefault("QT_QPA_PLATFORM","offscreen")

import pytest
from PySide6.QtCore import QSettings
from PySide6.QtGui import QUndoStack
from PySide6.QtWidgets import QApplication

from dmd.core.deck import Deck
from dmd.gui.commands import ChangeDeckCommand,ChangePropertyCommand,MoveObjectCommand,RenameObjectCommand
from dmd.gui.preferences import EditorPreferences,NavigationProfile
from dmd.gui.selection import SelectionMode,SelectionService
from dmd.gui.selection.visibility import VisibilityLockService
from dmd.gui.snapping import GRID_VALUES,GridService,SnapMode,SnapService
from dmd.gui.transforms import PivotMode,TransformService,TransformSpace
from dmd.project import DMDProject,SemanticObject


@pytest.fixture(scope="module",autouse=True)
def qt_app():return QApplication.instance() or QApplication([])


def project():
    value=DMDProject.new("Editor",project_id="project:editor");value.add_deck(Deck("deck_1","Deck 1",1,0));value.add_deck(Deck("deck_2","Deck 2",2,256));value.semantic_world.objects.append(SemanticObject("semantic:room","Room A","ROOM","deck_1",footprint=((0,0),(64,0),(64,64),(0,64)),height=160,thickness=16));return value


def test_selection_service_is_authoritative_and_deterministic():
    service=SelectionService();changes=[];service.changed.connect(changes.append);service.select("a");service.select("b",additive=True);service.select("a",toggle=True)
    assert service.selected_ids==("b",) and changes[-1]==("b",)
    service.clear();assert service.primary_id is None
    service.set_mode(SelectionMode.FACE);assert service.mode is SelectionMode.FACE


def test_visibility_and_lock_are_editor_only_with_group_propagation():
    value=project();before=copy.deepcopy(value)
    service=VisibilityLockService();service.apply_group(["a","b"],visible=False,locked=True)
    assert not service.state("a").visible and service.state("b").locked
    assert value==before


@pytest.mark.parametrize("grid",GRID_VALUES)
def test_complete_grid_hierarchy(grid):assert GridService(grid).value==grid


def test_grid_defaults_categories_adaptive_levels_and_invalid_values():
    grid=GridService();assert grid.value==16 and grid.category=="STRUCTURAL"
    assert grid.visible_levels(.1)==(256,128,64);assert grid.visible_levels(10)==(8,4,2,1)
    grid.set_value(4);assert grid.category=="DETAIL"
    with pytest.raises(ValueError):grid.set_value(.5)


def test_grid_vertex_and_angle_snapping_are_deterministic():
    snap=SnapService(GridService(16));assert snap.snap_point(17,-17)==(16,-16);assert snap.snap_point(16,-16)==(16,-16);assert snap.snap_angle(22)==15
    snap.set_enabled(SnapMode.VERTEX,True);assert snap.nearest_vertex((9,9),[(0,0),(10,10)])==(10,10)
    assert {SnapMode.GRID,SnapMode.VERTEX}.issubset(snap.enabled)


def test_navigation_profiles_switch_without_project_mutation(tmp_path):
    value=project();before=copy.deepcopy(value);settings=QSettings(str(tmp_path/"prefs.ini"),QSettings.Format.IniFormat);preferences=EditorPreferences(settings)
    for profile in NavigationProfile:preferences.set_navigation_profile(profile);assert preferences.navigation_profile() is profile
    assert value==before


def test_transform_service_supports_move_rotate_scale_and_future_modes():
    service=TransformService();points=((1,1),(2,1));assert service.translated_footprint(points,3,-1)==((4,0),(5,0));assert service.scaled_footprint(points,2,3)==((2,3),(4,3));rotated=service.rotated_footprint(((1,0),),90);assert rotated[0][0]==pytest.approx(0,abs=1e-8) and rotated[0][1]==pytest.approx(1)
    assert TransformSpace.LOCAL.value=="LOCAL" and PivotMode.CUSTOM.value=="CUSTOM"


def test_representative_commands_execute_undo_and_redo():
    value=project();stack=QUndoStack();obj=value.semantic_world.objects[0]
    commands=[RenameObjectCommand(value,obj.id,"Lab"),ChangePropertyCommand(value,obj.id,"height",192),ChangeDeckCommand(value,obj.id,"deck_2"),MoveObjectCommand(value,obj.id,16,-8,32)]
    for command in commands:stack.push(command)
    assert (obj.name,obj.height,obj.deck_id,obj.base_z,obj.footprint[0])==("Lab",192,"deck_2",32,(16,-8))
    while stack.canUndo():stack.undo()
    assert (obj.name,obj.height,obj.deck_id,obj.base_z,obj.footprint[0])==("Room A",160,"deck_1",0,(0,0))
    while stack.canRedo():stack.redo()
    assert obj.name=="Lab" and obj.height==192


def test_move_command_compression_produces_one_history_operation():
    value=project();stack=QUndoStack();obj=value.semantic_world.objects[0]
    for dx in (1,2,3,8,16):stack.push(MoveObjectCommand(value,obj.id,dx,0,gesture_id="drag-1"))
    assert stack.count()==1 and obj.footprint[0]==(16,0)
    stack.undo();assert obj.footprint[0]==(0,0)


def test_compound_command_uses_one_visible_history_entry():
    value=project();stack=QUndoStack();obj=value.semantic_world.objects[0];stack.beginMacro("Compound Edit");stack.push(RenameObjectCommand(value,obj.id,"Macro Room"));stack.push(ChangePropertyCommand(value,obj.id,"height",224));stack.endMacro()
    assert stack.count()==1 and stack.text(0)=="Compound Edit";stack.undo();assert obj.name=="Room A" and obj.height==160


def test_command_validation_rejects_invalid_domain_edits():
    value=project();obj=value.semantic_world.objects[0]
    with pytest.raises(ValueError):RenameObjectCommand(value,obj.id," ")
    with pytest.raises(ValueError):ChangePropertyCommand(value,obj.id,"height",-1)
    with pytest.raises(ValueError):ChangeDeckCommand(value,obj.id,"missing")
    with pytest.raises(ValueError):MoveObjectCommand(value,obj.id,float("nan"),0)
