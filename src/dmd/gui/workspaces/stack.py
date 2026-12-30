from PySide6.QtCore import Qt,Signal
from PySide6.QtWidgets import QCheckBox,QComboBox,QFrame,QHBoxLayout,QLabel,QPushButton,QScrollArea,QSizePolicy,QStackedWidget,QVBoxLayout,QWidget

from dmd.gui.viewports import Graphics2DViewport,OpenGLViewport,Physical2DViewport
from dmd.gui.selection.visibility import VisibilityLockService
from dmd.gui.workspaces.extrusion_panel import ExtrusionPanel

WORKSPACES=("SVG","ASSEMBLY","BRUSH","3D")


class WorkspaceStack(QWidget):
    changed=Signal(str)
    brush_view_action_requested=Signal(str)
    def __init__(self,grid,selection,document=None,parent=None,visibility=None,snap=None):
        super().__init__(parent);self.visibility=visibility or VisibilityLockService();self.stack=QStackedWidget();self.views={
            "SVG":Graphics2DViewport(grid,selection,snap_service=snap),"ASSEMBLY":OpenGLViewport(selection,assembly=True,grid=grid),
            "BRUSH":Physical2DViewport(grid,selection,self.visibility,snap=snap),"3D":OpenGLViewport(selection,grid=grid)}
        for name in WORKSPACES:
            container=QWidget();layout=QVBoxLayout(container);layout.setContentsMargins(0,0,0,0);label=QLabel(f"{'2.5D' if name=='ASSEMBLY' else name} WORKSPACE");label.setObjectName("workspaceTitle");layout.addWidget(label)
            if name=="ASSEMBLY":
                # The workflow controls live in the contextual Tools dock.  Keep
                # them owned here for backwards-compatible command wiring, but
                # never consume precious viewport space with them.
                self.extrusion_panel=ExtrusionPanel(selection,document,self.views["ASSEMBLY"]);self.assembly_mode=QComboBox();self.assembly_mode.addItems(("Brush Proposal",));self.assembly_mode.hide();self.views["ASSEMBLY"].proposal_mode=True;self.assembly_status=QLabel("Extrusion preview");self.commit_button=QPushButton("Generate Brushes");self.commit_button.setEnabled(False);self.commit_button.setToolTip("Preview a valid extrusion before generating.");self.assembly_mode.currentTextChanged.connect(self._mode_changed);self.assembly_view=self._view_combo(self.views["ASSEMBLY"],"Top");layout.addWidget(self._viewport_bar("View",self.assembly_view))
            if name=="SVG":
                self.svg_interaction_mode=QComboBox();self.svg_interaction_mode.setObjectName("svgInteractionMode");self.svg_interaction_mode.addItems(("Object","Node"))
                self.svg_style_mode=QComboBox();self.svg_style_mode.addItems(("Outline + Tint","Semantic Outline","Source Styling"));layout.addWidget(self._viewport_bar("Interaction",self.svg_interaction_mode,"Display",self.svg_style_mode));self.svg_style_mode.currentTextChanged.connect(self.views["SVG"].set_style_mode)
            if name=="BRUSH":
                self.brush_view=self._view_combo(self.views["BRUSH"]);self.brush_texture_display=QComboBox();self.brush_texture_display.setObjectName("brushTextureDisplay");self.brush_texture_display.addItems(("Full Textures","No Textures","Selected Textures","Visible Textures"));self.brush_texture_display.setToolTip("Viewport-only texture detail. Material assignments and MAP export are unchanged.");self.brush_texture_display.currentTextChanged.connect(self.views["BRUSH"].set_texture_display_mode);self.brush_primary_mode=QComboBox();self.brush_primary_mode.addItems(("OBJECT","NODE"));self.brush_mode=QComboBox();self.brush_mode.addItems(("GROUP / OBJECT","BRUSH","FACE","EDGE","VERTEX"));self.brush_label_overlay=QComboBox();self.brush_label_overlay.setObjectName("brushLabelOverlay");self.brush_label_overlay.addItems(("Labels Off","Selected Labels","All Labels"));self.brush_label_overlay.setCurrentText("Labels Off");self.brush_label_overlay.currentTextChanged.connect(lambda value:self.views["BRUSH"].set_label_mode({"Labels Off":"OFF","Selected Labels":"SELECTED_ONLY","All Labels":"ALL"}[value]));self.brush_semantic_overlay=QCheckBox("Semantic Overlay");self.brush_semantic_overlay.setObjectName("brushSemanticOverlay");self.brush_semantic_overlay.setChecked(True);self.brush_semantic_overlay.toggled.connect(self.views["BRUSH"].set_semantic_overlay);hide=QPushButton("Hide Selected");hide.setObjectName("brushHideSelected");hide.clicked.connect(lambda:self.brush_view_action_requested.emit("hide_physical"));show=QPushButton("Show All");show.setObjectName("brushShowAll");show.clicked.connect(lambda:self.brush_view_action_requested.emit("show_all_physical"));layout.addWidget(self._viewport_bar("View",self.brush_view,"Textures",self.brush_texture_display,"Selection",self.brush_mode,"Edit",self.brush_primary_mode,"Labels",self.brush_label_overlay,self.brush_semantic_overlay,hide,show));self.brush_mode.currentTextChanged.connect(self.views["BRUSH"].set_edit_mode);self.brush_primary_mode.currentTextChanged.connect(self._brush_primary_changed)
            if name=="3D":
                self.spatial_view=self._view_combo(self.views["3D"]);self.spatial_view.addItem("Orbital")
                self.cutaway=QCheckBox("Cutaway")
                self.cutaway.setChecked(True)
                self.cutaway.hide()
                self.cutaway.setToolTip("Reveal interiors on the active deck. Turn off to pick the shell.")
                self.cutaway.toggled.connect(self.views["3D"].set_cutaway)
                self.spatial_view.currentTextChanged.connect(lambda text:self.cutaway.setVisible(text=="Orbital"))
                self.spatial_view.setToolTip("Orbital: middle drag rotates, Shift pans, wheel zooms. Alt + arrows turn 90 degrees. Right click for framing.")
                self.spatial_visualization=QComboBox();self.spatial_visualization.setObjectName("spatialVisualization");self.spatial_visualization.addItems(("Wireframe","Solid","Textured","Textured + Wire Overlay"));self.spatial_visualization.setCurrentText("Solid");self.spatial_visualization.currentTextChanged.connect(self.views["3D"].set_visualization);self.spatial_selection=QComboBox();self.spatial_selection.setObjectName("spatialSelectionMode");self.spatial_selection.addItems(("Object","Face"));self.spatial_selection.currentTextChanged.connect(self.views["3D"].set_selection_mode);self.spatial_orientation=QComboBox();self.spatial_orientation.setObjectName("spatialTransformOrientation");self.spatial_orientation.addItems(("World","Local"));self.spatial_orientation.currentTextChanged.connect(self.views["3D"].set_transform_orientation);layout.addWidget(self._viewport_bar("View",self.spatial_view,self.cutaway,"Display",self.spatial_visualization,"Selection",self.spatial_selection,"Orientation",self.spatial_orientation))
            if name=="3D":self.spatial_view.setCurrentText("Perspective")
            layout.addWidget(self.views[name],1);self.stack.addWidget(container)
        layout=QVBoxLayout(self);layout.setContentsMargins(0,0,0,0);layout.addWidget(self.stack)
        self.views["SVG"].set_document(document)
        self.views["BRUSH"].set_document(document)
    @staticmethod
    def _view_combo(view,default="Free"):
        combo=QComboBox();combo.setObjectName("viewportViewSelector");combo.addItems(("Free","Perspective","Top","Bottom","Front","Back","Left","Right"));combo.currentTextChanged.connect(view.set_view_mode if hasattr(view,"set_view_mode") else view.set_view);combo.setCurrentText(default);return combo
    @staticmethod
    def _viewport_bar(*items):
        bar=QWidget();bar.setObjectName("viewportControlBar");row=QHBoxLayout(bar);row.setContentsMargins(6,2,6,2)
        for item in items:row.addWidget(QLabel(item) if isinstance(item,str) else item)
        row.addStretch();bar.adjustSize();bar.setMinimumWidth(bar.sizeHint().width())
        scroll=QScrollArea();scroll.setObjectName("viewportControlScroller");scroll.setWidget(bar);scroll.setWidgetResizable(False);scroll.setFrameShape(QFrame.Shape.NoFrame);scroll.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff);scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded);scroll.setMinimumWidth(0);scroll.setSizePolicy(QSizePolicy.Policy.Ignored,QSizePolicy.Policy.Fixed);scroll.setFixedHeight(bar.sizeHint().height()+scroll.horizontalScrollBar().sizeHint().height()+2);return scroll
    @property
    def current(self):return WORKSPACES[self.stack.currentIndex()]
    def set_workspace(self,name):
        if name not in WORKSPACES:raise ValueError(name)
        self.stack.setCurrentIndex(WORKSPACES.index(name));self.views["SVG"].reset_pick_cycle();self.changed.emit(name)
    def set_project(self,project,regenerate_proposal=True):
        if project and sum(len(o.brushes) for o in project.physical_world.objects)>=128:
            from dmd.core.geometry_budget import prepare_geometry
            prepare_geometry(b for o in project.physical_world.objects for b in o.brushes)
        for name,view in self.views.items():
            if name=="ASSEMBLY":view.set_project(project,regenerate_proposal)
            else:view.set_project(project)
        self.extrusion_panel.set_project(project)
        scene=self.views["ASSEMBLY"].preview_scene
        if scene:self.assembly_status.setText(f"Extrusion preview · {scene.ready_count} ready · {scene.blocked_count} blocked")
        # ProtoBrush always keeps the non-destructive authoritative proposal
        # generated by the spatial viewport. Commit remains an explicit action.
        if hasattr(self,"commit_button"):self.commit_button.setEnabled(bool(self.views["ASSEMBLY"].brush_proposal and self.views["ASSEMBLY"].brush_proposal.can_commit))
    def _mode_changed(self,text):
        self.views["ASSEMBLY"].proposal_mode=True;self.views["ASSEMBLY"].regenerate_preview();self.views["ASSEMBLY"].update()
    def set_brush_proposal(self,proposal):
        self.views["ASSEMBLY"].set_brush_proposal(proposal);self.commit_button.setEnabled(bool(proposal and proposal.can_commit))
        if proposal:self.assembly_status.setText(f"Extrusion preview · {proposal.proposed_brush_count} brushes · {len(proposal.conflicts)} conflicts")
    def _brush_primary_changed(self,value):
        self.brush_mode.setCurrentText("GROUP / OBJECT" if value=="OBJECT" else "BRUSH")
    def toggle_object_node(self):
        combo=self.brush_primary_mode;combo.setCurrentText("NODE" if combo.currentText()=="OBJECT" else "OBJECT")
    def set_perspective_fov(self,value):
        for key in ("BRUSH","3D"):self.views[key].set_free_fov(value)
