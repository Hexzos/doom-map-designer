import pytest
from PySide6.QtCore import QSettings
from PySide6.QtGui import QContextMenuEvent,QKeySequence
from PySide6.QtWidgets import QApplication

from dmd.gui.main_window import MainWindow
from dmd.gui.primitives import PrimitiveShape


@pytest.fixture(scope="module")
def app():return QApplication.instance() or QApplication([])


@pytest.fixture
def window(app,tmp_path):
    settings=QSettings(str(tmp_path/"shortcuts.ini"),QSettings.Format.IniFormat);settings.setValue("paths/workspace_root",str(tmp_path/"DMD"));value=MainWindow(settings);yield value;value.close();app.processEvents()


def shortcuts(action):return {value.toString(QKeySequence.SequenceFormat.PortableText) for value in action.shortcuts()}


def test_standard_clipboard_and_modeling_duplicate_shortcuts(window):
    assert "Ctrl+C" in shortcuts(window.actions["copy"]);assert "Ctrl+X" in shortcuts(window.actions["cut"]);assert "Ctrl+V" in shortcuts(window.actions["paste"]);assert {"Ctrl+D","Shift+D"}.issubset(shortcuts(window.actions["duplicate"]))


def test_svg_copy_paste_and_cut_are_multi_selection_undoable(window):
    first=window.create_semantic_shape("REFERENCE",PrimitiveShape.RECTANGLE);second=window.create_semantic_shape("REFERENCE",PrimitiveShape.TRIANGLE);window.selection.set_selection((first.id,second.id));window.copy_selected();command=window.paste_geometry();assert len(command.semantic)==2 and len(window.document.project.semantic_world.objects)==4;window.document.undo_stack.undo();assert len(window.document.project.semantic_world.objects)==2;window.selection.set_selection((first.id,second.id));window.cut_selected();assert not window.document.project.semantic_world.objects;window.paste_geometry();assert len(window.document.project.semantic_world.objects)==2


def test_brush_copy_paste_creates_independent_manual_physical(window):
    created=window.create_physical_block();window.workspace.set_workspace("BRUSH");window.selection.select(created.id);window.copy_selected();command=window.paste_geometry();assert len(command.physical)==1 and len(window.document.project.physical_world.objects)==2;copy=command.physical[0];assert copy.semantic_object_id is None and copy.properties["provenance"]=="MANUAL_PHYSICAL"


def test_second_context_click_toggles_persistent_menu(window):
    view=window.workspace.views["SVG"];created=window.create_semantic_shape("REFERENCE",PrimitiveShape.RECTANGLE);window.selection.select(created.id);event=QContextMenuEvent(QContextMenuEvent.Reason.Mouse,view.rect().center(),view.mapToGlobal(view.rect().center()));view.contextMenuEvent(event);assert view._context_menu is not None and view._context_menu.isVisible();assert [action.text().split("\t")[0] for action in view._context_menu.actions() if not action.isSeparator()]==["Copy","Cut","Paste","Duplicate","Delete Vector"];view.contextMenuEvent(event);assert view._context_menu is None


def test_brush_context_menu_exposes_same_core_edit_commands(window):
    created=window.create_physical_block();window.workspace.set_workspace("BRUSH");window.selection.select(created.id);view=window.workspace.views["BRUSH"];event=QContextMenuEvent(QContextMenuEvent.Reason.Mouse,view.rect().center(),view.mapToGlobal(view.rect().center()));view.contextMenuEvent(event);assert [action.text().split("\t")[0] for action in view._context_menu.actions() if not action.isSeparator()]==["Copy","Cut","Paste","Duplicate","Delete Physical Selection"];view.contextMenuEvent(event)
