import os
os.environ.setdefault("QT_QPA_PLATFORM","offscreen")
from PySide6.QtCore import QSettings
from PySide6.QtWidgets import QApplication
from dmd.core.deck import Deck
from dmd.gui.main_window import MainWindow
from dmd.project import DMDProject,SemanticObject

def room(identifier,x=0,y=0):return SemanticObject(identifier,identifier,"ROOM","deck:m1",footprint=((x,y),(x+256,y),(x+256,y+256),(x,y+256)),base_z=0,height=160,thickness=16,construction="HOLLOW",properties={"geometry_closed":True,"semantic_resolved":True,"deck_resolved":True,"extrusion_configured":True})
def configured_window(tmp_path,count=1):
    app=QApplication.instance() or QApplication([]);window=MainWindow(QSettings(str(tmp_path/"m1.ini"),QSettings.Format.IniFormat));project=DMDProject.new("M1");project.add_deck(Deck("deck:m1","M1",1,0));project.semantic_world.objects.extend(room(f"room:{i}",i*320,0) for i in range(count));window.document.project=project;window.document.project_changed.emit(project);window.workspace.set_workspace("ASSEMBLY");window.selection.set_selection(tuple(obj.id for obj in project.semantic_world.objects));window.workspace.extrusion_panel.set_project(project);app.processEvents();return window,app

def test_real_preview_and_generate_have_separate_structured_traces(tmp_path):
    window,app=configured_window(tmp_path,2);panel=window.workspace.extrusion_panel;before=len(window.document.project.physical_world.objects);panel.preview();preview=panel.last_performance_trace;assert preview.operation=="PREVIEW" and {"normalization","proposal","semantic_resolver","extrusion","brush_safety","viewport"}<=set(preview.stages) and len(window.document.project.physical_world.objects)==before;panel.generate();generate=panel.last_performance_trace;assert generate.operation=="GENERATE" and "commit" in generate.stages and "semantic_resolver" not in generate.stages and len(window.document.project.physical_world.objects)>before;window.close();app.processEvents()

def test_structural_guards_do_not_use_fragile_millisecond_limits(tmp_path):
    window,app=configured_window(tmp_path,1);panel=window.workspace.extrusion_panel;panel.preview();trace=panel.last_performance_trace;assert trace.stages["semantic_resolver"].invocation_count<=2 and trace.stages["proposal"].invocation_count<=2 and "decomposition" not in trace.stages;first=panel.current_proposal.proposed_brush_count;panel.generate();assert first==sum(len(obj.brushes) for obj in window.document.project.physical_world.objects);window.close();app.processEvents()
