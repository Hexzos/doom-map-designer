from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtGui import QAction,QActionGroup,QKeySequence
from PySide6.QtWidgets import QComboBox,QDockWidget,QFileDialog,QLabel,QMainWindow,QMenu,QMessageBox,QTabWidget,QToolBar

from dmd.exporters.doom3_map_exporter import Doom3MapExporter
from dmd.gui.documents import DocumentController
from dmd.gui.commands import CreateLocationCommand,CreateManualBrushCommand,DeletePhysicalBrushCommand,DuplicatePhysicalBrushCommand,GeneratePhysicalGeometryCommand,MovePhysicalEdgeCommand,MovePhysicalFaceCommand,MovePhysicalVertexCommand,RebuildPhysicalScopeCommand,SetAuthoringLockCommand,SetPhysicalStateCommand,TransformPhysicalBrushesCommand
from dmd.gui.docks import HistoryPanel,ImportReviewPanel,InspectorPanel,OutputPanel,ProblemsPanel,ProjectPanel
from dmd.gui.preferences import EditorPreferences,NavigationProfile,PreferencesDialog
from dmd.gui.selection import SelectionService
from dmd.gui.selection.visibility import VisibilityLockService
from dmd.gui.snapping import GRID_VALUES,GridService,SnapMode,SnapService
from dmd.gui.transforms import TransformService
from dmd.gui.workspaces import WORKSPACES,WorkspaceStack
from dmd.gui.viewports import VectorEditMode
from dmd.project import AuthoringReadinessService,CommitScope,PhysicalCommitService,PhysicalEditingService,SvgProjectImportService


class MainWindow(QMainWindow):
    def __init__(self,settings=None,parent=None):
        super().__init__(parent);self.setObjectName("DmdMainWindow");self.resize(1280,800);self.preferences=EditorPreferences(settings);self.selection=SelectionService(self);self.visibility=VisibilityLockService();self.grid=GridService(16,self);self.snap=SnapService(self.grid,self);self.transforms=TransformService();self.document=DocumentController(self.preferences,parent=self);self.workspace=WorkspaceStack(self.grid,self.selection,self.document,visibility=self.visibility);self.setCentralWidget(self.workspace);self.docks={};self._create_docks();self._create_actions();self._create_menus();self._create_toolbar();self._create_status();self._connect();self.preferences.restore_layout(self);self.document.new_project()

    def _create_docks(self):
        self.project_panel=ProjectPanel(self.selection);self.inspector=InspectorPanel(self.selection,self.document);self.import_review=ImportReviewPanel(self.selection);self.problems=ProblemsPanel();self.output_panel=OutputPanel();self.history=HistoryPanel(self.document.undo_stack)
        self._dock("Project",self.project_panel,Qt.DockWidgetArea.LeftDockWidgetArea,"projectDock")
        self._dock("Inspector",self.inspector,Qt.DockWidgetArea.RightDockWidgetArea,"inspectorDock")
        bottom=QTabWidget();bottom.addTab(self.import_review,"Import Review");bottom.addTab(self.problems,"Problems");bottom.addTab(self.output_panel,"Output");bottom.addTab(self.history,"History");self._dock("Problems / Output / History",bottom,Qt.DockWidgetArea.BottomDockWidgetArea,"bottomDock")
        # Named logical panels remain discoverable even while sharing one tabbed dock.
        self.docks["Import Review"]=self.docks["Problems / Output / History"];self.docks["Problems"]=self.docks["Problems / Output / History"];self.docks["Output"]=self.docks["Problems / Output / History"];self.docks["History"]=self.docks["Problems / Output / History"]
    def _dock(self,title,widget,area,name):
        dock=QDockWidget(title,self);dock.setObjectName(name);dock.setWidget(widget);self.addDockWidget(area,dock);self.docks[title]=dock;return dock
    def _action(self,text,slot=None,shortcut=None):
        action=QAction(text,self)
        if slot:action.triggered.connect(slot)
        if shortcut:action.setShortcut(shortcut)
        return action
    def _create_actions(self):
        self.actions={
            "new":self._action("New",self.new_project,QKeySequence.StandardKey.New),"open":self._action("Open…",self.open_dialog,QKeySequence.StandardKey.Open),
            "save":self._action("Save",self.save,QKeySequence.StandardKey.Save),"save_as":self._action("Save As…",self.save_as_dialog,QKeySequence.StandardKey.SaveAs),
            "import_svg":self._action("Import SVG…",self.import_svg_dialog),"export_map":self._action("Export Doom 3 MAP…",self.export_map_dialog),
            "undo":self.document.undo_stack.createUndoAction(self,"Undo"),"redo":self.document.undo_stack.createRedoAction(self,"Redo"),
            "frame_project":self._action("Frame Project",self.frame_project,"Home"),"frame_selection":self._action("Frame Selection",self.frame_selection,"F"),
            "preferences":self._action("Preferences…",self.show_preferences),
            "object_mode":self._action("Object Mode",lambda:self.set_svg_edit_mode("OBJECT"),"V"),"node_mode":self._action("Node Mode",lambda:self.set_svg_edit_mode("NODE"),"N"),
            "duplicate":self._action("Duplicate",self.duplicate_selected,"Ctrl+D"),"mirror_x":self._action("Mirror X",lambda:self.mirror_selected("X")),"mirror_y":self._action("Mirror Y",lambda:self.mirror_selected("Y")),"delete_geometry":self._action("Delete",self.delete_selected,QKeySequence.StandardKey.Delete),"chamfer":self._action("Chamfer Corner",self.chamfer_selected),"radius":self._action("Radius Corner",self.radius_selected),
            "lock_authoring":self._action("Lock Authoring",lambda:self.set_selection_locked(True)),"unlock_authoring":self._action("Unlock Authoring",lambda:self.set_selection_locked(False)),"create_location":self._action("Create Location from Selection",self.create_location_from_selection),
            "preview_rebuild":self._action("Preview Affected Rebuild",self.preview_affected_rebuild),"generate_ready":self._action("Generate Ready Objects",self.generate_ready_objects),"rebuild_affected":self._action("Rebuild Affected",self.rebuild_affected),
            "create_block":self._action("Create Physical Block",self.create_physical_block),"duplicate_physical":self._action("Duplicate Physical",self.duplicate_physical_selected),"lock_physical":self._action("Lock Physical",lambda:self.set_physical_state("physical_locked",True)),"unlock_physical":self._action("Unlock Physical",lambda:self.set_physical_state("physical_locked",False)),"hide_physical":self._action("Hide Physical",lambda:self.set_physical_state("physical_hidden",True)),"show_physical":self._action("Show Physical",lambda:self.set_physical_state("physical_hidden",False)),
        }
        self.actions["undo"].setShortcuts([QKeySequence.StandardKey.Undo]);self.actions["redo"].setShortcuts([QKeySequence("Ctrl+Y"),QKeySequence("Ctrl+Shift+Z")])
    def _create_menus(self):
        bar=self.menuBar();file_menu=bar.addMenu("File")
        for key in ("new","open","save","save_as"):file_menu.addAction(self.actions[key])
        self.recent_menu=file_menu.addMenu("Recent Projects");file_menu.addSeparator();import_menu=file_menu.addMenu("Import");import_menu.addAction(self.actions["import_svg"]);future_map=import_menu.addAction("MAP (future)");future_map.setEnabled(False);future_obj=import_menu.addAction("OBJ (future)");future_obj.setEnabled(False);export_menu=file_menu.addMenu("Export");export_menu.addAction(self.actions["export_map"])
        edit=bar.addMenu("Edit");edit.addAction(self.actions["undo"]);edit.addAction(self.actions["redo"]);edit.addSeparator();edit.addAction(self.actions["duplicate"]);edit.addAction(self.actions["delete_geometry"]);edit.addAction(self.actions["lock_authoring"]);edit.addAction(self.actions["unlock_authoring"]);geometry=edit.addMenu("Geometry");geometry.addAction(self.actions["mirror_x"]);geometry.addAction(self.actions["mirror_y"]);geometry.addAction(self.actions["chamfer"]);geometry.addAction(self.actions["radius"])
        view=bar.addMenu("View");view.addAction(self.actions["frame_project"]);view.addAction(self.actions["frame_selection"])
        for title,dock in (("Project",self.docks["Project"]),("Inspector",self.docks["Inspector"]),("Problems / Output / History",self.docks["Problems / Output / History"])):view.addAction(dock.toggleViewAction())
        create=bar.addMenu("Create")
        for kind in ("ROOM","CORRIDOR","SOLID","VOID","REFERENCE"):
            create.addAction(self._action(f"Create {kind.title()}",lambda checked=False,value=kind:self.create_semantic_shape(value)))
        create.addSeparator();create.addAction(self.actions["create_block"])
        tools=bar.addMenu("Tools");tools.addAction(self.actions["preferences"]);tools.addAction(self.actions["create_location"]);tools.addAction(self.actions["duplicate_physical"]);tools.addAction(self.actions["lock_physical"]);tools.addAction(self.actions["unlock_physical"]);tools.addAction(self.actions["hide_physical"]);tools.addAction(self.actions["show_physical"]);project_settings=tools.addAction("Project Settings (foundation)");project_settings.setEnabled(False);build=bar.addMenu("Build");build.addAction(self.actions["preview_rebuild"]);build.addAction(self.actions["generate_ready"]);build.addAction(self.actions["rebuild_affected"]);bar.addMenu("Help");self._update_recent()
    def _create_toolbar(self):
        toolbar=QToolBar("Workspaces",self);toolbar.setObjectName("workspaceToolbar");self.addToolBar(toolbar);group=QActionGroup(self);group.setExclusive(True);self.workspace_actions={}
        for index,name in enumerate(WORKSPACES):
            action=self._action(name,lambda checked=False,value=name:self.workspace.set_workspace(value));action.setCheckable(True);action.setChecked(index==0);group.addAction(action);toolbar.addAction(action);self.workspace_actions[name]=action
        toolbar.addSeparator();mode_group=QActionGroup(self);mode_group.setExclusive(True)
        for key in ("object_mode","node_mode"):self.actions[key].setCheckable(True);mode_group.addAction(self.actions[key]);toolbar.addAction(self.actions[key])
        self.actions["object_mode"].setChecked(True);toolbar.addSeparator();toolbar.addWidget(QLabel("Grid "));self.grid_combo=QComboBox();self.grid_combo.addItems([str(v) for v in GRID_VALUES]);self.grid_combo.setCurrentText("16");self.grid_combo.currentTextChanged.connect(lambda value:self.grid.set_value(int(value)));toolbar.addWidget(self.grid_combo)
    def _create_status(self):
        self.grid_status=QLabel("Grid 16");self.snap_status=QLabel("Snap Grid");self.coordinate_status=QLabel("X 0 Y 0 Z 0");self.engine_status=QLabel("Doom 3");self.ready_status=QLabel("Ready")
        for widget in (self.grid_status,self.snap_status,self.coordinate_status,self.engine_status):self.statusBar().addWidget(widget)
        self.statusBar().addPermanentWidget(self.ready_status)
    def _connect(self):
        self.document.project_changed.connect(self._project_changed);self.document.content_changed.connect(self._content_changed);self.document.title_changed.connect(self.setWindowTitle);self.document.output.connect(self.output_panel.write);self.document.recovery_found.connect(self._offer_recovery);self.grid.changed.connect(lambda value:self.grid_status.setText(f"Grid {value}{' — Fine Grid' if value<=4 else ''}"));self.selection.changed.connect(lambda _ids:self._update_workspace_status());self.workspace.changed.connect(lambda _name:self._update_workspace_status());self.problems.diagnostic_activated.connect(lambda object_id:self.selection.select(object_id) if object_id else None);self.workspace.commit_button.clicked.connect(self.commit_current_proposal);self.workspace.assembly_mode.currentTextChanged.connect(lambda value:self.preview_affected_rebuild() if value=="Brush Proposal" else None)
        for view in self.workspace.views.values():
            if hasattr(view,"coordinates_changed"):view.coordinates_changed.connect(lambda x,y,z:self.coordinate_status.setText(f"X {x:.1f} Y {y:.1f} Z {z:.1f}"))
            if hasattr(view,"selection_requested"):view.selection_requested.connect(lambda object_id,additive=False:self.selection.select(object_id,additive=additive))
    def _project_changed(self,project):self.selection.clear();self.project_panel.set_project(project);self.inspector.set_project(project);self.import_review.set_project(project);self.workspace.set_project(project);self._refresh_diagnostics();self._update_workspace_status();self._update_recent()
    def _content_changed(self):
        project=self.document.project
        if project:self.project_panel.set_project(project);self.inspector.set_project(project);self.import_review.set_project(project);self.workspace.set_project(project);self._refresh_diagnostics();self._update_workspace_status()
    def _refresh_diagnostics(self):
        project=self.document.project
        if not project:self.problems.set_diagnostics([]);return
        diagnostics=list(AuthoringReadinessService().project_diagnostics(project));scene=self.workspace.views["ASSEMBLY"].preview_scene
        if scene:diagnostics.extend(item for item in scene.diagnostics if item not in diagnostics)
        objects={obj.id:obj for obj in project.semantic_world.objects};self.problems.set_diagnostics([{"severity":item.severity,"object":objects[item.object_id].name,"object_id":item.object_id,"message":item.message} for item in diagnostics])
    def _update_workspace_status(self):
        project=self.document.project
        if not project:self.ready_status.setText("Ready");return
        if self.workspace.current=="BRUSH":
            mode=self.workspace.brush_mode.currentText();selected=self.selection.primary_id or "No Selection";safe="Safe";self.ready_status.setText(f"BRUSH | {mode.title()} | Grid {self.grid.value} | Snap Grid | {len(project.physical_world.brushes())} Brushes | {selected} | {safe}");return
        scene=self.workspace.views["ASSEMBLY"].preview_scene
        if self.workspace.current=="ASSEMBLY" and scene:self.ready_status.setText(f"ASSEMBLY | {len(scene.deck_ids)} Decks | {scene.ready_count} Ready | {scene.blocked_count} Blocked")
        else:
            unresolved=sum(not AuthoringReadinessService().evaluate(project,obj).ready for obj in project.semantic_world.objects);object_id=self.selection.primary_id;selected=project.semantic_world.get(object_id).deck_id if object_id else "No Deck";mode=self.workspace.views["SVG"].edit_mode.value;detail=f"{len(self.workspace.views['SVG'].selected_vertices)} vertices" if mode=="NODE" else project.semantic_world.get(object_id).name if object_id else f"{len(project.semantic_world.objects)} Objects";self.ready_status.setText(f"SVG | {mode.title()} | Grid {self.grid.value} | Snap Grid | {selected} | {detail} | {unresolved} Unresolved")
    def set_svg_edit_mode(self,mode):self.workspace.views["SVG"].set_edit_mode(VectorEditMode(mode));self._update_workspace_status()
    def _active_deck(self):
        project=self.document.project
        if self.selection.primary_id:
            try:return project.semantic_world.get(self.selection.primary_id).deck_id
            except ValueError:pass
        if not project.decks:raise ValueError("CREATE_REQUIRES_DECK")
        return project.decks[0].id
    def create_semantic_shape(self,kind):
        view=self.workspace.views["SVG"];spacing=self.grid.value;index=len(self.document.project.semantic_world.objects);origin=((index%8)*spacing*10,(index//8)*spacing*10);return view.create_shape(kind,self._active_deck(),origin,(origin[0]+spacing*8,origin[1]+spacing*6),self.document)
    def duplicate_selected(self):
        if self.selection.primary_id:return self.workspace.views["SVG"].duplicate_object(self.selection.primary_id,self.document)
    def mirror_selected(self,axis):
        for object_id in self.selection.selected_ids:self.workspace.views["SVG"].mirror_object(object_id,axis,self.document)
    def delete_selected(self):
        if self.workspace.current=="BRUSH":
            for brush_id in tuple(self._selected_physical_brush_ids()):self.document.push(DeletePhysicalBrushCommand(self.document.project,brush_id,self.document.notify_content_changed))
            self.selection.clear();return
        for object_id in tuple(self.selection.selected_ids):self.workspace.views["SVG"].delete_object(object_id,self.document)
    def set_selection_locked(self,locked):
        ids=self.selection.selected_ids
        if ids:self.document.push(SetAuthoringLockCommand(self.document.project,ids,locked,self.document.notify_content_changed))
    def create_location_from_selection(self):
        ids=self.selection.selected_ids
        if ids:
            index=len(self.document.project.extensions.get("org.doom-map-designer.locations-v1",{}).get("locations",[]))+1
            self.document.push(CreateLocationCommand(self.document.project,f"location_{index}",f"Location {index}",ids,self.document.notify_content_changed))
    def preview_affected_rebuild(self):
        scope=CommitScope.AFFECTED if self.selection.selected_ids else CommitScope.READY_OBJECTS
        proposal=PhysicalCommitService().propose(self.document.project,self.selection.selected_ids,scope);self.workspace.assembly_mode.setCurrentText("Brush Proposal");self.workspace.set_brush_proposal(proposal);self.output_panel.write(f"Brush Proposal: {proposal.proposed_brush_count} brushes, {len(proposal.conflicts)} conflicts");return proposal
    def generate_ready_objects(self):
        proposal=PhysicalCommitService().propose(self.document.project,scope=CommitScope.READY_OBJECTS);self.workspace.set_brush_proposal(proposal)
        self.output_panel.write(f"Physical proposal: {len(proposal.units)} objects, {proposal.proposed_brush_count} brushes, {len(proposal.opening_records)} openings")
        if proposal.can_commit:
            self.document.push(GeneratePhysicalGeometryCommand(self.document.project,proposal,self.document.notify_content_changed));self.output_panel.write("Physical commit complete")
        else:self.output_panel.write("Physical commit blocked; review Problems and Import Review")
    def rebuild_affected(self):
        proposal=PhysicalCommitService().propose(self.document.project,self.selection.selected_ids,CommitScope.AFFECTED);self.workspace.set_brush_proposal(proposal)
        if proposal.can_commit:self.document.push(RebuildPhysicalScopeCommand(self.document.project,proposal,self.document.notify_content_changed))
    def commit_current_proposal(self):
        proposal=self.workspace.views["ASSEMBLY"].brush_proposal
        if proposal and proposal.can_commit:self.document.push(GeneratePhysicalGeometryCommand(self.document.project,proposal,self.document.notify_content_changed))
    def _selected_physical_brush_ids(self):
        service=PhysicalEditingService();result=[]
        for value in self.selection.selected_ids:
            try:service.find(self.document.project,value);result.append(value);continue
            except ValueError:pass
            obj=next((item for item in self.document.project.physical_world.objects if item.id==value),None)
            if obj:result.extend(service.brush_ids(obj))
        return tuple(dict.fromkeys(result))
    def transform_physical_selection(self,operation,values,gesture_id=None):
        ids=self._selected_physical_brush_ids()
        if operation=="MOVE":values=tuple(round(value/self.grid.value)*self.grid.value for value in values)
        if ids:self.document.push(TransformPhysicalBrushesCommand(self.document.project,ids,operation,values,self.document.notify_content_changed,gesture_id))
    def move_physical_face(self,index,distance):
        ids=self._selected_physical_brush_ids()
        distance=round(distance/self.grid.value)*self.grid.value
        if len(ids)==1:self.document.push(MovePhysicalFaceCommand(self.document.project,ids[0],index,distance,self.document.notify_content_changed))
    def move_physical_edge(self,index,delta):
        ids=self._selected_physical_brush_ids()
        delta=tuple(round(value/self.grid.value)*self.grid.value for value in delta)
        if len(ids)==1:self.document.push(MovePhysicalEdgeCommand(self.document.project,ids[0],index,delta,self.document.notify_content_changed))
    def move_physical_vertex(self,index,delta):
        ids=self._selected_physical_brush_ids()
        delta=tuple(round(value/self.grid.value)*self.grid.value for value in delta)
        if len(ids)==1:self.document.push(MovePhysicalVertexCommand(self.document.project,ids[0],index,delta,self.document.notify_content_changed))
    def create_physical_block(self,bounds=None):
        spacing=self.grid.value;bounds=bounds or (0,0,0,spacing*4,spacing*4,spacing*4);command=CreateManualBrushCommand(self.document.project,"Manual Block",bounds,self.document.notify_content_changed);self.document.push(command);self.selection.select(command.created.properties["brush_ids"][0]);return command.created
    def duplicate_physical_selected(self):
        ids=self._selected_physical_brush_ids()
        if len(ids)==1:
            command=DuplicatePhysicalBrushCommand(self.document.project,ids[0],(self.grid.value,self.grid.value,0),self.document.notify_content_changed);self.document.push(command);self.selection.select(command.created.properties["brush_ids"][0]);return command.created
    def set_physical_state(self,key,value):
        service=PhysicalEditingService();object_ids=[]
        for selected in self.selection.selected_ids:
            try:obj,_=service.find(self.document.project,selected);object_ids.append(obj.id)
            except ValueError:
                if any(item.id==selected for item in self.document.project.physical_world.objects):object_ids.append(selected)
        if object_ids:self.document.push(SetPhysicalStateCommand(self.document.project,object_ids,key,value,self.document.notify_content_changed))
    def chamfer_selected(self):
        if self.selection.primary_id:self.workspace.views["SVG"].chamfer_corner(self.selection.primary_id,0,self.grid.value,self.document)
    def radius_selected(self):
        if self.selection.primary_id:self.workspace.views["SVG"].radius_corner(self.selection.primary_id,0,self.grid.value,self.document)
    def new_project(self):self.document.new_project()
    def open_project(self,path,recover=False):return self.document.open(path,recover)
    def save(self):
        try:return self.document.save()
        except ValueError as exc:
            if str(exc)=="SAVE_AS_REQUIRED":return self.save_as_dialog()
            raise
    def save_as(self,path):return self.document.save_as(path)
    def open_dialog(self):
        path,_=QFileDialog.getOpenFileName(self,"Open DMD Project","","DMD Project (*.dmd)")
        if path:self.open_project(path)
    def save_as_dialog(self):
        path,_=QFileDialog.getSaveFileName(self,"Save DMD Project","","DMD Project (*.dmd)")
        if path:return self.save_as(path)
    def import_svg_dialog(self):
        path,_=QFileDialog.getOpenFileName(self,"Import SVG","","SVG (*.svg)")
        if path:
            self.document.output.emit(f"SVG analysis: {path}");session=SvgProjectImportService().import_svg(self.document.project,path);self.document.output.emit(f"SVG import resolved: {session.id} · {len(session.semantic_object_ids)} semantic objects");self.document.output.emit("Review semantic, deck, construction, height, thickness, and Base Z before Assembly");self.document.notify_content_changed()
    def export_map_dialog(self):
        path,_=QFileDialog.getSaveFileName(self,"Export Doom 3 MAP","","Doom 3 MAP (*.map)")
        if path:Doom3MapExporter().export_project(self.document.project.as_map_project(),path);self.output_panel.write(f"Export complete: {path}")
    def frame_project(self):
        view=self.workspace.views[self.workspace.current]
        if hasattr(view,"frame_project"):view.frame_project()
    def frame_selection(self):
        view=self.workspace.views[self.workspace.current]
        if hasattr(view,"frame_selection"):view.frame_selection()
    def set_navigation_profile(self,profile):self.preferences.set_navigation_profile(profile);self.output_panel.write(f"Navigation profile: {NavigationProfile(profile).value}")
    def show_preferences(self):
        dialog=PreferencesDialog(self.preferences,self)
        if dialog.exec():self.document.autosave_timer.setInterval(max(10,self.preferences.autosave_interval())*1000);self.output_panel.write("Preferences updated")
    def _offer_recovery(self,primary):
        box=QMessageBox(self);box.setWindowTitle("Recovery version found");box.setText("A newer valid recovery file exists.");recover=box.addButton("Recover",QMessageBox.ButtonRole.AcceptRole);original=box.addButton("Open Original",QMessageBox.ButtonRole.ActionRole);discard=box.addButton("Discard Recovery",QMessageBox.ButtonRole.DestructiveRole);box.exec();clicked=box.clickedButton()
        if clicked is recover:self.document.open(primary,recover=True)
        elif clicked is discard:self.document.discard_recovery(primary);self.document.open(primary)
        else:self.document.open_original(primary)
    def _update_recent(self):
        if not hasattr(self,"recent_menu"):return
        self.recent_menu.clear()
        for path in self.preferences.recent_projects():
            action=self.recent_menu.addAction(path);action.setEnabled(Path(path).exists());action.triggered.connect(lambda checked=False,value=path:self.open_project(value))
    def closeEvent(self,event):self.preferences.save_layout(self);super().closeEvent(event)
