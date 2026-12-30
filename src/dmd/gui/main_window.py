from copy import deepcopy
from pathlib import Path

from PySide6.QtCore import QEvent,QPointF,Qt
from PySide6.QtGui import QAction,QActionGroup,QKeySequence,QTransform
from PySide6.QtWidgets import QAbstractSpinBox,QApplication,QComboBox,QDockWidget,QFileDialog,QInputDialog,QLabel,QLineEdit,QMainWindow,QMenu,QMessageBox,QPlainTextEdit,QSizePolicy,QTabWidget,QTextEdit,QToolBar,QWidget

from dmd.exporters.doom3_map_exporter import Doom3MapExporter
from dmd.gui.documents import DocumentController
from dmd.gui.commands import AcceptObjImportCommand,AssignMaterialCommand,AssignMaterialToBrushCommand,AssignSemanticToPhysicalCommand,CSGIntersectCommand,CSGMergeCommand,CSGShellCommand,CSGSubtractCommand,CleanupWallJunctionsCommand,CreateAutoLightSetCommand,CreateLocationCommand,CreateManualBrushCommand,CreatePhysicalProposalCommand,CreateTechnicalEntityCommand,CreateVisportalTechnicalCommand,DeleteImportedMeshesCommand,DeletePhysicalBrushCommand,DeletePhysicalGroupsCommand,DeleteSemanticShapesCommand,DeleteTechnicalEntitiesCommand,DeleteVisportalTechnicalCommand,DuplicateImportedMeshCommand,DuplicatePhysicalBrushCommand,ExtrudeFaceCommand,GeneratePhysicalGeometryCommand,GroupPhysicalObjectsCommand,MergePhysicalBrushesCommand,MovePhysicalEdgeCommand,MovePhysicalFaceCommand,MovePhysicalVertexCommand,MoveVectorObjectCommand,MoveVisportalTechnicalCommand,PasteGeometryCommand,RebuildPhysicalScopeCommand,RotateTechnicalEntityCommand,RotateVectorObjectCommand,ScaleVectorObjectCommand,SetAuthoringLockCommand,SetComponentUnlockCommand,SetCurveApproximationCommand,SetImportedMeshTransformCommand,SetImportedMeshVisibilityCommand,SetPhysicalStateCommand,SetTechnicalPropertiesCommand,SnapConnectionCommand,TransformImportedMeshesCommand,TransformPhysicalBrushesCommand,TransformPhysicalGroupsCommand,TransformTechnicalEntityCommand,UngroupPhysicalBrushesCommand
from dmd.gui.modal_geometry import CSGOperandContext
from dmd.gui.commands.mesh_commands import AssignImportedMeshMaterialCommand
from dmd.gui.docks import HistoryPanel,ImportReviewPanel,InspectorPanel,MaterialBrowserPanel,OutputPanel,ProblemsPanel,ProjectPanel
from dmd.materials import MaterialValidator
from dmd.gui.preferences import EditorPreferences,NavigationProfile,PreferencesDialog
from dmd.gui.selection import SelectionService
from dmd.gui.selection.visibility import VisibilityLockService
from dmd.gui.snapping import GRID_VALUES,GridService,SnapMode,SnapService
from dmd.gui.transforms import TransformService
from dmd.gui.workspaces import ContextualToolsPanel,WORKSPACES,WorkspaceStack
from dmd.gui.viewports import LabelMode,SpatialView,VectorEditMode
from dmd.gui.primitives import PRIMITIVE_LABELS,PRIMITIVE_PRESET_SIZE,PrimitiveShape
from dmd.core.world_coordinates import normalize_degrees,scale_delta_to_factor,scale_factor_to_delta
from dmd.project import AutoLightSetService,AuthoringReadinessService,BrushAuthoringService,CommitScope,CreateDeckFromSelectionCommand,CreateDeckFromSelectionService,DeckPlacementPolicy,ObjImportService,PhysicalCommitService,PhysicalEditingService,PhysicalValidationService,PlaneSolidService,SvgProjectImportService,TechnicalEntityService,Transform3D,VisportalValidator,effective_authoring_locked,DeckAuthoringService,assign_deck_command,create_deck_command,remove_from_deck_command,rename_deck_command,reorder_deck_command
from dmd.project.svg_brush_candidate import SvgBrushCandidateService


class MainWindow(QMainWindow):
    def __init__(self,settings=None,parent=None):
        self._geometry_clipboard=None;self._light_proposal=None;self._visportal_proposal=None;self._visportal_opening=None;self._validation_report=None;self._svg_brush_candidate=None;self._svg_brush_proposal=None;self._material_problems=[];self._csg_context=CSGOperandContext()
        super().__init__(parent);self.setObjectName("DmdMainWindow");self.resize(1280,800);self.preferences=EditorPreferences(settings);self.preferences.ensure_workspace_directories();self.selection=SelectionService(self);self.visibility=VisibilityLockService();self.grid=GridService(16,self);self.snap=SnapService(self.grid,self);self.transforms=TransformService();self.document=DocumentController(self.preferences,parent=self);self.workspace=WorkspaceStack(self.grid,self.selection,self.document,visibility=self.visibility,snap=self.snap);self.setCentralWidget(self.workspace);self.docks={};self._create_docks();self._create_actions();self._create_menus();self._create_toolbar();self._create_status();self._connect();self.preferences.restore_layout(self);QApplication.instance().installEventFilter(self);self.document.new_project()
        from dmd.gui.construction import Construction
        self.construction = Construction(self)
        from dmd.gui.desktop import Desktop
        self.desktop = Desktop(self)

    def _create_docks(self):
        self.project_panel=ProjectPanel(self.selection);self.inspector=InspectorPanel(self.selection,self.document);self.import_review=ImportReviewPanel(self.selection);self.problems=ProblemsPanel();self.output_panel=OutputPanel();self.history=HistoryPanel(self.document.undo_stack);self.tools_panel=ContextualToolsPanel(self.workspace);self.material_browser=MaterialBrowserPanel(document=self.document);self._apply_fov_preferences()
        self._dock("Project",self.project_panel,Qt.DockWidgetArea.LeftDockWidgetArea,"projectDock")
        self._dock("Tools",self.tools_panel,Qt.DockWidgetArea.RightDockWidgetArea,"toolsDock")
        bottom=[]
        for title,widget,name in (("Inspector",self.inspector,"inspectorDock"),("Materials",self.material_browser,"materialsDock"),("Problems",self.problems,"problemsDock"),("Output",self.output_panel,"outputDock"),("History",self.history,"historyDock"),("Import Review",self.import_review,"importReviewDock")):bottom.append(self._dock(title,widget,Qt.DockWidgetArea.BottomDockWidgetArea,name))
        for dock in bottom[1:]:self.tabifyDockWidget(bottom[0],dock)
        self.bottom_docks=tuple(bottom);self.bottom_tabs=None;bottom[0].raise_();self.resizeDocks((bottom[0],),(140,),Qt.Orientation.Vertical)
    def _dock(self,title,widget,area,name):
        dock=QDockWidget(title,self);dock.setObjectName(name);dock.setAllowedAreas(Qt.DockWidgetArea.AllDockWidgetAreas);dock.setFeatures(QDockWidget.DockWidgetFeature.DockWidgetClosable|QDockWidget.DockWidgetFeature.DockWidgetMovable|QDockWidget.DockWidgetFeature.DockWidgetFloatable)
        if area==Qt.DockWidgetArea.BottomDockWidgetArea:
            widget.setMinimumSize(0,0);widget_policy=widget.sizePolicy();widget_policy.setVerticalPolicy(QSizePolicy.Policy.Ignored);widget.setSizePolicy(widget_policy);dock.setMinimumHeight(28);dock_policy=dock.sizePolicy();dock_policy.setVerticalPolicy(QSizePolicy.Policy.Ignored);dock.setSizePolicy(dock_policy)
        dock.setWidget(widget);self.addDockWidget(area,dock);self.docks[title]=dock;return dock
    def _action(self,text,slot=None,shortcut=None):
        action=QAction(text,self)
        if slot:action.triggered.connect(slot)
        if shortcut:action.setShortcut(shortcut)
        return action
    def _create_actions(self):
        self.actions={
            "new":self._action("New",self.new_project,QKeySequence.StandardKey.New),"open":self._action("Open…",self.open_dialog,QKeySequence.StandardKey.Open),
            "save":self._action("Save",self.save,QKeySequence.StandardKey.Save),"save_as":self._action("Save As…",self.save_as_dialog,QKeySequence.StandardKey.SaveAs),
            "import_svg":self._action("Import SVG…",self.import_svg_dialog),"import_obj":self._action("Import OBJ…",self.import_obj_dialog),"export_map":self._action("Export Doom 3 MAP…",self.export_map_dialog),
            "undo":self.document.undo_stack.createUndoAction(self,"Undo"),"redo":self.document.undo_stack.createRedoAction(self,"Redo"),
            "frame_project":self._action("Frame All",self.frame_project,"Home"),"frame_selection":self._action("Frame Selection",self.frame_selection,"F"),
            "select_all":self._action("Select All",self.select_all,QKeySequence.StandardKey.SelectAll),"clear_selection":self._action("Clear Selection",self.clear_selection),
            "copy":self._action("Copy",self.copy_selected,QKeySequence.StandardKey.Copy),"cut":self._action("Cut",self.cut_selected,QKeySequence.StandardKey.Cut),"paste":self._action("Paste",self.paste_geometry,QKeySequence.StandardKey.Paste),
            "preferences":self._action("Preferences…",self.show_preferences),
            "maximize_viewport":self._action("Maximize Viewport",self.toggle_maximize_viewport,"Ctrl+Shift+Space"),"reset_layout":self._action("Reset Editor Layout",self.reset_editor_layout),
            "reset_camera":self._action("Reset Camera",self.reset_camera),"reset_all_views":self._action("Reset All Views",self.reset_all_views),"about":self._action("About Doom Map Designer",self.show_about),
            "show_dimensions":self._action("Show Selection Dimensions",lambda checked:self.set_show_dimensions(checked)),"show_grid":self._action("Show Grid",lambda checked:self.grid.set_visible(checked)),
            "object_mode":self._action("Object Mode",lambda:self.set_svg_edit_mode("OBJECT"),"V"),"node_mode":self._action("Node Mode",lambda:self.set_svg_edit_mode("NODE"),"N"),
            "toggle_object_node":self._action("Toggle Object / Node",self.toggle_object_node,"Tab"),
            "duplicate":self._action("Duplicate",self.duplicate_selected,"Ctrl+D"),"mirror_x":self._action("Mirror X",lambda:self.mirror_selected("X")),"mirror_y":self._action("Mirror Y",lambda:self.mirror_selected("Y")),"delete_geometry":self._action("Delete",self.delete_selected),"chamfer":self._action("Chamfer Corner",self.chamfer_selected),"radius":self._action("Corner Radius…",self.radius_selected),
            "lock_authoring":self._action("Lock Authoring",lambda:self.set_selection_locked(True)),"unlock_authoring":self._action("Unlock Authoring",lambda:self.set_selection_locked(False)),"create_location":self._action("Create Location from Selection",self.create_location_from_selection),
            "create_deck_from_selection":self._action("Create Deck from Selection…",self.create_deck_from_selection),
            "snap_connection":self._action("Snap Connection",self.snap_selected_connection),
            "preview_rebuild":self._action("Preview Affected Rebuild",self.preview_affected_rebuild),"generate_ready":self._action("Generate Ready Objects",self.generate_ready_objects),"rebuild_affected":self._action("Rebuild Affected",self.rebuild_affected),
            "create_block":self._action("Create Physical Block",self.create_physical_block),"duplicate_physical":self._action("Duplicate Physical",self.duplicate_physical_selected),"lock_physical":self._action("Lock Physical",lambda:self.set_physical_state("physical_locked",True)),"unlock_physical":self._action("Unlock Physical",lambda:self.set_physical_state("physical_locked",False)),"hide_physical":self._action("Hide Physical",lambda:self.set_physical_state("physical_hidden",True)),"show_physical":self._action("Show Physical",lambda:self.set_physical_state("physical_hidden",False)),"show_all_physical":self._action("Show All Physical",self.show_all_physical),
            "hide_3d":self._action("Hide Selected",lambda:self._set_3d_visibility("HIDE")),"isolate_3d":self._action("Isolate Selection",lambda:self._set_3d_visibility("ISOLATE")),"unhide_3d":self._action("Unhide All",lambda:self._set_3d_visibility("ALL")),
        }
        self.actions["undo"].setShortcuts([]);self.actions["redo"].setShortcuts([]);self.actions["duplicate"].setShortcuts([QKeySequence("Ctrl+D"),QKeySequence("Shift+D")]);self.snap_actions={}
        self.actions["show_dimensions"].setCheckable(True);self.actions["show_dimensions"].setChecked(True);self.actions["show_grid"].setCheckable(True);self.actions["show_grid"].setChecked(True)
        for mode in (SnapMode.GRID,):
            action=self._action(mode.value.title(),lambda checked,value=mode:self.snap.set_enabled(value,checked));action.setCheckable(True);action.setChecked(mode in self.snap.enabled);self.snap_actions[mode]=action
        self.workspace.svg_interaction_mode.currentTextChanged.connect(lambda value:self.set_svg_edit_mode(value.upper()))
    def show_box_array(self, regenerate=False):
        old_shape=getattr(self,"floor_ceiling_dialog",None)
        if old_shape is not None:old_shape.reject();old_shape.deleteLater();self.floor_ceiling_dialog=None
        old_elements=getattr(self,"structural_elements_dialog",None)
        if old_elements is not None:old_elements.reject();old_elements.deleteLater();self.structural_elements_dialog=None
        from dmd.gui.box_array_dialog import BoxArrayDialog
        from dmd.gui.generative_controller import GenerationController
        from dmd.project.box_array import BoxArray
        from dmd.core.generative.registry import GeneratorRegistry
        self.workspace_actions["3D"].trigger()
        if not hasattr(self,"generation"):
            registry=GeneratorRegistry();registry.register(BoxArray())
            self.generation=GenerationController(self.document,registry,self.grid,self.selection,
                views=tuple(view for view in self.workspace.views.values() if hasattr(view,"set_generation_preview")))
        old=getattr(self,"box_array_dialog",None)
        if old is not None:old.reject();old.deleteLater()
        dialog=BoxArrayDialog(self);self.box_array_dialog=dialog
        try:
            if regenerate:dialog.set_regeneration(self.selection.selected_ids)
        except (ValueError,KeyError) as exc:
            dialog.status.setText(str(exc));dialog.preview_button.setEnabled(False)
        self.construction.inspect(dialog)

    def generate_brush_replica(self):
        from pathlib import Path
        from dmd.project.brush_replica import generate_replica
        from dmd.persistence import DmdProjectStore
        source, _ = QFileDialog.getOpenFileName(self, "Source geometry", "", "Doom 3 MAP (*.map)")
        if not source:
            return
        try:
            project, report = generate_replica(Path(source))
            info = (f"{report['generated']} physical brushes from worldspawn and func_static. "
                    f"{len(report['rejected'])} invalid brushes omitted. "
                    f"{report['patches']} patches and {report['unsupported']} unsupported primitives excluded. "
                    f"{len(report['diagnostics'])} parser diagnostics. "
                    "No Rooms, Corridors, functional entities, models or gameplay are reconstructed. "
                    "Coordinates may be off grid. Original material names and UV matrices are recorded for reference only. "
                    "A uniform finish also covers clips and invisible faces. "
                    "Open the saved copy and use Dimensions & Position to inspect selections. "
                    "Save a separate DMD project?")
            if QMessageBox.question(self, "Brush Replica", info) != QMessageBox.StandardButton.Yes:
                return
            target, _ = QFileDialog.getSaveFileName(self, "Save replica", Path(source).stem + "-replica.dmd", "DMD (*.dmd)")
            if not target:
                return
            path = Path(target)
            if path.suffix.lower() != ".dmd" or path.exists():
                raise ValueError("Choose a new .dmd filename.")
            DmdProjectStore().save_as(project, path)
            QMessageBox.information(self, "Brush Replica", f"Open the new project with File > Open: {path}")
        except (ValueError, OSError, RuntimeError) as exc:
            self.output_panel.write(f"Brush Replica: {exc}")
            QMessageBox.warning(self, "Brush Replica",
                                "Check that the source is a readable Doom 3 Version 2 MAP with supported static brushes. "
                                "Save to a new .dmd filename in a writable folder. See Output for details.")

    def show_faces(self):
        from dmd.gui.face_dialog import FaceDialog
        self._show_structural_shaping(None,FaceDialog)

    def show_xyz(self):
        from dmd.gui.xyz_dialog import XYZDialog
        self._show_structural_shaping(None,XYZDialog)

    def show_modular(self):
        from dmd.gui.modular_dialog import ModularDialog
        from dmd.project.modular import Modular
        self._show_structural_shaping(Modular(), ModularDialog)

    def show_structural_elements(self):
        from dmd.gui.structural_elements_dialog import StructuralElementsDialog
        from dmd.project.structural_elements import StructuralElements
        self._show_structural_shaping(StructuralElements(), StructuralElementsDialog)

    def show_floor_ceiling(self):
        from dmd.project.floor_ceiling import FloorCeilingShaping
        self._show_structural_shaping(FloorCeilingShaping())

    def show_wall_thickness(self):
        from dmd.project.wall_shaping import WallThickness
        self._show_structural_shaping(WallThickness())

    def show_wall_shaping(self):
        from dmd.project.wall_shaping import WallShaping
        self._show_structural_shaping(WallShaping())

    def _show_structural_shaping(self,generator,dialog_type=None):
        from dmd.gui.floor_ceiling_dialog import FloorCeilingDialog
        from dmd.gui.generative_controller import GenerationController
        from dmd.core.generative.registry import GeneratorRegistry
        from dmd.project.box_array import BoxArray
        self.workspace_actions['3D'].trigger()
        if not hasattr(self,'generation'):
            registry=GeneratorRegistry();registry.register(BoxArray())
            if generator is not None:registry.register(generator)
            self.generation=GenerationController(self.document,registry,self.grid,self.selection,
                views=tuple(v for v in self.workspace.views.values() if hasattr(v,'set_generation_preview')))
        elif generator is not None:
            try:self.generation.session.registry.get(generator.definition.id,generator.definition.version)
            except ValueError:self.generation.session.registry.register(generator)
        for name in ('box_array_dialog','floor_ceiling_dialog','structural_elements_dialog'):
            old=getattr(self,name,None)
            if old is not None:old.reject();old.deleteLater();setattr(self,name,None)
        if dialog_type is None:
            self.floor_ceiling_dialog=FloorCeilingDialog(self,generator);self.construction.inspect(self.floor_ceiling_dialog)
        else:
            self.structural_elements_dialog=dialog_type(self);self.construction.inspect(self.structural_elements_dialog)

    def _create_menus(self):
        bar=self.menuBar();file_menu=bar.addMenu("File")
        for key in ("new","open","save","save_as"):file_menu.addAction(self.actions[key])
        self.recent_menu=file_menu.addMenu("Recent Projects");file_menu.addSeparator();import_menu=file_menu.addMenu("Import");import_menu.addAction(self.actions["import_svg"]);import_menu.addAction(self.actions["import_obj"]);export_menu=file_menu.addMenu("Export");export_menu.addAction(self.actions["export_map"])
        edit=bar.addMenu("Edit");edit.addAction(self.actions["undo"]);edit.addAction(self.actions["redo"]);edit.addSeparator();edit.addAction(self.actions["copy"]);edit.addAction(self.actions["cut"]);edit.addAction(self.actions["paste"]);edit.addAction(self.actions["duplicate"]);edit.addAction(self.actions["delete_geometry"]);edit.addSeparator();edit.addAction(self.actions["select_all"]);edit.addAction(self.actions["clear_selection"]);edit.addAction(self.actions["lock_authoring"]);edit.addAction(self.actions["unlock_authoring"]);geometry=edit.addMenu("Geometry");geometry.addAction(self.actions["mirror_x"]);geometry.addAction(self.actions["mirror_y"]);geometry.addAction(self.actions["chamfer"]);geometry.addAction(self.actions["radius"])
        edit.addAction(self.actions["toggle_object_node"]);edit.addSeparator();edit.addAction(self.actions["preferences"])
        view=bar.addMenu("View");camera_menu=view.addMenu("Camera");camera_group=QActionGroup(self);camera_group.setExclusive(True)
        for mode in SpatialView:
            action=self._action(mode.value,lambda checked=False,value=mode:self.set_camera_view(value));action.setCheckable(True);action.setChecked(mode is SpatialView.FREE);camera_group.addAction(action);camera_menu.addAction(action)
        view.addAction(self.actions["frame_selection"]);view.addAction(self.actions["frame_project"]);view.addAction(self.actions["reset_camera"]);view.addAction(self.actions["reset_all_views"]);view.addSeparator();view.addAction(self.actions["maximize_viewport"]);view.addAction(self.actions["reset_layout"]);view.addAction(self.actions["show_dimensions"]);view.addAction(self.actions["show_grid"]);view.addSeparator()
        visibility=view.addMenu("Visibility");visibility.addAction(self.actions["hide_3d"]);visibility.addAction(self.actions["isolate_3d"]);visibility.addAction(self.actions["unhide_3d"])
        panels=view.addMenu("Panels")
        for title in ("Project","Tools","Inspector","Materials","Problems","Output","History","Import Review"):panels.addAction(self.docks[title].toggleViewAction())
        labels=view.addMenu("Labels");label_group=QActionGroup(self);label_group.setExclusive(True)
        for mode in LabelMode:
            action=self._action(mode.value.replace("_"," ").title(),lambda checked=False,value=mode:self.set_label_mode(value));action.setCheckable(True);action.setChecked(mode is LabelMode.SELECTED_ONLY);label_group.addAction(action);labels.addAction(action)
        semantic_menu=edit.addMenu("Assign Semantic Type")
        for kind in ("ROOM","CORRIDOR","VERTICAL_CONNECTOR","SOLID","VOID"):
            semantic_menu.addAction(self._action(kind.title(),lambda checked=False,value=kind:self.assign_semantic_to_selection(value)))
        mode=view.addMenu("Workspace")
        for name,label in (("SVG","SVG"),("ASSEMBLY","2.5D"),("BRUSH","Brush"),("3D","3D")):mode.addAction(self._action(label,lambda checked=False,value=name:self.workspace.set_workspace(value)))
        design=bar.addMenu("Design")
        def generate_layout():
            from .draft_dialog import DraftDialog
            self.construction.activate('Design')
            self.desktop.draw()
            dialog=DraftDialog(self)
            self.construction.inspect(dialog)
            dialog.start()
        self.generate_layout_action=design.addAction("Generate Layout (Experimental)")
        self.generate_layout_action.triggered.connect(generate_layout)
        build=bar.addMenu("Build")
        def connections():
            from .connection_inspector import Connections
            self.construction.cancel()
            self.construction.activate('Design')
            dialog = Connections(self)
            self.construction.inspect(dialog)
            dialog.start()
        self.connection_action = design.addAction("Connect / Preflight…")
        self.connection_action.triggered.connect(connections)
        build.addAction(self.connection_action)
        def review_types():
            from .semantic_review import SemanticReview
            self.construction.activate('Design')
            self.construction.inspect(SemanticReview(self))
        self.type_review_action=design.addAction('Object Type…')
        self.type_review_action.triggered.connect(review_types)
        self.workspace.views['SVG'].type_review_action=self.type_review_action
        def edit_connection():
            from .edit_connection import LocalEditor
            ids=self.selection.selected_ids
            self.construction.cancel()
            from .connection_3d import SpatialEditor
            if self.construction.current=='3D':
                editor=SpatialEditor(self,ids)
            else:
                self.construction.activate('Design')
                editor=LocalEditor(self,ids)
            self.construction.inspect(editor)
            editor.start()
        self.edit_connection_action=design.addAction("Edit Connection")
        self.edit_connection_action.triggered.connect(edit_connection)
        build.addAction(self.edit_connection_action)
        self.workspace.views["3D"].edit_connection_action=self.edit_connection_action
        self.workspace.views["SVG"].edit_connection_action=self.edit_connection_action
        def guided_action(title,slot,help_text):
            action=self._action(title,slot)
            action.setToolTip(help_text)
            action.setStatusTip(help_text)
            build.addAction(action)
        guided_action("Edit Face / Anchor Copy...",self.show_faces,
                      "Move one manual plane, or copy a brush onto another face. Use Wall Shaping for built walls.")
        guided_action("Dimensions && Position...",self.show_xyz,
                      "Select manual brushes to edit XYZ, or select replica brushes to preview a local copy.")
        guided_action("Brush Replica from MAP...",self.generate_brush_replica,
                      "Create a separate DMD from static brushes. Original materials are recorded only. Patches and gameplay are excluded.")
        build.addAction(self._action("Modular Architecture...",self.show_modular));build.addAction(self._action("Structural Elements...",self.show_structural_elements));surface=build.addMenu("Surface Shaping");surface.addAction(self._action("Wall Shaping...",self.show_wall_shaping));surface.addAction(self._action("Increase Wall Thickness...",self.show_wall_thickness));surface.addAction(self._action("Floor & Ceiling Shaping...",self.show_floor_ceiling));build.addAction(self._action("Box Array...",lambda:self.show_box_array()));build.addAction(self._action("Regenerate Selected Box Array...",lambda:self.show_box_array(True)));validate_selection=build.addAction("Validate Selection");validate_selection.setObjectName("buildValidateSelection");validate_selection.triggered.connect(lambda:self._run_brush_tool("validate_selection"));validate_world=build.addAction("Validate Physical World");validate_world.setObjectName("buildValidatePhysicalWorld");validate_world.triggered.connect(lambda:self._run_brush_tool("validate_physical_world"));build.addSeparator();build.addAction(self.actions["preview_rebuild"]);build.addAction(self.actions["generate_ready"]);build.addAction(self.actions["rebuild_affected"]);repair=build.addMenu("Repair Selected");repair.addAction(self._action("Merge Selected Walls",lambda:self._run_brush_tool("merge_physical")));repair.addAction(self._action("Cleanup Wall Junctions",lambda:self._run_brush_tool("cleanup_wall_junctions")));help_menu=bar.addMenu("Help");help_menu.addAction(self.actions["about"]);self._update_recent()
    def _create_toolbar(self):
        toolbar=QToolBar("Workspaces",self);toolbar.setObjectName("workspaceToolbar");self.addToolBar(toolbar);group=QActionGroup(self);group.setExclusive(True);self.workspace_actions={}
        for index,name in enumerate(WORKSPACES):
            action=self._action("2.5D" if name=="ASSEMBLY" else name,lambda checked=False,value=name:self.workspace.set_workspace(value));action.setCheckable(True);action.setChecked(index==0);group.addAction(action);toolbar.addAction(action);self.workspace_actions[name]=action
        toolbar.addSeparator();mode_group=QActionGroup(self);mode_group.setExclusive(True)
        for key in ("object_mode","node_mode"):self.actions[key].setCheckable(True);mode_group.addAction(self.actions[key])
        self.actions["object_mode"].setChecked(True);toolbar.addWidget(QLabel("Grid "));self.grid_combo=QComboBox();self.grid_combo.addItems([str(v) for v in GRID_VALUES]);self.grid_combo.setCurrentText("16");self.grid_combo.currentTextChanged.connect(lambda value:self.grid.set_value(int(value)));toolbar.addWidget(self.grid_combo);self.snap_button=toolbar.addAction("Snap ▾");self.snap_menu=QMenu(self)
        self.snap_menu.addAction(self.snap_actions[SnapMode.GRID]);self.snap_button.setMenu(self.snap_menu)
    def _create_status(self):
        self.grid_status=QLabel("Grid 16");self.snap_status=QLabel("Snap Grid");self.coordinate_status=QLabel("X 0 Y 0 Z 0");self.engine_status=QLabel("Doom 3");self.ready_status=QLabel("Ready")
        for widget in (self.grid_status,self.snap_status,self.coordinate_status,self.engine_status):self.statusBar().addWidget(widget)
        self.statusBar().addPermanentWidget(self.ready_status)
    def eventFilter(self,watched,event):
        if event.type()!=QEvent.Type.KeyPress or not self.isActiveWindow():return super().eventFilter(watched,event)
        if event.key()==Qt.Key.Key_Escape and hasattr(self,'construction') and self.construction.cancel():
            return True
        focus=QApplication.focusWidget()
        if isinstance(focus,(QLineEdit,QTextEdit,QPlainTextEdit,QAbstractSpinBox)):return super().eventFilter(watched,event)
        key=event.key();mods=event.modifiers();ctrl=bool(mods&Qt.KeyboardModifier.ControlModifier);shift=bool(mods&Qt.KeyboardModifier.ShiftModifier)
        if ctrl and key==Qt.Key.Key_Tab:self.cycle_camera_view(-1 if shift else 1);event.accept();return True
        if key in {Qt.Key.Key_Delete,Qt.Key.Key_Backspace} and not ctrl:self.delete_selected();event.accept();return True
        if ctrl and key==Qt.Key.Key_Z:
            self.document.undo_stack.redo() if shift else self.document.undo_stack.undo();event.accept();return True
        if ctrl and key==Qt.Key.Key_Y:self.document.undo_stack.redo();event.accept();return True
        if key in {Qt.Key.Key_G,Qt.Key.Key_R,Qt.Key.Key_S,Qt.Key.Key_E,Qt.Key.Key_X,Qt.Key.Key_Y,Qt.Key.Key_Z,Qt.Key.Key_Return,Qt.Key.Key_Enter,Qt.Key.Key_Escape}:
            view=self.workspace.views.get(self.workspace.current)
            originated_in_view=view is not None and (watched is view or isinstance(watched,QWidget) and view.isAncestorOf(watched))
            if view is not None and watched is focus and not originated_in_view:
                view.keyPressEvent(event);return event.isAccepted()
        return super().eventFilter(watched,event)
    def _connect(self):
        self.document.project_changed.connect(self._project_changed);self.document.content_changed.connect(self._content_changed);self.document.title_changed.connect(self.setWindowTitle);self.document.output.connect(self.output_panel.write);self.document.recovery_found.connect(self._offer_recovery);self.grid.changed.connect(lambda value:self.grid_status.setText(f"Grid {value}{' — Fine Grid' if value<=4 else ''}"));self.snap.changed.connect(self._snap_changed);self.selection.changed.connect(lambda _ids:(self._update_workspace_status(),self._sync_transform_panels(),self._sync_brush_operation_ui()));self.workspace.changed.connect(self._workspace_changed);self.problems.diagnostic_activated.connect(lambda object_id:self.selection.select(object_id) if object_id else None);self.material_browser.game_path_requested.connect(self._set_game_path);self.material_browser.scan_completed.connect(self._material_scan_completed);self.workspace.commit_button.clicked.connect(self.commit_current_proposal);self.workspace.assembly_mode.currentTextChanged.connect(lambda value:self.preview_affected_rebuild() if value=="Brush Proposal" else None);self.workspace.extrusion_panel.workspace_requested.connect(lambda name:self.workspace_actions[name].trigger());self.tools_panel.brush_action_requested.connect(self._run_brush_tool);self.tools_panel.technical_quick_create_requested.connect(self._place_technical_in_selection);self.workspace.brush_view_action_requested.connect(self._run_brush_tool);self.workspace.views["BRUSH"].interaction_status.connect(self._brush_modal_status);self.workspace.views["BRUSH"].candidate_accept_requested.connect(lambda:self._run_brush_tool("svg_candidate_accept"));self.workspace.views["BRUSH"].candidate_cancel_requested.connect(lambda:self._run_brush_tool("svg_candidate_clear"));self.workspace.views["BRUSH"].candidate_moved.connect(self._svg_candidate_moved)
        self.tools_panel.svg_action_requested.connect(self._run_svg_tool);self.tools_panel.svg_radius_requested.connect(self._begin_svg_radius);self.tools_panel.svg_create_requested.connect(lambda kind,shape:self.create_semantic_shape(kind,PrimitiveShape(shape)));self.tools_panel.svg_regular_polygon_requested.connect(lambda sides:self.create_semantic_shape("REFERENCE",PrimitiveShape.POLYGON,sides));self.tools_panel.semantic_assign_requested.connect(self.assign_semantic_to_selection);self.tools_panel.deck_action_requested.connect(self._run_deck_action);self.tools_panel.deck_selected.connect(self._select_active_deck);self.workspace.views["SVG"].primitive_dropped.connect(lambda kind,shape,sides,x,y:self.create_semantic_shape_at(kind,shape,x,y,sides or None));self.workspace.views["SVG"].semantic_dropped.connect(self.assign_semantic_to_object);self.workspace.extrusion_panel.operation_log.connect(self.output_panel.write);self.selection.component_changed.connect(lambda _component:self._sync_brush_operation_ui())
        self.tools_panel.svg_transform.transform_requested.connect(self._numeric_svg_transform);self.tools_panel.brush_transform.transform_requested.connect(self._numeric_brush_transform)
        self.tools_panel.svg_transform.transform_preview_requested.connect(self._preview_numeric_svg_transform);self.tools_panel.brush_transform.transform_preview_requested.connect(self._preview_numeric_brush_transform)
        self.tools_panel.mesh_action_requested.connect(self._run_mesh_tool);self.tools_panel.mesh_transform.transform_requested.connect(self._numeric_mesh_transform);self.tools_panel.mesh_transform.transform_preview_requested.connect(self._preview_numeric_mesh_transform)
        self.material_browser.material_requested.connect(self.assign_material_to_selection)
        for view in self.workspace.views.values():
            if hasattr(view,"coordinates_changed"):view.coordinates_changed.connect(lambda x,y,z:self.coordinate_status.setText(f"X {x:.1f} Y {y:.1f} Z {z:.1f}"))
            if hasattr(view,"selection_requested"):view.selection_requested.connect(lambda object_id,additive=False:self.selection.select(object_id,additive=additive))
            if hasattr(view,"interaction_status"):view.interaction_status.connect(self.ready_status.setText)
            if hasattr(view,"delete_requested"):view.delete_requested.connect(self.delete_selected)
            if hasattr(view,"duplicate_requested"):view.duplicate_requested.connect(self.duplicate_selected)
            if hasattr(view,"pair_requested"):
                view.pair_requested.connect(self.room_pair)
                view.face_mode_requested.connect(lambda:self.workspace.spatial_selection.setCurrentText("Face"))
            if hasattr(view,"copy_requested"):view.copy_requested.connect(self.copy_selected)
            if hasattr(view,"cut_requested"):view.cut_requested.connect(self.cut_selected)
            if hasattr(view,"paste_requested"):view.paste_requested.connect(self.paste_geometry)
            if hasattr(view,"technical_place_requested"):view.technical_place_requested.connect(self._place_technical)
            if hasattr(view,"transform_requested"):view.transform_requested.connect(self._transform_3d_selection)
            if hasattr(view,"transform_preview_changed"):view.transform_preview_changed.connect(self._preview_3d_transform)
            if hasattr(view,"visibility_requested"):view.visibility_requested.connect(self._set_3d_visibility)
        self._snap_changed()
    def _workspace_changed(self,name):self._update_workspace_status();self._sync_transform_panels()
    def _snap_changed(self):
        enabled=SnapMode.GRID in self.snap.enabled;self.snap_status.setText("Snap Grid" if enabled else "Snap Off");self.workspace.views["SVG"].viewport().update();self.workspace.views["3D"].set_grid_snap_enabled(enabled)
    def _project_changed(self,project):
        self._visportal_proposal=None;self._visportal_opening=None;self.workspace.views["BRUSH"].set_visportal_proposal(None)
        self._geometry_clipboard=None;self._light_proposal=None;self._validation_report=None;self._svg_brush_candidate=None;self._svg_brush_proposal=None;self.visibility.clear();self.selection.clear();self.project_panel.set_project(project);self.inspector.set_project(project);self.import_review.set_project(project);local={"base_path":self.preferences.game_base(),"mod":self.preferences.game_mod(),"mod_base":self.preferences.game_mod_base()};self.material_browser.set_project(project,self.preferences.game_root(),local);self.workspace.set_project(project);self.workspace.views["BRUSH"].set_svg_candidate(None);self.tools_panel.set_decks(project);self._refresh_diagnostics();self._update_workspace_status();self._sync_brush_operation_ui();self._update_recent()
    def _content_changed(self):
        project=self.document.project
        if project:
            stale=self._validation_report is not None and self._validation_report.stale(project)
            self.project_panel.set_project(project);self.inspector.set_project(project);self.import_review.set_project(project);self.workspace.set_project(project,regenerate_proposal=False);self.tools_panel.set_decks(project);self._refresh_diagnostics();self._update_workspace_status();self._sync_transform_panels();self._sync_brush_operation_ui()
            if stale:self.ready_status.setText("Validation stale · Build → Validate again")
    def _refresh_diagnostics(self):
        project=self.document.project
        if not project:self.problems.set_diagnostics([]);return
        diagnostics=list(AuthoringReadinessService().project_diagnostics(project));scene=self.workspace.views["ASSEMBLY"].preview_scene
        if scene:diagnostics.extend(item for item in scene.diagnostics if item not in diagnostics)
        objects={obj.id:obj for obj in project.semantic_world.objects};values=[{"severity":item.severity,"object":objects[item.object_id].name,"object_id":item.object_id,"message":item.message} for item in diagnostics if item.object_id in objects]
        for mesh in project.imported_meshes:
            source=next((value for value in project.sources if value.id==mesh.source_id),None)
            if source and not source.is_available(project.document_path):values.append({"severity":"WARNING","object":mesh.name,"object_id":mesh.id,"message":f"OBJ source missing: {source.path} · embedded source geometry remains available · Relink is not implemented in OBJ V1"})
        for mesh in project.imported_meshes:
            has_uv=any(len(face.corners)>=3 and all(corner[1] is not None and 0<=corner[1]<len(mesh.mesh.uvs) for corner in face.corners) for face in mesh.mesh.faces)
            if mesh.material_override and not has_uv:values.append({"severity":"WARNING","object":mesh.name,"object_id":mesh.id,"message":"OBJ material assigned, but the imported mesh has no usable UV coordinates · Solid fallback shown · DMD did not invent UVs"})
        for relation in project.semantic_world.relationships:
            if relation.get("contract")!="SVG_AUTHORING_V2" or relation.get("relationship")=="EXACT":continue
            source=objects.get(relation.get("source_id"));target=objects.get(relation.get("target_id"));gap=relation.get("gap_mm");message=f"{relation.get('relationship')} — {source.name if source else '?'} ↔ {target.name if target else '?'}"+(f" · gap {gap:g} mm · Snap Connection required" if gap is not None else " · physical scale required")
            values.append({"severity":"WARNING","object":source.name if source else "Connection","object_id":source.id if source else None,"message":message})
        # An unconfigured game profile cannot prove a reference missing; only
        # report unresolved names after at least one material source was scanned.
        registry=self.material_browser.registry if self.material_browser.registry.report.files_scanned else None
        values.extend(MaterialValidator().validate_project(project,registry))
        values.extend(self._material_problems)
        self.problems.set_diagnostics(values)
    def _material_scan_completed(self,report):
        self.workspace.views["BRUSH"].set_material_registry(self.material_browser.registry);self.workspace.views["3D"].set_material_registry(self.material_browser.registry)
        stats=self.material_browser.registry.vfs.stats();self.output_panel.write(f"VFS material scan · {report.materials_indexed} materials · {stats['mounted_pk4']} PK4 · {report.files_scanned} declarations · {report.elapsed_ms:.1f} ms")
        self._material_problems=[]
        for item in report.diagnostics:
            self.output_panel.write(f"VFS {item.severity} · {item.code} · {item.source or 'game profile'} · {item.message}")
            if item.severity=="ERROR":self._material_problems.append({"severity":item.severity,"object":"Game Assets","object_id":None,"message":f"{item.code}: {item.message}"})
        if self.document.project:self._refresh_diagnostics()

    def assign_material_to_selection(self,material):
        selected=tuple(self.selection.selected_ids);mesh_ids={value.id for value in self.document.project.imported_meshes};selected_meshes=tuple(value for value in selected if value in mesh_ids)
        if selected_meshes and len(selected_meshes)==len(selected):
            meshes=[value for value in self.document.project.imported_meshes if value.id in selected_meshes]
            if all(value.material_override==material for value in meshes):self.output_panel.write(f"Imported Mesh material already set to {material}");return
            self.document.push(AssignImportedMeshMaterialCommand(self.document.project,selected_meshes,material,self.document.notify_content_changed));self.output_panel.write(f"Assigned {material} to {len(selected_meshes)} Imported Mesh(es) · imported UVs preserved · one Undo step");return
        components=tuple(value for value in self.selection.selected_components if value.component_type=="FACE")
        if components:
            targets=tuple((value.brush_id,value.topology_index) for value in components);self.document.push(AssignMaterialCommand(self.document.project,targets,material,self.document.notify_content_changed));self.output_panel.write(f"Assigned {material} to {len(targets)} selected Face(s) · one Undo step");return
        ids=tuple(self._selected_physical_brush_ids())
        if not ids:self.output_panel.write("Material assignment requires a Brush selection");return
        self.document.push(AssignMaterialToBrushCommand(self.document.project,ids,material,self.document.notify_content_changed));self.output_panel.write(f"Assigned {material} to {len(ids)} Brush(es)")
    def _update_workspace_status(self):
        project=self.document.project
        if not project:self.ready_status.setText("Ready");return
        if self.workspace.current=="3D":
            view=self.workspace.views["3D"]
            self.ready_status.setText(f"3D | {view.view_mode.value} | Grid {self.grid.value} | {len(self.selection.selected_ids)} Selected")
            return
        if self.workspace.current=="BRUSH":
            mode=self.workspace.brush_mode.currentText();selected=self.selection.primary_id or "No Selection";safe="Safe";self.ready_status.setText(f"BRUSH | {mode.title()} | Grid {self.grid.value} | Snap Grid | {len(project.physical_world.brushes())} Brushes | {selected} | {safe}");return
        scene=self.workspace.views["ASSEMBLY"].preview_scene
        if self.workspace.current=="ASSEMBLY" and scene:self.ready_status.setText(f"ASSEMBLY | {len(scene.deck_ids)} Decks | {scene.ready_count} Ready | {scene.blocked_count} Blocked")
        else:
            unresolved=sum(not AuthoringReadinessService().evaluate(project,obj).ready for obj in project.semantic_world.objects);object_id=self.selection.primary_id;semantic=next((obj for obj in project.semantic_world.objects if obj.id==object_id),None);selected=semantic.deck_id if semantic else "No Deck";mode=self.workspace.views["SVG"].edit_mode.value;detail=f"{len(self.workspace.views['SVG'].selected_vertices)} vertices" if mode=="NODE" else semantic.name if semantic else f"{len(project.semantic_world.objects)} Objects";self.ready_status.setText(f"SVG | {mode.title()} | Grid {self.grid.value} | Snap Grid | {selected} | {detail} | {unresolved} Unresolved")
    def set_svg_edit_mode(self,mode):
        mode=VectorEditMode(mode);self.workspace.views["SVG"].set_edit_mode(mode);combo=self.workspace.svg_interaction_mode
        if combo.currentText().upper()!=mode.value:combo.blockSignals(True);combo.setCurrentText(mode.value.title());combo.blockSignals(False)
        self.actions["object_mode" if mode is VectorEditMode.OBJECT else "node_mode"].setChecked(True);self._update_workspace_status()
    def toggle_object_node(self):
        if self.workspace.current=="BRUSH":self.workspace.toggle_object_node()
        else:self.set_svg_edit_mode("NODE" if self.workspace.views["SVG"].edit_mode is VectorEditMode.OBJECT else "OBJECT")
    def select_all(self):
        view=self.workspace.views[self.workspace.current]
        if hasattr(view,"select_all"):view.select_all()
    def clear_selection(self):self.selection.clear();self.workspace.views["SVG"].reset_pick_cycle()
    def _active_deck(self):
        project=self.document.project;service=DeckAuthoringService();active=service.active_id(project)
        if active and service.editable(project,active):return active
        if active:return service.ensure_active_editable(project)
        return None

    def _select_active_deck(self,deck_id):
        if not deck_id:return
        project=self.document.project
        if any(deck.id==deck_id for deck in project.decks):project.editor_state["active_deck_id"]=deck_id;self.tools_panel.set_decks(project);self.workspace.views["SVG"].viewport().update()

    def _run_deck_action(self,key):
        project=self.document.project;deck_id=str(self.tools_panel.deck_current.currentData() or "");ids=tuple(value for value in self.selection.selected_ids if any(obj.id==value for obj in project.semantic_world.objects))
        try:
            if key=="create":command=create_deck_command(project,ids,self.document.notify_content_changed)
            elif key=="assign":command=assign_deck_command(project,ids,deck_id,self.document.notify_content_changed)
            elif key=="remove":command=remove_from_deck_command(project,ids,self.document.notify_content_changed)
            elif key=="rename":command=rename_deck_command(project,deck_id,self.tools_panel.deck_name.text(),self.document.notify_content_changed)
            elif key in {"up","down"}:command=reorder_deck_command(project,deck_id,-1 if key=="up" else 1,self.document.notify_content_changed)
            elif key=="focus":project.editor_state["svg_focus_deck_id"]=deck_id;self.workspace.views["SVG"].set_project(project);self.output_panel.write(f"SVG Deck focus · {deck_id}");return
            elif key=="show_all":project.editor_state.pop("svg_focus_deck_id",None);self.workspace.views["SVG"].set_project(project);self.output_panel.write("SVG Deck focus · all Decks");return
            else:return
            self.document.push(command);self.output_panel.write(f"Deck organization · {command.text()} · one Undo step")
        except (ValueError,StopIteration) as error:self.output_panel.write(f"Deck organization blocked · {error}")
    def create_semantic_shape(self,kind,primitive=PrimitiveShape.RECTANGLE,sides=None):
        view=self.workspace.views["SVG"];spacing=self.grid.value;shape=PrimitiveShape(primitive);index=len(self.document.project.semantic_world.objects);width,height=PRIMITIVE_PRESET_SIZE[shape];origin=((index%8)*spacing*10,(index//8)*spacing*10);return view.create_shape("REFERENCE",self._active_deck(),origin,(origin[0]+width,origin[1]+height),self.document,shape,sides)
    def create_semantic_shape_at(self,kind,shape,x,y,sides=None):
        spacing=self.grid.value;primitive=PrimitiveShape(shape);width,height=PRIMITIVE_PRESET_SIZE[primitive];center=(round(x/spacing)*spacing,round(y/spacing)*spacing);origin=(center[0]-width/2,center[1]-height/2);created=self.workspace.views["SVG"].create_shape("REFERENCE",self._active_deck(),origin,(origin[0]+width,origin[1]+height),self.document,primitive,sides or None);self.output_panel.write(f"SVG drop success · Reference {shape.replace('_',' ').title()} · center {center[0]:g},{center[1]:g} · size {width:g}×{height:g}");return created
    def _run_svg_tool(self,key):
        if key in self.actions:self.actions[key].trigger();return
        if key=="begin_polyline":self.workspace.views["SVG"].begin_polyline();return
        view=self.workspace.views["SVG"];ids=tuple(self.selection.selected_ids)
        if not ids:return
        if key=="toggle_authoring_lock":
            locked=all(effective_authoring_locked(self.document.project,self.document.project.semantic_world.get(value)) for value in ids);self.set_selection_locked(not locked);return
        if key=="approve_curve_approximation":
            curve_ids=tuple(value for value in ids if self.document.project.semantic_world.get(value).properties.get("curve_segments"))
            try:self.document.push(SetCurveApproximationCommand(self.document.project,curve_ids,"STANDARD",self.document.notify_content_changed));self.output_panel.write(f"Curve approximation approved · STANDARD · {len(curve_ids)} object(s) · max chord error 4 DU")
            except ValueError as error:self.output_panel.write(f"Curve approximation blocked · {error}")
            return
        self.document.begin_macro(("Rotate" if key=="rotate_15" else "Scale")+f" {len(ids)} SVG Object(s)") if len(ids)>1 else None
        try:
            for object_id in ids:
                if key=="rotate_15":view.rotate_object(object_id,15,self.document)
                elif key=="scale_up":view.scale_object(object_id,1.1,1.1,self.document)
                elif key=="scale_down":view.scale_object(object_id,.9,.9,self.document)
        finally:
            if len(ids)>1:self.document.end_macro()
    def assign_semantic_to_selection(self,kind):
        from dmd.gui.commands import push_compound_property
        ids=tuple(self.selection.selected_ids)
        if not ids:return
        groups=[];service=PhysicalEditingService()
        for value in ids:
            try:obj,_index=service.find(self.document.project,value)
            except ValueError:obj=next((item for item in self.document.project.physical_world.objects if item.id==value),None)
            if obj and obj.id not in groups:groups.append(obj.id)
        if groups:
            try:self.document.push(AssignSemanticToPhysicalCommand(self.document.project,groups,kind,self.document.notify_content_changed));self.selection.set_selection(tuple(groups));self.output_panel.write(f"Physical semantic assignment · {len(groups)} group(s) → {kind} · one Undo step")
            except ValueError as error:self.output_panel.write(f"Semantic assignment blocked · {error}")
            return
        push_compound_property(self.document,self.document.project,ids,"kind",kind,self.document.notify_content_changed)
    def assign_semantic_to_object(self,kind,object_id):
        self.selection.select(object_id);self.assign_semantic_to_selection(kind);self.output_panel.write(f"Semantic assignment · {object_id} → {kind}")
    def _selection_payload(self):
        ids=set(self.selection.selected_ids);semantic=[deepcopy(obj) for obj in self.document.project.semantic_world.objects if obj.id in ids];physical=[];service=PhysicalEditingService();owners=set()
        for value in ids:
            owner=next((obj for obj in self.document.project.physical_world.objects if obj.id==value),None)
            if owner is not None and owner.id not in owners:physical.append(deepcopy(owner));owners.add(owner.id);continue
            try:
                owner,index=service.find(self.document.project,value)
                if owner.id not in owners:
                    item=deepcopy(owner);item.brushes=(deepcopy(owner.brushes[index]),);item.properties=deepcopy(owner.properties);item.properties["brush_ids"]=[value];physical.append(item)
            except ValueError:pass
        return {"semantic":semantic,"physical":physical}
    def _can_copy_physical(self, objects):
        if any(o.properties.get("room_pair_edit") for o in objects):
            message = "Connected geometry cannot be copied independently. Place a new room with Build instead."
            self.statusBar().showMessage(message, 6000)
            self.output_panel.write(message)
            return False
        return True

    def copy_selected(self):
        payload=self._selection_payload()
        if not self._can_copy_physical(payload["physical"]):return
        if payload["semantic"] or payload["physical"]:self._geometry_clipboard=payload;self.output_panel.write(f"Copied {len(payload['semantic'])+len(payload['physical'])} object(s)");return payload
    def cut_selected(self):
        if self.copy_selected() is not None:self.delete_selected();self.output_panel.write("Cut selection · Paste preserves an independent snapshot")
    def paste_geometry(self):
        if not self._geometry_clipboard:self.output_panel.write("Paste ignored · geometry clipboard is empty");return
        if not self._can_copy_physical(self._geometry_clipboard.get("physical",())):return
        command=PasteGeometryCommand(self.document.project,self._geometry_clipboard,(self.grid.value,self.grid.value,0),self.document.notify_content_changed);self.document.push(command);self.selection.set_selection(command.selected_ids);self.output_panel.write(f"Pasted {len(command.selected_ids)} object(s)");return command
    def room_pair(self,operation):
        from .room_pair_dialog import RoomPairDialog
        if self.construction.active:
            self.statusBar().showMessage("Finish or cancel the current tool first.",5000)
            return
        dialog=RoomPairDialog(self,operation)
        self.construction.inspect(dialog)
        dialog.preview()

    def duplicate_selected(self):
        mesh=next((value for value in self.document.project.imported_meshes if value.id==self.selection.primary_id),None)
        if mesh:
            command=DuplicateImportedMeshCommand(self.document.project,mesh.id,(self.grid.value,self.grid.value,0),self.document.notify_content_changed);self.document.push(command);self.selection.select(command.created.id);return command.created
        payload=self._selection_payload()
        if not self._can_copy_physical(payload["physical"]):return
        if not payload["semantic"] and not payload["physical"]:return
        command=PasteGeometryCommand(self.document.project,payload,(self.grid.value,self.grid.value,0),self.document.notify_content_changed);command.setText("Duplicate Selection");self.document.push(command);self.selection.set_selection(command.selected_ids);self.output_panel.write(f"Duplicated {len(command.selected_ids)} object(s) · drag selection to position");return command.semantic[0] if len(command.semantic)==1 and not command.physical else command.physical[0] if len(command.physical)==1 and not command.semantic else command
    def mirror_selected(self,axis):
        for object_id in self.selection.selected_ids:self.workspace.views["SVG"].mirror_object(object_id,axis,self.document)
    def delete_selected(self):
        svg_view=self.workspace.views["SVG"]
        if self.workspace.current=="SVG" and svg_view.edit_mode is VectorEditMode.NODE:
            svg_view.delete_selected_vertices(self.document);return
        from dmd.gui.commands.vector_commands import CreateBrushAuthoredPathCommand,DeleteBrushAuthoredPathsCommand
        mesh_ids={item.id for item in self.document.project.imported_meshes};selected_meshes=tuple(value for value in self.selection.selected_ids if value in mesh_ids)
        if selected_meshes:self.document.push(DeleteImportedMeshesCommand(self.document.project,selected_meshes,self.document.notify_content_changed));self.selection.clear();return
        path_ids={item["id"] for item in self.document.project.extensions.get(CreateBrushAuthoredPathCommand.EXTENSION,{}).get("items",())}
        selected_paths=tuple(value for value in self.selection.selected_ids if value in path_ids)
        if selected_paths:
            remaining=tuple(value for value in self.selection.selected_ids if value not in path_ids)
            if remaining:self.document.begin_macro("Delete Selection")
            try:
                self.document.push(DeleteBrushAuthoredPathsCommand(self.document.project,selected_paths,self.document.notify_content_changed))
                self.selection.set_selection(remaining)
                if remaining:self.delete_selected()
            finally:
                if remaining:self.document.end_macro()
            return
        technical_ids={item.get("id") for item in self.document.project.physical_world.extensions.get("org.doom-map-designer.technical-entities-v1",())}
        selected_technical=tuple(value for value in self.selection.selected_ids if value in technical_ids)
        if selected_technical:
            for entity_id in selected_technical:
                entity=next(item for item in self.document.project.physical_world.extensions["org.doom-map-designer.technical-entities-v1"] if item.get("id")==entity_id)
                self.document.push(DeleteVisportalTechnicalCommand(self.document.project,entity_id,self.document.notify_content_changed) if entity.get("kind")=="VISPORTAL" else DeleteTechnicalEntitiesCommand(self.document.project,(entity_id,),self.document.notify_content_changed))
            self.selection.clear();return
        physical_ids={obj.id for obj in self.document.project.physical_world.objects};physical_ids.update(ref.id for ref in PhysicalEditingService().refs(self.document.project))
        if self.workspace.current in {"BRUSH","3D"} or any(value in physical_ids for value in self.selection.selected_ids):
            groups=tuple(dict.fromkeys(obj.id for value in self.selection.selected_ids for obj in self.document.project.physical_world.objects if value in {obj.id,obj.semantic_object_id}))
            if groups:self.document.push(DeletePhysicalGroupsCommand(self.document.project,groups,self.document.notify_content_changed));self.selection.clear();return
            ids=tuple(self._selected_physical_brush_ids());self.document.begin_macro(f"Delete {len(ids)} Physical Brush(es)") if len(ids)>1 else None
            try:
                for brush_id in ids:self.document.push(DeletePhysicalBrushCommand(self.document.project,brush_id,self.document.notify_content_changed))
            except ValueError as error:self.output_panel.write(f"Physical delete blocked · {error} · unlock the individual component first")
            finally:
                if len(ids)>1:self.document.end_macro()
            self.selection.clear();return
        ids=tuple(value for value in self.selection.selected_ids if any(obj.id==value for obj in self.document.project.semantic_world.objects))
        if ids:
            command=DeleteSemanticShapesCommand(self.document.project,ids,self.document.notify_content_changed);self.document.push(command);self.selection.clear()
            # Reconcile synchronously after Qt selection signals settle. This
            # guarantees deleted polygons, labels, nodes, and transform handles
            # cannot survive as stale QGraphicsItems in the SVG viewport.
            svg_view.set_project(self.document.project);svg_view.viewport().update()
    def set_selection_locked(self,locked):
        ids=self.selection.selected_ids
        if ids:self.document.push(SetAuthoringLockCommand(self.document.project,ids,locked,self.document.notify_content_changed))
    def snap_selected_connection(self):
        ids=self.selection.selected_ids
        if len(ids)!=2:self.output_panel.write("Snap Connection requires exactly two selected semantic objects");return
        moving,fixed=ids[0],ids[1]
        try:command=SnapConnectionCommand(self.document.project,moving,fixed,self.document.notify_content_changed)
        except ValueError:
            command=SnapConnectionCommand(self.document.project,fixed,moving,self.document.notify_content_changed)
        self.document.push(command);self.output_panel.write(f"Snap Connection · previous gap {command.gap_mm:g} mm · EXACT_SHARED_SEGMENT · OpeningCandidate created")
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
            obj=next((item for item in self.document.project.physical_world.objects if item.id==value or item.semantic_object_id==value),None)
            if obj:result.extend(service.brush_ids(obj))
        return tuple(dict.fromkeys(result))
    def _semantic_selection(self):
        selected=set(self.selection.selected_ids);return tuple(obj for obj in self.document.project.semantic_world.objects if obj.id in selected)
    def _physical_selection_bounds(self):
        service=PhysicalEditingService();solid=PlaneSolidService();vertices=[]
        for brush_id in self._selected_physical_brush_ids():
            obj,index=service.find(self.document.project,brush_id);report=solid.analyze(obj.brushes[index])
            if report.metrics is not None:vertices.extend(report.metrics.vertices)
        if not vertices:return None
        return (min(p[0] for p in vertices),min(p[1] for p in vertices),min(p[2] for p in vertices),max(p[0] for p in vertices),max(p[1] for p in vertices),max(p[2] for p in vertices))
    def _sync_transform_panels(self):
        if not getattr(self.document,"project",None) or not hasattr(self,"tools_panel"):return
        semantic=self._semantic_selection();svg_values={}
        if semantic:
            x1=min(min(p[0] for p in obj.footprint) for obj in semantic);y1=min(min(p[1] for p in obj.footprint) for obj in semantic);x2=max(max(p[0] for p in obj.footprint) for obj in semantic);y2=max(max(p[1] for p in obj.footprint) for obj in semantic)
            svg_values={"POSITION:X":(x1+x2)/2,"POSITION:Y":(y1+y2)/2}
            if len(semantic)==1:
                obj=semantic[0];svg_values.update({"ROTATION:Z":normalize_degrees(obj.properties.get("rotation_degrees",0)),"SCALE:X":scale_factor_to_delta(obj.properties.get("scale_x",1)),"SCALE:Y":scale_factor_to_delta(obj.properties.get("scale_y",1))})
            else:svg_values.update({"ROTATION:Z":0,"SCALE:X":0,"SCALE:Y":0})
        self.tools_panel.svg_transform.set_available(bool(semantic));self.tools_panel.svg_transform.set_values(svg_values,mixed=("ROTATION:Z","SCALE:X","SCALE:Y") if len(semantic)>1 else ())
        bounds=self._physical_selection_bounds();brush_values={}
        if bounds:brush_values={"POSITION:X":(bounds[0]+bounds[3])/2,"POSITION:Y":(bounds[1]+bounds[4])/2,"POSITION:Z":(bounds[2]+bounds[5])/2,"ROTATION:Z":0,"SCALE:X":0,"SCALE:Y":0,"SCALE:Z":0}
        self.tools_panel.brush_transform.set_available(bounds is not None);self.tools_panel.brush_transform.set_values(brush_values)
        raw=tuple(self.selection.selected_ids);meshes=[mesh for mesh in self.document.project.imported_meshes if mesh.id in raw];mesh=meshes[0] if len(meshes)==1 and len(raw)==1 else None;mesh_bounds=None;source_state=""
        orientation=self.workspace.spatial_orientation;local_available=mesh is not None
        orientation.setEnabled(local_available);orientation.setToolTip("World / Local axes for Imported Meshes" if local_available else "Brushes and Technical Entities use world axes")
        if not local_available:orientation.setCurrentText("World")
        if mesh:
            vertices=self.workspace.views["3D"]._mesh_world_vertices(mesh)
            if vertices:mesh_bounds=tuple(min(point[index] for point in vertices) for index in range(3))+tuple(max(point[index] for point in vertices) for index in range(3))
            source=next((value for value in self.document.project.sources if value.id==mesh.source_id),None);availability="Available" if source and source.is_available(self.document.project.document_path) else "Missing Source · embedded geometry retained";source_state=f"{source.path if source else '—'}\n{availability}"
        self.tools_panel.set_3d_mesh_context(mesh,mesh_bounds,source_state)

    def _selected_mesh(self):
        ids=tuple(self.selection.selected_ids)
        return next((mesh for mesh in self.document.project.imported_meshes if len(ids)==1 and mesh.id==ids[0]),None)
    def _run_mesh_tool(self,key):
        mesh=self._selected_mesh();view=self.workspace.views["3D"]
        if key in {"mesh_unhide_all"}:self._set_3d_visibility("ALL");return
        if mesh is None:return
        if key=="mesh_move":view.begin_transform("MOVE")
        elif key=="mesh_rotate":view.begin_transform("ROTATE")
        elif key=="mesh_scale":view.begin_transform("SCALE")
        elif key=="mesh_duplicate":self.duplicate_selected()
        elif key=="mesh_reset":
            if mesh.transform==Transform3D():self.ready_status.setText("Imported Mesh transform is already reset")
            else:self.document.push(SetImportedMeshTransformCommand(self.document.project,mesh.id,Transform3D(),self.document.notify_content_changed,"Reset Imported Mesh Transform"))
        elif key=="mesh_frame":view.frame_selection()
        elif key=="mesh_hide":self._set_3d_visibility("HIDE")
        elif key=="mesh_isolate":self._set_3d_visibility("ISOLATE")
    def _numeric_mesh_transform(self,operation,axis,value):
        mesh=self._selected_mesh()
        if mesh is None:return
        index={"X":0,"Y":1,"Z":2}[axis];position=list(mesh.transform.position);rotation=list(mesh.transform.rotation);scale=list(mesh.transform.scale)
        if operation=="POSITION":position[index]=value
        elif operation=="ROTATION":rotation[index]=value
        elif operation=="SCALE":scale[index]=scale_delta_to_factor(value)
        transform=Transform3D(tuple(position),tuple(rotation),tuple(scale));self.workspace.views["3D"]._modal_transform=None
        if transform==mesh.transform:return
        try:self.document.push(SetImportedMeshTransformCommand(self.document.project,mesh.id,transform,self.document.notify_content_changed,"Set Imported Mesh Transform"))
        except ValueError as error:self.output_panel.write(f"Imported Mesh transform blocked · {error}");self._sync_transform_panels()
    def _preview_numeric_mesh_transform(self,operation,axis,value):
        mesh=self._selected_mesh()
        if mesh is None:return
        index={"X":0,"Y":1,"Z":2}[axis];values=[0.0,0.0,0.0]
        if operation=="POSITION":modal_operation="MOVE";values[index]=value-mesh.transform.position[index]
        elif operation=="ROTATION":modal_operation="ROTATE";values[index]=value-mesh.transform.rotation[index]
        else:modal_operation="SCALE";values=[1.0,1.0,1.0];values[index]=scale_delta_to_factor(value)/mesh.transform.scale[index]
        view=self.workspace.views["3D"];view._modal_transform={"operation":modal_operation,"axis":axis,"start":None,"values":tuple(values),"gesture_id":"numeric-preview"};view.update()
    def _preview_3d_transform(self,operation,ids,values):
        mesh=self._selected_mesh()
        if not operation or mesh is None or mesh.id not in ids:self._sync_transform_panels();return
        preview=self.workspace.views["3D"]._preview_mesh_transform(mesh,values);self.tools_panel.set_3d_mesh_transform_preview(preview)
    def _selected_visportal_opening(self):
        project=self.document.project;raw=set(self.selection.selected_ids)
        explicit=[item for item in project.physical_world.openings if item.get("id") in raw]
        if explicit:return explicit[0] if len(explicit)==1 and len(raw)==1 else None
        if len(raw)!=2:return None
        owners={obj.id:obj for obj in project.physical_world.objects};resolved=set()
        for object_id in raw:
            owner=owners.get(object_id)
            if owner is None:
                try:owner,_=PhysicalEditingService().find(project,object_id)
                except ValueError:pass
            resolved.add(owner.semantic_object_id if owner and owner.semantic_object_id else object_id)
        openings=[item for item in project.physical_world.openings if {item.get("source_semantic_id"),item.get("target_semantic_id")}==resolved]
        return openings[0] if len(openings)==1 else None
    def _sync_brush_operation_ui(self):
        if not hasattr(self,"tools_panel") or not getattr(self.document,"project",None):return
        project=self.document.project;raw=tuple(self.selection.selected_ids);brush_ids=self._selected_physical_brush_ids();groups=[obj for obj in project.physical_world.objects if obj.id in raw];component=self.selection.selected_component;locked=any(obj.properties.get("physical_locked") for obj in project.physical_world.objects if obj.id in raw or any(value in brush_ids for value in PhysicalEditingService().brush_ids(obj)))
        transform_ok=bool(brush_ids) and not locked;self.tools_panel.brush_transform.set_available(transform_ok)
        if locked:transform_reason="Selection is locked. Unlock it from Inspector or the context menu."
        elif len(groups)==1 and len(groups[0].brushes)>1:transform_reason=f"{len(groups[0].brushes)} {'generated' if groups[0].semantic_object_id else 'manual'} brushes selected as one group."
        elif brush_ids:transform_reason=f"{len(brush_ids)} compatible brush{'es' if len(brush_ids)!=1 else ''} selected."
        else:transform_reason="Select a single brush or physical group."
        self.tools_panel.brush_transform_reason.setText(transform_reason)
        faces=tuple(value for value in self.selection.selected_components if value.component_type=="FACE");face_ok=bool(faces and not locked);single_face_ok=len(faces)==1 and not locked;one_ok=len(brush_ids)==1 and not locked;two_ok=len(brush_ids)==2 and not locked
        service=PhysicalEditingService();mapping_targets=[]
        if brush_ids and not locked:
            if faces:
                mapping_targets=[(value.brush_id,value.topology_index) for value in faces]
            else:
                for brush_id in brush_ids:
                    obj,index=service.find(project,brush_id);mapping_targets.extend((brush_id,face) for face in range(len(obj.brushes[index].planes)))
        self.material_browser.mapping.set_context(mapping_targets,"Selection is locked. Unlock it to edit textures." if locked else "" if mapping_targets else "Select an unlocked Brush, group or Face.")
        selected_meshes=tuple(value.id for value in project.imported_meshes if value.id in raw)
        if selected_meshes and len(selected_meshes)==len(raw):self.material_browser.set_assignment_scope(f"Assign to {len(selected_meshes)} Imported Mesh{'es' if len(selected_meshes)!=1 else ''}",True)
        elif faces:self.material_browser.set_assignment_scope("Assign to Selected Face" if len(faces)==1 else f"Assign to {len(faces)} Selected Faces",face_ok)
        elif brush_ids:self.material_browser.set_assignment_scope(f"Assign to {len(brush_ids)} Selected Brush{'es' if len(brush_ids)!=1 else ''}",not locked)
        else:self.material_browser.set_assignment_scope("Assign to Selection",False)
        self.tools_panel.extrude_face_button.setEnabled(single_face_ok);self.tools_panel.clip_button.setEnabled(one_ok);self.tools_panel.split_button.setEnabled(one_ok);self.tools_panel.edit_reason.setText("Face selected · Extrude follows its normal." if single_face_ok else "Select exactly one unlocked Face for Extrude, or one Brush for Clip/Split.")
        for button in (self.tools_panel.csgTargetButton,self.tools_panel.csgCutterButton):button.setEnabled(one_ok)
        self.tools_panel.csgIntersectButton.setEnabled(two_ok);self.tools_panel.csgUnionButton.setEnabled(two_ok);self.tools_panel.csgSubtractButton.setEnabled(bool(self._csg_context.target_id and self._csg_context.cutter_id));self.tools_panel.csg_reason.setText("Two compatible individual Brushes selected." if two_ok else "Select exactly two unlocked individual Brushes for Intersect or Union.")
        opening=self._selected_visportal_opening();ready=bool(opening and len(opening.get("bounds",()))==6);self.tools_panel.visportal_opening_button.setEnabled(ready and self._visportal_proposal is None)
        if self._visportal_proposal is None:self.tools_panel.visportal_opening_reason.setText("Resolved structural Opening · Preview available." if ready else "Select one resolved Opening, or two owners with exactly one connection.")
    def _brush_modal_status(self,text):
        upper=text.upper()
        if "CLIP/SPLIT CANCELLED" in upper or "COMMITTED" in upper:self.tools_panel.set_clip_context(False)
    def _numeric_svg_transform(self,operation,axis,value):
        objects=self._semantic_selection()
        if not objects:return
        if operation=="ROTATION":value=normalize_degrees(value)
        x1=min(min(p[0] for p in obj.footprint) for obj in objects);y1=min(min(p[1] for p in obj.footprint) for obj in objects);x2=max(max(p[0] for p in obj.footprint) for obj in objects);y2=max(max(p[1] for p in obj.footprint) for obj in objects);pivot=((x1+x2)/2,(y1+y2)/2)
        self.document.begin_macro(f"Numeric {operation.title()} {len(objects)} SVG Object(s)")
        try:
            for obj in objects:
                if operation=="POSITION":self.document.push(MoveVectorObjectCommand(self.document.project,obj.id,(value-pivot[0]) if axis=="X" else 0,(value-pivot[1]) if axis=="Y" else 0,self.document.notify_content_changed))
                elif operation=="ROTATION":self.document.push(RotateVectorObjectCommand(self.document.project,obj.id,value-normalize_degrees(obj.properties.get("rotation_degrees",0)),self.document.notify_content_changed))
                elif operation=="SCALE":
                    current=float(obj.properties.get("scale_x" if axis=="X" else "scale_y",1));target=scale_delta_to_factor(value);factor=target/current
                    self.document.push(ScaleVectorObjectCommand(self.document.project,obj.id,factor if axis=="X" else 1,factor if axis=="Y" else 1,self.document.notify_content_changed))
        except ValueError as error:self.output_panel.write(str(error))
        finally:self.document.end_macro();self._sync_transform_panels()
    def _preview_numeric_svg_transform(self,operation,axis,value):
        objects=self._semantic_selection();view=self.workspace.views["SVG"]
        if not objects:return
        x1=min(min(p[0] for p in obj.footprint) for obj in objects);y1=min(min(p[1] for p in obj.footprint) for obj in objects);x2=max(max(p[0] for p in obj.footprint) for obj in objects);y2=max(max(p[1] for p in obj.footprint) for obj in objects);pivot=QPointF((x1+x2)/2,(y1+y2)/2)
        if operation=="POSITION":transform=QTransform().translate(value-pivot.x() if axis=="X" else 0,value-pivot.y() if axis=="Y" else 0)
        elif operation=="ROTATION":transform=QTransform().translate(pivot.x(),pivot.y()).rotate(normalize_degrees(value)-(normalize_degrees(objects[0].properties.get("rotation_degrees",0)) if len(objects)==1 else 0)).translate(-pivot.x(),-pivot.y())
        else:
            current=float(objects[0].properties.get("scale_x" if axis=="X" else "scale_y",1)) if len(objects)==1 else 1;factor=scale_delta_to_factor(value)/current;sx,sy=(factor,1) if axis=="X" else (1,factor);transform=QTransform().translate(pivot.x(),pivot.y()).scale(sx,sy).translate(-pivot.x(),-pivot.y())
        for obj in objects:
            item=view.items_by_id.get(obj.id)
            if item:item.setTransform(transform)
        view.viewport().update()
    def _numeric_brush_transform(self,operation,axis,value):
        bounds=self._physical_selection_bounds()
        if bounds is None:return
        if operation=="SCALE" and value<=-100:
            self.output_panel.write("TRANSFORM_INVALID_SCALE");self._sync_transform_panels();return
        center=((bounds[0]+bounds[3])/2,(bounds[1]+bounds[4])/2,(bounds[2]+bounds[5])/2);index="XYZ".index(axis)
        if operation=="POSITION":delta=[0.0,0.0,0.0];delta[index]=value-center[index];values=tuple(delta)
        elif operation=="ROTATION":values=(value,axis)
        else:
            factors=[1.0,1.0,1.0];factors[index]=1+value/100;values=tuple(factors)+(center,)
        try:self.transform_physical_selection("MOVE" if operation=="POSITION" else operation,values,snap=False)
        except ValueError as error:self.output_panel.write(str(error))
        self._sync_transform_panels()
    def _preview_numeric_brush_transform(self,operation,axis,value):
        bounds=self._physical_selection_bounds();view=self.workspace.views["BRUSH"]
        if bounds is None:return
        center=((bounds[0]+bounds[3])/2,(bounds[1]+bounds[4])/2,(bounds[2]+bounds[5])/2);index="XYZ".index(axis);world=[0.0,0.0,0.0]
        if operation=="POSITION":world[index]=value-center[index]
        mode=view.view_mode
        if mode is SpatialView.TOP:scene=(world[0],world[1]);scale_axes=(0,1);rotation_sign=1
        elif mode is SpatialView.BOTTOM:scene=(world[0],-world[1]);scale_axes=(0,1);rotation_sign=-1
        elif mode is SpatialView.FRONT:scene=(world[0],-world[2]);scale_axes=(0,2);rotation_sign=0
        elif mode is SpatialView.BACK:scene=(-world[0],-world[2]);scale_axes=(0,2);rotation_sign=0
        elif mode is SpatialView.LEFT:scene=(world[1],-world[2]);scale_axes=(1,2);rotation_sign=0
        elif mode is SpatialView.RIGHT:scene=(-world[1],-world[2]);scale_axes=(1,2);rotation_sign=0
        else:return
        rect=getattr(view,"_handle_rect",view.scene_model.itemsBoundingRect());pivot=rect.center()
        if operation=="POSITION":transform=QTransform().translate(*scene)
        elif operation=="ROTATION":transform=QTransform().translate(pivot.x(),pivot.y()).rotate(value*rotation_sign).translate(-pivot.x(),-pivot.y()) if rotation_sign else QTransform()
        else:
            factors=[1.0,1.0,1.0];factors[index]=1+value/100 if value>-100 else 1;transform=QTransform().translate(pivot.x(),pivot.y()).scale(factors[scale_axes[0]],factors[scale_axes[1]]).translate(-pivot.x(),-pivot.y())
        view._preview_selected_transform(transform);view.viewport().update()
    def transform_physical_selection(self,operation,values,gesture_id=None,snap=True):
        technical_ids={item.get("id") for item in self.document.project.physical_world.extensions.get("org.doom-map-designer.technical-entities-v1",())}
        if len(self.selection.selected_ids)==1 and self.selection.primary_id in technical_ids and operation!="MOVE":
            try:self.workspace.views["BRUSH"]._commit_visual_transform(operation,values)
            except ValueError as error:self.output_panel.write(str(error))
            return
        if operation=="MOVE" and snap:values=tuple(self.grid.quantize(value) for value in values)
        group_ids=tuple(value for value in self.selection.selected_ids if any(obj.id==value for obj in self.document.project.physical_world.objects))
        if group_ids and len(group_ids)==len(self.selection.selected_ids):self.document.push(TransformPhysicalGroupsCommand(self.document.project,group_ids,operation,values,self.document.notify_content_changed));return
        ids=self._selected_physical_brush_ids()
        if ids:self.document.push(TransformPhysicalBrushesCommand(self.document.project,ids,operation,values,self.document.notify_content_changed,gesture_id))
    def _transform_3d_selection(self,operation,ids,values,gesture_id):
        project=self.document.project;ids=tuple(ids);values=tuple(values)
        if not ids:return
        if operation in {"MOVE","EXTRUDE"} and SnapMode.GRID in self.snap.enabled:values=tuple(self.grid.quantize(value) for value in values)
        if operation=="SCALE":
            if all(abs(value-1)<1e-9 for value in values):return
        elif not any(abs(value)>1e-9 for value in values):return
        mesh_ids=tuple(value for value in ids if any(mesh.id==value for mesh in project.imported_meshes));technical={item.get("id"):item for item in project.physical_world.extensions.get("org.doom-map-designer.technical-entities-v1",())}
        try:
            if operation=="EXTRUDE":
                component=self.selection.selected_component
                if component and component.component_type=="FACE":self.document.push(ExtrudeFaceCommand(project,component.brush_id,component.topology_index,max(values,key=abs),self.document.notify_content_changed))
                return
            if mesh_ids and len(mesh_ids)==len(ids):
                self.document.push(TransformImportedMeshesCommand(project,mesh_ids,operation,values,self.document.notify_content_changed,gesture_id,self.workspace.views["3D"].transform_orientation));return
            if len(ids)==1 and ids[0] in technical:
                entity=technical[ids[0]]
                if operation=="MOVE":
                    origin=entity.get("origin",(0,0,0));command_type=MoveVisportalTechnicalCommand if entity.get("kind")=="VISPORTAL" else TransformTechnicalEntityCommand
                    command=command_type(project,ids[0],tuple(origin[i]+values[i] for i in range(3)),self.document.notify_content_changed)
                    self.document.push(command)
                    for diagnostic in getattr(command,"diagnostics",()):self.output_panel.write(diagnostic.message)
                    return
                if operation=="ROTATE" and not any(abs(value)>1e-9 for value in values[:2]):self.document.push(RotateTechnicalEntityCommand(project,ids[0],values[2],self.document.notify_content_changed));return
                raise ValueError("TECHNICAL_OPERATION_NOT_SUPPORTED: only Move and compatible Z rotation are available")
            from dmd.gui.commands.brush_commands import spatial_brush_transform_command
            self.document.push(spatial_brush_transform_command(project,ids,operation,values,self.document.notify_content_changed,gesture_id))
        except ValueError as error:self.output_panel.write(f"3D {operation.title()} blocked ? {error}")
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
            owner,_=PhysicalEditingService().find(self.document.project,ids[0])
            if not self._can_copy_physical((owner,)):return
            command=DuplicatePhysicalBrushCommand(self.document.project,ids[0],(self.grid.value,self.grid.value,0),self.document.notify_content_changed);self.document.push(command);self.selection.select(command.created.properties["brush_ids"][0]);return command.created
    def merge_physical_selected(self):
        ids=tuple(value for value in self.selection.selected_ids if value.startswith("brush:"))
        try:command=MergePhysicalBrushesCommand(self.document.project,ids,self.document.notify_content_changed);self.document.push(command);owner=next(obj for obj in self.document.project.physical_world.objects if obj.id==command.plan.owner_id);result=owner.properties.get("merge_provenance",{}).get("result");self.selection.select(result) if result else self.selection.clear();self.output_panel.write("Merge accepted · SAFE_CONVEX_UNION · one undo step")
        except ValueError as error:self.output_panel.write(f"Merge rejected · {error}")
    def cleanup_wall_junctions(self):
        command=CleanupWallJunctionsCommand(self.document.project,self.document.notify_content_changed)
        for record in command.plan.records:self.output_panel.write(f"Junction cleanup {record.status.value} · {record.code} · {record.message}")
        if command.plan.changed:self.document.push(command);self.output_panel.write(f"Junction cleanup complete · removed {len(command.plan.remove_ids)} redundant wall brush(es)")
        else:self.output_panel.write("Junction cleanup · no provably redundant wall geometry found")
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
        radius,ok=QInputDialog.getDouble(self,"Corner Radius","Radius (Doom units; 0 keeps sharp corners)",float(self.grid.value),0,100000,2)
        if not ok:return
        try:
            if self.workspace.current=="BRUSH":
                segments,ok=QInputDialog.getInt(self,"Corner Radius","Segments",4,1,32)
                if ok:self.workspace.views["BRUSH"].begin_corner_radius(radius,segments)
            else:self.workspace.views["SVG"].begin_corner_radius(radius,None)
        except ValueError as error:self.output_panel.write(f"Corner Radius blocked · {error}")
    def _begin_svg_radius(self,radius,grid_size):
        try:
            grid=float(grid_size) if grid_size>0 else float(self.grid.value)
            self.workspace.views["SVG"].begin_corner_radius(float(radius),None,grid)
            self.output_panel.write(f"Corner Radius preview · {radius:g} u · physical bevel Grid {grid:g} · Enter confirms · Esc cancels")
        except ValueError as error:self.output_panel.write(f"Corner Radius blocked · {error}")
    def create_deck_from_selection(self,policy=DeckPlacementPolicy.AUTOMATIC_SAFE,margin=16,manual_base_z=None,height=208):
        try:
            proposal=CreateDeckFromSelectionService().propose(self.document.project,self.selection.selected_ids,policy,margin,manual_base_z,height);self.output_panel.write(f"Deck proposal · {proposal.proposed_deck_id} · Z {proposal.base_z:g} → {proposal.top_z:g} · {proposal.placement_policy.value} · {len(proposal.selected_ids)} object(s)")
            command=CreateDeckFromSelectionCommand(self.document.project,proposal,self.document.notify_content_changed);self.document.push(command);self.selection.select(command.deck.id);return command
        except ValueError as error:self.output_panel.write(f"Create Deck from Selection blocked · {error}");return None
    def new_project(self):self.document.new_project()
    def open_project(self,path,recover=False):return self.document.open(path,recover)
    def save(self):
        try:return self.document.save()
        except OSError as exc:
            self._file_problem("Save", exc)
        except ValueError as exc:
            if str(exc)=="SAVE_AS_REQUIRED":return self.save_as_dialog()
            raise
    def save_as(self,path):return self.document.save_as(path)
    def open_dialog(self):
        path,_=QFileDialog.getOpenFileName(self,"Open DMD Project",str(self.preferences.content_directory("projects")),"DMD Project (*.dmd)")
        if path:self.open_project(path)
    def save_as_dialog(self):
        path,_=QFileDialog.getSaveFileName(self,"Save DMD Project",str(self.preferences.content_directory("projects")/"Untitled.dmd"),"DMD Project (*.dmd)")
        if path:
            try:return self.save_as(path)
            except OSError as exc:self._file_problem("Save", exc)

    def _file_problem(self, action, exc):
        self.output_panel.write(f"{action}: {exc}")
        self.statusBar().showMessage(f"{action} could not finish. Check folder access and free space. See Output.", 9000)

    def import_svg_dialog(self):
        path,_=QFileDialog.getOpenFileName(self,"Import SVG",str(self.preferences.content_directory("svg")),"SVG (*.svg)")
        if path:
            project=self.document.project;active=self._active_deck();decks_before={deck.id for deck in project.decks};self.document.output.emit(f"SVG analysis: {path}");session=SvgProjectImportService().import_svg(project,path)
            if active:
                for object_id in session.semantic_object_ids:obj=project.semantic_world.get(object_id);obj.deck_id=active;obj.properties["deck_resolved"]=True
                project.decks[:]=[deck for deck in project.decks if deck.id in decks_before or deck.id==active or any(obj.deck_id==deck.id for obj in project.semantic_world.objects)]
                project.editor_state["active_deck_id"]=active
            self.document.output.emit(f"SVG import resolved: {session.id} · {len(session.semantic_object_ids)} semantic objects"+(f" · {active}" if active else ""));self.document.output.emit("Review semantic and Deck organization before 2.5D physical configuration");self.document.notify_content_changed();self.workspace.views["SVG"].frame_project()
    def import_obj_dialog(self):
        path,_=QFileDialog.getOpenFileName(self,"Import OBJ",str(self.preferences.content_directory("projects")),"Wavefront OBJ (*.obj)")
        if not path:return
        from dmd.gui.obj_import_dialog import ObjImportDialog
        dialog=ObjImportDialog(path,self)
        if not dialog.exec() or dialog.preview is None:self.output_panel.write("OBJ import cancelled · project unchanged");return
        service=ObjImportService();source,session,mesh=service.candidate(dialog.preview);source=service.relativize_source(source,self.document.project);mesh.source_id=source.id;command=AcceptObjImportCommand(self.document.project,source,session,mesh,self.document.notify_content_changed);self.document.push(command);self.selection.select(mesh.id);self.workspace.set_workspace("3D");self.workspace.views["3D"].frame_selection();self.docks["Import Review"].raise_();self.output_panel.write(f"OBJ accepted · {mesh.name} · {len(mesh.mesh.vertices)} vertices · {len(mesh.mesh.faces)} faces · source-only · one Undo step")
    def export_map_dialog(self):
        path,_=QFileDialog.getSaveFileName(self,"Export Doom 3 MAP",str(self.preferences.content_directory("maps")/"Untitled.map"),"Doom 3 MAP (*.map)")
        if path:
            if self.document.project.imported_meshes:
                meshes=self.document.project.imported_meshes;message=f"{len(meshes)} Imported Mesh(es) will not be exported to MAP\n\nOmitted: "+", ".join(mesh.name for mesh in meshes);self.output_panel.write(message.replace("\n\n"," · "));QMessageBox.warning(self,"Imported Meshes omitted",message)
            try:
                Doom3MapExporter().export_project(self.document.project.as_map_project(),path)
            except OSError as exc:
                return self._file_problem("Export", exc)
            except ValueError as exc:
                self.output_panel.write(f"Export: {exc}")
                self.statusBar().showMessage("Export blocked. Check the project and review Output.", 9000)
                return
            self.output_panel.write(f"Export complete: {path}")
            if self.document.project.imported_meshes:self.output_panel.write(f"MAP export omitted {len(self.document.project.imported_meshes)} Imported Mesh Source object(s) · OBJ V1 is source/reference-only")
    def frame_project(self):
        view=self.workspace.views[self.workspace.current]
        if hasattr(view,"frame_project"):view.frame_project()
    def frame_selection(self):
        view=self.workspace.views[self.workspace.current]
        if hasattr(view,"frame_selection"):view.frame_selection()
    def set_camera_view(self,mode):
        view=self.workspace.views[self.workspace.current]
        if hasattr(view,"set_view"):view.set_view(mode)
        elif hasattr(view,"set_view_mode"):view.set_view_mode(mode.value)
    def cycle_camera_view(self,direction=1):
        combos={"ASSEMBLY":getattr(self.workspace,"assembly_view",None),"BRUSH":getattr(self.workspace,"brush_view",None),"3D":getattr(self.workspace,"spatial_view",None)};combo=combos.get(self.workspace.current)
        if combo is None:self.ready_status.setText("View cycling requires a spatial viewport");return
        cycle=("Top","Front","Left","Bottom","Back","Right","Perspective","Free");current=combo.currentText();index=cycle.index(current) if current in cycle else 0;combo.setCurrentText(cycle[(index+int(direction))%len(cycle)]);self.ready_status.setText("View · "+combo.currentText())
    def reset_camera(self):
        view=self.workspace.views[self.workspace.current]
        if hasattr(view,"reset_camera"):view.reset_camera()
    def reset_all_views(self):
        for view in self.workspace.views.values():
            if hasattr(view,"reset_all_views"):view.reset_all_views()
    def set_label_mode(self,mode):
        for view in self.workspace.views.values():
            if hasattr(view,"set_label_mode"):view.set_label_mode(mode)
    def set_show_dimensions(self,value):
        for view in self.workspace.views.values():
            if hasattr(view,"set_show_dimensions"):view.set_show_dimensions(value)
    def toggle_maximize_viewport(self):
        docks=(self.docks["Project"],self.docks["Tools"],*self.bottom_docks)
        maximizing=any(dock.isVisible() for dock in docks)
        if maximizing:self._pre_maximize_visibility={dock.objectName():dock.isVisible() for dock in docks}
        for dock in docks:dock.setVisible(not maximizing and getattr(self,"_pre_maximize_visibility",{}).get(dock.objectName(),True))
    def reset_editor_layout(self):
        project=self.docks["Project"];tools=self.docks["Tools"]
        for dock in (project,tools,*self.bottom_docks):dock.setFloating(False);dock.show()
        self.addDockWidget(Qt.DockWidgetArea.LeftDockWidgetArea,project);self.addDockWidget(Qt.DockWidgetArea.RightDockWidgetArea,tools)
        for dock in self.bottom_docks:self.addDockWidget(Qt.DockWidgetArea.BottomDockWidgetArea,dock)
        for dock in self.bottom_docks[1:]:self.tabifyDockWidget(self.bottom_docks[0],dock)
        self.bottom_docks[0].raise_();self.resizeDocks((project,tools),(240,300),Qt.Orientation.Horizontal);self.resizeDocks((self.bottom_docks[0],),(140,),Qt.Orientation.Vertical)
    def set_navigation_profile(self,profile):self.preferences.set_navigation_profile(profile);self.output_panel.write(f"Navigation profile: {NavigationProfile(profile).value}")
    def _run_brush_tool(self,key):
        view=self.workspace.views["BRUSH"]
        if key=="svg_candidate_load":
            path,_=QFileDialog.getOpenFileName(self,"Load SVG Brush Candidate",str(self.preferences.content_directory("svg")),"SVG (*.svg)")
            if not path:return
            try:
                self._svg_brush_candidate=SvgBrushCandidateService().load(path);self.tools_panel.svg_candidate_path.setText(path);self.tools_panel.set_candidate_active(True);self._update_svg_brush_candidate();self.output_panel.write("SVG Candidate loaded · transient preview only · Brushes unchanged")
            except ValueError as error:self.tools_panel.svg_candidate_status.setText(f"Blocked · {error}");self.output_panel.write(f"SVG Candidate blocked · {error}")
            return
        if key=="svg_candidate_live_preview":
            if self._svg_brush_candidate is not None:self._update_svg_brush_candidate()
            return
        if key=="svg_candidate_preview":self._update_svg_brush_candidate();return
        if key=="svg_candidate_clear":
            self._svg_brush_candidate=None;self._svg_brush_proposal=None;self.tools_panel.set_candidate_active(False);self.tools_panel.svg_candidate_path.clear();self.tools_panel.svg_candidate_preview.set_candidate(None);self.tools_panel.svg_candidate_status.setText("Candidate cancelled · Brushes unchanged.");view.set_svg_candidate(None);return
        if key=="svg_candidate_accept":
            self._update_svg_brush_candidate()
            if self._svg_brush_proposal is None or not self._svg_brush_proposal.can_commit:return
            command=CreatePhysicalProposalCommand(self.document.project,self._svg_brush_proposal,Path(self._svg_brush_candidate.source_path).stem+" Brush",self.document.notify_content_changed,provenance="MANUAL_PHYSICAL");self.document.push(command);self.selection.select(command.created.id);count=len(command.created.brushes);view.set_svg_candidate(self._svg_brush_candidate);self.tools_panel.svg_candidate_status.setText(f"Accepted · {count} Brush(es) · candidate remains reusable");self.output_panel.write(f"SVG Candidate accepted as Manual Physical · {count} safe Brush(es) · one Undo transaction · candidate retained");return
        if key in {"validate_selection","validate_physical_world"}:
            service=PhysicalValidationService();self._validation_report=service.validate_selection(self.document.project,self.selection.selected_ids) if key=="validate_selection" else service.validate_world(self.document.project);self._show_validation_report(self._validation_report);return
        placements={"place_player_spawn":"PLAYER_SPAWN","place_point_light":"POINT_LIGHT","place_projected_light":"PROJECTED_LIGHT","place_visportal":"VISPORTAL"}
        if key in placements:
            if view.view_mode is SpatialView.FREE:self.output_panel.write("TECHNICAL_PLACEMENT_REQUIRES_ORTHOGRAPHIC_VIEW");return
            if key=="place_visportal" and view.view_mode is not SpatialView.TOP:self.output_panel.write("VISPORTAL_INVALID_PLANE · V1 placement uses Top view");return
            view.set_authoring_tool("TECHNICAL:"+placements[key]);view.interaction_status.emit("PLACE "+placements[key].replace("_"," ")+" · click viewport · Esc cancels");return
        if key in {"begin_clip","begin_split"}:
            try:view.begin_clip(key=="begin_split");self.tools_panel.set_clip_context(True,key=="begin_split")
            except ValueError as error:self.output_panel.write(f"Clip/Split blocked · {error}")
            return
        if key.startswith("clip_keep_"):
            try:view.set_clip_keep({"clip_keep_front":"KEEP_FRONT","clip_keep_back":"KEEP_BACK","clip_keep_both":"KEEP_BOTH"}[key])
            except ValueError as error:self.output_panel.write(f"Clip blocked · {error}")
            return
        if key=="clip_apply":
            try:view.confirm_clip();self.tools_panel.set_clip_context(False)
            except ValueError as error:self.output_panel.write(f"Clip/Split blocked · {error}")
            return
        if key in {"csg_set_target","csg_set_cutter"}:
            ids=self._selected_physical_brush_ids()
            if len(ids)!=1:self.output_panel.write("CSG operand requires exactly one individual Brush");return
            if key=="csg_set_target":self._csg_context.target_id=ids[0]
            else:self._csg_context.cutter_id=ids[0]
            self.tools_panel.set_csg_operands(self._csg_context.target_id,self._csg_context.cutter_id);self._sync_brush_operation_ui();return
        if key=="csg_swap":
            self._csg_context.swap();self.tools_panel.set_csg_operands(self._csg_context.target_id,self._csg_context.cutter_id);self._sync_brush_operation_ui();return
        if key=="contextual_group":
            groups=[obj for obj in self.document.project.physical_world.objects if obj.id in self.selection.selected_ids]
            try:
                if len(groups)==1 and len(groups[0].brushes)>1:self.ungroup_physical_selected()
                elif len(groups)>=2:
                    command=GroupPhysicalObjectsCommand(self.document.project,[obj.id for obj in groups],self.document.notify_content_changed);self.document.push(command);self.selection.select(command.group.id)
                else:raise ValueError("GROUP_CONTEXT_REQUIRES_TWO_OBJECTS_OR_ONE_GROUP")
            except ValueError as error:self.output_panel.write(f"Contextual Group blocked · {error}")
            return
        if key=="contextual_lock":
            objects=[obj for obj in self.document.project.physical_world.objects if obj.id in self.selection.selected_ids]
            if objects:self.set_physical_state("physical_locked",not all(obj.properties.get("physical_locked") for obj in objects))
            return
        if key=="group_selection_mode":self.workspace.brush_mode.setCurrentText("GROUP / OBJECT");return
        if key=="brush_selection_mode":self.workspace.brush_mode.setCurrentText("BRUSH");return
        if key=="ungroup_physical":self.ungroup_physical_selected();return
        if key=="rebuild_affected":self.rebuild_affected();return
        if key=="show_all_physical":self.show_all_physical();return
        if key=="move_physical_x":self.transform_physical_selection("MOVE",(self.grid.value,0,0));return
        if key=="move_physical_neg_x":self.transform_physical_selection("MOVE",(-self.grid.value,0,0));return
        if key=="move_physical_y":self.transform_physical_selection("MOVE",(0,self.grid.value,0));return
        if key=="move_physical_neg_y":self.transform_physical_selection("MOVE",(0,-self.grid.value,0));return
        if key=="rotate_physical":self.transform_physical_selection("ROTATE",(15,));return
        if key=="rotate_physical_neg":self.transform_physical_selection("ROTATE",(-15,));return
        if key=="scale_physical":self.transform_physical_selection("SCALE",(1.1,1.1,1.1));return
        if key=="scale_physical_down":self.transform_physical_selection("SCALE",(.9,.9,.9));return
        if key=="merge_physical":self.merge_physical_selected();return
        if key=="cleanup_wall_junctions":self.cleanup_wall_junctions();return
        if key in {"csg_subtract","csg_intersect","csg_merge"}:
            ids=self._selected_physical_brush_ids()
            if key=="csg_subtract":
                try:self._csg_context.validate_subtract();ids=(self._csg_context.target_id,self._csg_context.cutter_id)
                except ValueError as error:self.output_panel.write(f"CSG rejected · {error}");return
            if len(ids)!=2:self.output_panel.write("CSG requires exactly two individual Brushes");return
            cls={"csg_subtract":CSGSubtractCommand,"csg_intersect":CSGIntersectCommand,"csg_merge":CSGMergeCommand}[key]
            try:command=cls(self.document.project,ids[0],ids[1],self.document.notify_content_changed);self.document.push(command);self.selection.select(command.created.id);self.output_panel.write(f"{command.text()} · {len(command.created.brushes)} result Brush(es)")
            except ValueError as error:self.output_panel.write(f"CSG rejected · {error}")
            return
        if key in {"csg_shell","extrude_face"}:
            ids=self._selected_physical_brush_ids()
            if len(ids)!=1:self.output_panel.write("Operation requires one individual Brush");return
            try:
                if key=="extrude_face":view.begin_profile_extrude();return
                command=CSGShellCommand(self.document.project,ids[0],self.tools_panel.shell_thickness.value(),self.document.notify_content_changed);self.document.push(command);self.selection.select(command.created.id);self.output_panel.write(f"{command.text()} · committed")
            except ValueError as error:self.output_panel.write(f"Operation rejected · {error}")
            return
        if key in {"create_visportal_from_opening","create_manual_visportal"}:
            self._visportal_proposal=None;self._visportal_opening=None;self.workspace.views["BRUSH"].set_visportal_proposal(None);self.tools_panel.visportal_preview_actions.hide()
            opening=self._selected_visportal_opening()
            try:
                if key=="create_manual_visportal":
                    if not self.tools_panel.visportal_advanced.isChecked():raise ValueError("Enable Advanced to define a manual plane")
                    panel=self.tools_panel;axis=panel.visportal_plane.currentIndex();uv=[i for i in range(3) if i!=axis];fields=panel.visportal_bounds_controls;bounds=[0.]*6
                    bounds[axis]=fields["position"].value();bounds[axis+3]=bounds[axis]+.5
                    for index,prefix in zip(uv,("u","v")):bounds[index]=fields[prefix+"_min"].value();bounds[index+3]=fields[prefix+"_max"].value()
                    proposal=VisportalValidator().create(tuple(bounds),self.grid.value,project=self.document.project,advanced=True);opening={"manual_bounds":list(bounds)}
                else:
                    if not opening or len(opening.get("bounds",()))!=6:raise ValueError("VISPORTAL_INVALID_OWNER ? select one resolved Opening or its two owners")
                    proposal=VisportalValidator().fit_opening(self.document.project,opening,self.grid.value,self.tools_panel.visportal_advanced.isChecked())
                for diagnostic in proposal.diagnostics:self.output_panel.write(diagnostic.message)
                errors=[item.code for item in proposal.diagnostics if item.severity=="ERROR"]
                if not proposal.can_commit:raise ValueError(" · ".join(errors or ("VISPORTAL_INVALID",)))
                self._visportal_proposal=proposal;self._visportal_opening=opening;self.workspace.views["BRUSH"].set_visportal_proposal(proposal);self.tools_panel.visportal_preview_actions.show();seal=proposal.metadata["seal"];self.tools_panel.visportal_opening_reason.setText(f"Preview · L {seal['LEFT']} · R {seal['RIGHT']} · T {seal['TOP']} · B {seal['BOTTOM']} · {seal['overall']}");self.output_panel.write("Visportal sealed preview · Physical World unchanged · Accept or Cancel")
            except ValueError as error:self.output_panel.write(str(error))
            return
        if key=="accept_visportal":
            if not self._visportal_proposal or not self._visportal_opening:self.output_panel.write("No valid Visportal preview");return
            if "manual_bounds" in self._visportal_opening:
                current=VisportalValidator().create(tuple(self._visportal_opening["manual_bounds"]),self.grid.value,project=self.document.project,advanced=True)
            else:
                opening=next((item for item in self.document.project.physical_world.openings if item.get("id")==self._visportal_opening.get("id")),None)
                current=VisportalValidator().fit_opening(self.document.project,opening,self.grid.value,self.tools_panel.visportal_advanced.isChecked()) if opening else None
            if current is None or not current.can_commit or current.metadata.get("fitted_bounds")!=self._visportal_proposal.metadata.get("fitted_bounds"):
                self.output_panel.write("Visportal preview is stale or no longer structurally sealed · preview again");self._visportal_proposal=None;self._visportal_opening=None;self.workspace.views["BRUSH"].set_visportal_proposal(None);self.tools_panel.visportal_preview_actions.hide();return
            bounds=tuple(self._visportal_proposal.metadata["fitted_bounds"]);physical=BrushAuthoringService().physical_object(self._visportal_proposal,"Manual Visportal" if "manual_bounds" in self._visportal_opening else "Visportal from Opening",provenance="TECHNICAL_VISPORTAL");entity=TechnicalEntityService().visportal(self.document.project,bounds,physical.id,source_opening_id=self._visportal_opening.get("id"));physical.properties.update({"technical_owner_id":entity["id"],"technical_role":"VISPORTAL_SURFACE","portal_seal":self._visportal_proposal.metadata["seal"],"structural_overlap":self._visportal_proposal.metadata["structural_overlap"]});self.document.push(CreateVisportalTechnicalCommand(self.document.project,entity,physical,self.document.notify_content_changed));self._visportal_proposal=None;self._visportal_opening=None;self.workspace.views["BRUSH"].set_visportal_proposal(None);self.tools_panel.visportal_preview_actions.hide();self.selection.select(entity["id"]);self.output_panel.write("Visportal accepted · structurally sealed · one Undo transaction");return
        if key=="cancel_visportal":
            self._visportal_proposal=None;self._visportal_opening=None;self.workspace.views["BRUSH"].set_visportal_proposal(None);self.tools_panel.visportal_preview_actions.hide();self.output_panel.write("Visportal cancelled · Physical World unchanged");return
        if key=="propose_auto_lights":
            semantic=next((obj for obj in self.document.project.semantic_world.objects if obj.id==self.selection.primary_id),None)
            try:self._light_proposal=AutoLightSetService().propose(semantic);self.tools_panel.auto_light_propose.hide();self.tools_panel.auto_light_active.show();self.output_panel.write(f"Auto Light Set preview · {len(self._light_proposal.candidates)} candidates · Accept or Cancel")
            except RuntimeError as error:self.output_panel.write(f"Auto Light Set blocked · {error}")
            return
        if key=="accept_auto_lights":
            if not self._light_proposal:self.output_panel.write("No Auto Light Set proposal");return
            command=CreateAutoLightSetCommand(self.document.project,self._light_proposal,self.document.notify_content_changed);self.document.push(command);self.selection.set_selection(item["id"] for item in command.entities);self.output_panel.write(f"Auto Light Set accepted · {len(command.entities)} editable Lights · one Undo transaction");self._light_proposal=None;self.tools_panel.auto_light_active.hide();self.tools_panel.auto_light_propose.show();return
        if key=="cancel_auto_lights":self._light_proposal=None;self.tools_panel.auto_light_active.hide();self.tools_panel.auto_light_propose.show();self.output_panel.write("Auto Light Set cancelled · Physical World unchanged");return
        if key in {"unlock_component","advanced_unlock_component","lock_component"}:self.set_component_unlocked(key!="lock_component",key=="advanced_unlock_component");return
        action=self.actions.get(key)
        if action:action.trigger()
    def _update_svg_brush_candidate(self):
        candidate=self._svg_brush_candidate;panel=self.tools_panel;view=self.workspace.views["BRUSH"]
        if candidate is None:panel.svg_candidate_status.setText("Load an SVG before previewing.");return
        candidate.offset=(panel.svg_candidate_x.value(),panel.svg_candidate_y.value());candidate.rotation=panel.svg_candidate_rotation.value();candidate.scale_delta=(panel.svg_candidate_scale_x.value(),panel.svg_candidate_scale_y.value());candidate.mirror_x=panel.svg_candidate_mirror_x.isChecked();candidate.mirror_y=panel.svg_candidate_mirror_y.isChecked();candidate.base_z=panel.brush_base_z.value();candidate.height=panel.brush_height.value();candidate.construction=panel.svg_candidate_construction.currentText();candidate.components=frozenset(name for name,control in (("WALLS",panel.svg_candidate_walls),("FLOOR",panel.svg_candidate_floor),("CEILING",panel.svg_candidate_ceiling)) if control.isChecked());candidate.wall_thickness=panel.svg_candidate_wall_thickness.value();candidate.floor_thickness=panel.svg_candidate_floor_thickness.value();candidate.ceiling_thickness=panel.svg_candidate_ceiling_thickness.value();proposal=SvgBrushCandidateService().propose(candidate);self._svg_brush_proposal=proposal;view.set_svg_candidate(candidate);panel.svg_candidate_preview.set_candidate(candidate,len(proposal.brushes))
        if proposal.can_commit:panel.svg_candidate_status.setText(f"Ready · {len(proposal.brushes)} safe Brush(es) · Enter accepts · Esc cancels");self.output_panel.write(f"SVG Candidate preview · {len(proposal.brushes)} Brush(es) · project unchanged")
        else:panel.svg_candidate_status.setText("Blocked · "+" · ".join(item.code for item in proposal.diagnostics));self.output_panel.write("SVG Candidate blocked · "+" · ".join(item.code for item in proposal.diagnostics))
    def _svg_candidate_moved(self,x,y):
        for control,value in ((self.tools_panel.svg_candidate_x,x),(self.tools_panel.svg_candidate_y,y)):control.blockSignals(True);control.setValue(value);control.blockSignals(False)
        if self._svg_brush_candidate is not None:self._svg_brush_proposal=SvgBrushCandidateService().propose(self._svg_brush_candidate)
    def _show_validation_report(self,report):
        summary=report.summary;self.ready_status.setText(f"Validation · ✓ {summary['passed']} · ✕ {summary['failed']}"+(" · export blocked" if not report.valid else " · exportable"));objects={obj.id:obj.name for obj in self.document.project.physical_world.objects};objects.update({item.get("id"):item.get("name",item.get("kind","Technical")) for item in self.document.project.physical_world.extensions.get("org.doom-map-designer.technical-entities-v1",())});diagnostics=[{"severity":item.severity,"object":objects.get(item.object_id,item.object_id or report.scope),"object_id":item.object_id,"message":f"{item.label}: {item.message or item.code}"} for item in report.diagnostics];self.problems.set_diagnostics(diagnostics);self.output_panel.write(f"Validation {report.scope} · {summary['passed']} passed · {summary['failed']} failed · Project unchanged")
    def _place_technical(self,kind,origin):
        service=TechnicalEntityService();project=self.document.project
        try:
            if kind=="PLAYER_SPAWN":entity=service.player_spawn(project,origin);command=CreateTechnicalEntityCommand(project,entity,self.document.notify_content_changed,"Create Player Spawn")
            elif kind=="POINT_LIGHT":entity=service.point_light(project,origin);command=CreateTechnicalEntityCommand(project,entity,self.document.notify_content_changed,"Create Point Light")
            elif kind=="PROJECTED_LIGHT":entity=service.projected_light(project,origin);command=CreateTechnicalEntityCommand(project,entity,self.document.notify_content_changed,"Create Projected Light")
            elif kind=="VISPORTAL":
                self._run_brush_tool("create_visportal_from_opening");return
            else:raise ValueError("TECHNICAL_ENTITY_INVALID")
            self.document.push(command);self.selection.select(entity["id"]);self.output_panel.write(f"{entity['name']} created · selected · one Undo step")
            if kind=="PLAYER_SPAWN":
                from dmd.project.technical_authoring import validate_player_placement
                for diagnostic in validate_player_placement(project,entity):self.output_panel.write(diagnostic)
        except ValueError as error:self.output_panel.write(str(error))
    def _place_technical_in_selection(self,kind):
        if kind=="VISPORTAL":self._run_brush_tool("create_visportal_from_opening");return
        if kind not in {"PLAYER_SPAWN","POINT_LIGHT","PROJECTED_LIGHT"}:self.output_panel.write(f"{str(kind).replace('_',' ').title()} quick placement is deferred; drag it to a valid viewport target.");return
        project=self.document.project;service=PhysicalEditingService();objects=[]
        for identifier in self.selection.selected_ids:
            obj=next((value for value in project.physical_world.objects if value.id==identifier),None)
            if obj is None:
                try:obj,_index=service.find(project,identifier)
                except ValueError:continue
            if obj not in objects and not obj.properties.get("technical_owner_id"):objects.append(obj)
        from dmd.project.technical_authoring import contextual_technical_origin
        if not objects:self.output_panel.write("Select a Floor, Ceiling, Brush or Brush group for placement.");return
        grid=self.grid if self.workspace.views["BRUSH"]._grid_snap_active() else None
        selected=set(self.selection.selected_ids)
        for obj in objects:
            indices=range(len(obj.brushes)) if obj.id in selected else [i for i,value in enumerate(service.brush_ids(obj)) if value in selected]
            indices=tuple(indices);roles=obj.properties.get("brush_roles",())
            brushes=tuple(obj.brushes[i] for i in indices);selected_roles=tuple(roles[i] if i<len(roles) else "" for i in indices)
            try:origin=contextual_technical_origin(project,brushes,selected_roles,kind,grid)
            except ValueError as error:self.output_panel.write(f"Placement blocked ? {error}");continue
            self._place_technical(kind,origin)
        self.workspace.views["BRUSH"].regenerate()

    def ungroup_physical_selected(self):
        service=PhysicalEditingService();groups=[]
        for value in self.selection.selected_ids:
            obj=next((item for item in self.document.project.physical_world.objects if value in {item.id,item.semantic_object_id}),None)
            if obj is None:
                try:obj,_=service.find(self.document.project,value)
                except ValueError:continue
            if obj.id not in groups:groups.append(obj.id)
        command=UngroupPhysicalBrushesCommand(self.document.project,groups,self.document.notify_content_changed);self.document.push(command);self.workspace.brush_mode.setCurrentText("BRUSH");self.selection.set_selection(command.brush_ids);self.output_panel.write(f"Ungroup complete · {len(command.brush_ids)} independent brushes");return command
    def set_component_unlocked(self,unlocked,advanced=False):
        service=PhysicalEditingService();ids=[]
        for value in self.selection.selected_ids:
            try:service.find(self.document.project,value);ids.append(value)
            except ValueError:pass
        if ids:self.document.push(SetComponentUnlockCommand(self.document.project,ids,unlocked,advanced,self.document.notify_content_changed))
    def show_all_physical(self):
        ids=[obj.id for obj in self.document.project.physical_world.objects if obj.properties.get("physical_hidden")]
        if ids:self.document.push(SetPhysicalStateCommand(self.document.project,ids,"physical_hidden",False,self.document.notify_content_changed))
    def _set_3d_visibility(self,mode):
        project=self.document.project;selected=set(self.selection.selected_ids);physical=[obj.id for obj in project.physical_world.objects if (obj.id in selected if mode=="HIDE" else obj.id not in selected if mode=="ISOLATE" else obj.properties.get("physical_hidden"))];meshes=[obj.id for obj in project.imported_meshes if (obj.id in selected if mode=="HIDE" else obj.id not in selected if mode=="ISOLATE" else not obj.visible)];technical=[obj["id"] for obj in project.physical_world.extensions.get("org.doom-map-designer.technical-entities-v1",()) if (obj.get("id") in selected if mode=="HIDE" else obj.get("id") not in selected if mode=="ISOLATE" else obj.get("hidden"))]
        if not physical and not meshes and not technical:return
        self.document.begin_macro({"HIDE":"Hide Selection","ISOLATE":"Isolate Selection","ALL":"Unhide All"}[mode])
        try:
            if physical:self.document.push(SetPhysicalStateCommand(project,physical,"physical_hidden",mode!="ALL",self.document.notify_content_changed))
            if meshes:self.document.push(SetImportedMeshVisibilityCommand(project,meshes,mode=="ALL",self.document.notify_content_changed))
            for entity_id in technical:self.document.push(SetTechnicalPropertiesCommand(project,entity_id,{"hidden":mode!="ALL"},self.document.notify_content_changed,"Set Technical Visibility"))
        finally:self.document.end_macro()
    def show_about(self):QMessageBox.about(self,"About Doom Map Designer","Doom Map Designer\nM14.11 Corrective Development Build\nSpatial Camera + ProtoBrush Fidelity")
    def show_preferences(self):
        dialog=PreferencesDialog(self.preferences,self)
        if dialog.exec():self.document.autosave_timer.setInterval(max(10,self.preferences.autosave_interval())*1000);self._apply_fov_preferences();local={"base_path":self.preferences.game_base(),"mod":self.preferences.game_mod(),"mod_base":self.preferences.game_mod_base()};self.material_browser.set_project(self.document.project,self.preferences.game_root(),local);self.output_panel.write("Preferences updated · Camera FOV range and Game Content applied")
    def _apply_fov_preferences(self):
        minimum,maximum=self.preferences.fov_min(),self.preferences.fov_max();control=self.tools_panel.camera_fov;control.blockSignals(True);control.setRange(minimum,maximum);value=max(minimum,min(maximum,self.preferences.fov()));control.setValue(value);control.blockSignals(False)
        for key in ("BRUSH","3D"):
            view=self.workspace.views[key]
            if hasattr(view,"set_free_fov"):view.set_free_fov(value)
    def _set_game_path(self,path):
        self.preferences.set_game_root(path);local={"base_path":self.preferences.game_base(),"mod":self.preferences.game_mod(),"mod_base":self.preferences.game_mod_base()};self.material_browser.set_project(self.document.project,self.preferences.game_root(),local);report=self.material_browser.registry.report;self.output_panel.write(f"Game Path indexed · {report.materials_indexed} materials · details in Output"+(" · actionable errors in Problems" if any(item.severity=='ERROR' for item in report.diagnostics) else ""))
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
    def closeEvent(self,event):
        if self.document.dirty and not self._confirm_discard_changes():event.ignore();return
        self.construction.cancel()
        self.preferences.save_layout(self)
        self.document.autosave_timer.stop()
        for view in self.workspace.views.values():
            timer=getattr(view,"navigation_timer",None)
            if timer is not None:timer.stop()
        app=QApplication.instance()
        if app is not None:app.removeEventFilter(self)
        super().closeEvent(event)
    def _confirm_discard_changes(self):
        app=QApplication.instance()
        # Automated offscreen runs cannot answer a native modal dialog. Tests
        # that exercise this route explicitly opt in through the application
        # property and stub the QMessageBox response.
        if app is not None and app.platformName()=="offscreen" and not app.property("dmd_test_close_prompt"):return True
        answer=QMessageBox.warning(self,"Unsaved map changes","The latest changes to this map have not been saved.\n\nClose DMD and discard those changes?",QMessageBox.StandardButton.Close|QMessageBox.StandardButton.Cancel,QMessageBox.StandardButton.Cancel)
        return answer == QMessageBox.StandardButton.Close
